"""Deterministic checks across already-extracted travel documents."""
from __future__ import annotations

import calendar
import re
import unicodedata
from datetime import date, datetime

from app.services.documents import registry


def _date(value) -> date | None:
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    try:
        return date.fromisoformat(str(value)) if value else None
    except (TypeError, ValueError):
        return None


def _name_tokens(value: str) -> tuple[str, ...]:
    # Compare order-insensitively to tolerate surname/given-name order changes.
    # Script-to-script transliteration is not inferred; extracted alternatives can be supplied.
    text = unicodedata.normalize("NFKD", str(value)).casefold()
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return tuple(sorted(re.findall(r"[^\W_]+", text, flags=re.UNICODE)))


def _name_variants(fields: dict) -> set[tuple[str, ...]]:
    values = [fields.get("full_name"), fields.get("guest_name"), fields.get("insured_name")]
    variants = fields.get("name_variants") or []
    if isinstance(variants, str):
        values.append(variants)
    else:
        values.extend(variants)
    mrz_name = fields.get("mrz_name")
    if mrz_name:
        values.append(mrz_name)
    return {_name_tokens(value) for value in values if value and _name_tokens(value)}


def _field(fields: dict, *keys):
    return next((fields.get(key) for key in keys if fields.get(key)), None)


def _add_months(value: date, months: int) -> date:
    month_index = value.month - 1 + months
    year = value.year + month_index // 12
    month = month_index % 12 + 1
    day = min(value.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def check_documents(
    documents: list[dict], *, trip: dict | None = None, requirements: dict | None = None
) -> dict:
    """Return an ephemeral canonical profile and findings; this function never logs or stores PII.

    Each document is {"doc_type": registry key/alias, "fields": extracted field mapping}.
    requirements may contain passport_validity_months, source_url, verified; all values
    should come from the destination/purpose country_requirements record.
    """
    trip = trip or {}
    requirements = requirements or {}
    findings: list[dict] = []
    normalized: list[tuple[str, dict, dict]] = []

    def add(code: str, severity: str, message: str, *, field: str = "", source_url: str = "", verified: bool = True):
        findings.append({
            "code": code, "severity": severity, "field": field, "message": message,
            "source": {"rule": "cross_document", "source_url": source_url, "verified": verified},
        })

    for doc in documents:
        fields = doc.get("fields") or {}
        doc_type = registry.resolve_type(doc.get("doc_type", "")) or str(doc.get("doc_type", "other"))
        normalized.append((doc_type, fields, doc))

    # Construct a request-scoped canonical profile from the strongest available source.
    profile: dict[str, str] = {}
    passports = [f for kind, f, _ in normalized if kind == "passport"]
    ids = [f for kind, f, _ in normalized if kind in {"cnic", "emirates_id", "saudi_national_id", "iqama"}]
    all_fields = [f for _, f, _ in normalized]
    name_source = next((f for f in passports + ids + all_fields if _field(f, "full_name", "guest_name", "insured_name")), {})
    name = _field(name_source, "full_name", "guest_name", "insured_name")
    if name:
        profile["name"] = str(name)
    passport = next(iter(passports), {})
    if passport:
        for key, aliases in {
            "passport_number": ("document_number", "passport_number"),
            "nationality": ("nationality",), "date_of_birth": ("date_of_birth",),
            "passport_expiry": ("expiry_date",),
        }.items():
            value = _field(passport, *aliases)
            if value:
                profile[key] = str(value)
    for field_name, keys in (("date_of_birth", ("date_of_birth",)), ("nationality", ("nationality",))):
        if field_name not in profile:
            value = next((_field(f, *keys) for f in ids + all_fields if _field(f, *keys)), None)
            if value:
                profile[field_name] = str(value)

    reference_names: set[tuple[str, ...]] = set()
    for kind, fields, doc in normalized:
        reference_names.update(_name_variants(fields))
    # Name token order is ignored. A differing token set may be a transliteration;
    # report it for user review instead of proposing a replacement.
    distinct_names = {n for n in reference_names if n}
    if len(distinct_names) > 1:
        add("traveller_name_mismatch", "warning", "Names differ across documents; check spelling, order, and transliteration.", field="full_name", verified=False)

    dob_values = {str(v) for f in all_fields if (v := f.get("date_of_birth"))}
    if len(dob_values) > 1:
        add("traveller_dob_mismatch", "error", "Dates of birth differ across documents.", field="date_of_birth")
    nationality_codes = {
        "PAKISTAN": "PK", "PAKISTANI": "PK", "PAK": "PK",
        "UNITED ARAB EMIRATES": "AE", "EMIRATI": "AE", "ARE": "AE",
        "SAUDI ARABIA": "SA", "SAUDI": "SA", "SAU": "SA",
    }
    nat_values = {
        nationality_codes.get(str(v).strip().upper(), str(v).strip().upper())
        for f in all_fields if (v := f.get("nationality"))
    }
    if len(nat_values) > 1:
        add("traveller_nationality_mismatch", "warning", "Nationalities differ across documents; verify the extracted values.", field="nationality")

    ticket_fields = [f for kind, f, _ in normalized if kind == "ticket"]
    trip_departure = _date(_field(trip, "departure_date", "start_date")) or next(
        (_date(_field(f, "departure_date", "start_date")) for f in ticket_fields if _field(f, "departure_date", "start_date")), None
    )
    trip_return = _date(_field(trip, "return_date", "end_date")) or next(
        (_date(_field(f, "return_date", "end_date")) for f in ticket_fields if _field(f, "return_date", "end_date")), None
    )
    validity_months = requirements.get("passport_validity_months")
    for fields in passports:
        expiry = _date(fields.get("expiry_date"))
        if trip_return and expiry and validity_months is not None:
            minimum = _add_months(trip_return, int(validity_months))
            if expiry < minimum:
                is_verified = bool(requirements.get("verified", False))
                add("passport_validity_below_destination_rule", "error" if is_verified else "warning", "Passport expiry is earlier than the configured post-return validity period.", field="expiry_date", source_url=requirements.get("source_url", ""), verified=is_verified)

    visa_docs = [f for kind, f, _ in normalized if kind == "visa"]
    for fields in visa_docs:
        visa_number = _field(fields, "passport_number", "document_number_linked_passport")
        passport_numbers = {
            str(value).replace(" ", "").upper()
            for passport_fields in passports
            if (value := _field(passport_fields, "document_number", "passport_number"))
        }
        if visa_number and passport_numbers and str(visa_number).replace(" ", "").upper() not in passport_numbers:
            add("visa_passport_number_mismatch", "error", "Visa passport number does not match the uploaded passport.", field="passport_number")
        visa_start = _date(_field(fields, "valid_from", "start_date"))
        visa_end = _date(_field(fields, "expiry_date", "valid_until", "end_date"))
        if visa_start and trip_departure and trip_departure < visa_start:
            add("trip_starts_before_visa_validity", "error", "Trip starts before the visa validity period.", field="departure_date")
        if visa_end and trip_return and trip_return > visa_end:
            add("trip_ends_after_visa_validity", "error", "Trip ends after the visa validity period.", field="return_date")

    for kind, fields, _ in normalized:
        if kind == "hotel_booking":
            check_in = _date(fields.get("check_in"))
            check_out = _date(fields.get("check_out"))
            if check_in and check_out and check_out <= check_in:
                add("hotel_date_order", "error", "Hotel check-out must be after check-in.", field="check_out")
            if check_in and trip_departure and check_in < trip_departure:
                add("hotel_outside_ticket_dates", "warning", "Hotel stay starts before the ticketed trip.", field="check_in")
            if check_out and trip_return and check_out > trip_return:
                add("hotel_outside_ticket_dates", "warning", "Hotel stay ends after the ticketed trip.", field="check_out")
            if check_out and trip_departure and check_out <= trip_departure:
                add("hotel_outside_ticket_dates", "warning", "Hotel stay ends before the ticketed trip begins.", field="check_out")
            if check_in and trip_return and check_in >= trip_return:
                add("hotel_outside_ticket_dates", "warning", "Hotel stay begins after the ticketed trip ends.", field="check_in")
        if kind == "travel_insurance":
            cover_start = _date(fields.get("coverage_start"))
            cover_end = _date(fields.get("coverage_end"))
            if cover_start and trip_departure and cover_start > trip_departure:
                add("insurance_does_not_cover_full_trip", "error", "Insurance coverage starts after the trip begins.", field="coverage_start")
            if cover_end and trip_return and cover_end < trip_return:
                add("insurance_does_not_cover_full_trip", "error", "Insurance coverage ends before the trip returns.", field="coverage_end")

    return {"profile": profile, "findings": findings}

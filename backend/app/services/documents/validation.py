"""Conservative, registry-driven travel-document checks."""
from __future__ import annotations

import re
from datetime import date, datetime

from app.services.documents import mrz, registry

_LABELS = {
    "full_name": "Full name", "document_number": "Document number", "nationality": "Nationality",
    "date_of_birth": "Date of birth", "expiry_date": "Expiry date", "issuing_country": "Issuing country",
    "valid_from": "Valid from", "departure_date": "Departure date", "return_date": "Return date",
    "check_in": "Check-in", "check_out": "Check-out", "coverage_start": "Coverage start",
    "coverage_end": "Coverage end", "vaccination_date": "Vaccination date", "permit_date": "Permit date",
}
_DATE_ORDER = (("valid_from", "expiry_date"), ("departure_date", "return_date"),
               ("check_in", "check_out"), ("coverage_start", "coverage_end"))
_NATIONALITY_ALIASES = {
    "PAK": "PK", "PAKISTANI": "PK", "PAKISTAN": "PK", "GBR": "GB", "BRITISH": "GB",
    "UK": "GB", "USA": "US", "AMERICAN": "US", "ARE": "AE", "UAE": "AE",
    "EMIRATI": "AE", "SAU": "SA", "SAUDI": "SA", "SAUDI ARABIA": "SA",
}


def _parse_date(value):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if not value:
        return None
    text = str(value).strip()
    for fmt in ("%Y-%m-%d", "%Y-%m-%d %H:%M:%S", "%d %b %Y", "%d.%m.%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            pass
    return None


def validate(doc_type: str, fields: dict | None) -> tuple[list[dict], dict]:
    """Return findings and per-field issues. Unknown or seasonal rules never hard-fail."""
    fields = fields if isinstance(fields, dict) else {}
    canonical = registry.resolve_type(doc_type) or doc_type
    config = registry.get_document(canonical)
    findings: list[dict] = []
    issues: dict[str, tuple[str, str]] = {}

    def add(field, code, severity, message, suggestion="", rule="document_validation", verified=False, source_url=""):
        findings.append({"field": field, "code": code, "severity": severity, "message": message,
                         "suggestion": suggestion, "source": {"rule": rule, "verified": verified, "source_url": source_url}})
        if field:
            previous = issues.get(field)
            rank = {"info": 0, "warning": 1, "error": 2}
            if previous is None or rank[severity] >= rank.get(previous[2], -1):
                issues[field] = (message, suggestion, severity)

    schemas = (config or {}).get("fields", {})
    for name, spec in schemas.items():
        value = fields.get(name)
        if spec.get("required") and value in (None, "", [], {}):
            label = _LABELS.get(name, name.replace("_", " ").title())
            add(name, "missing_field", "error", f"{label} is missing or could not be read.",
                "Check the original document; if the value is present, upload a clear, uncropped scan.", "required_fields", True)

    parsed_dates = {}
    for name, spec in schemas.items():
        value = fields.get(name)
        if value in (None, "") or spec.get("type") != "date":
            continue
        parsed = _parse_date(value)
        if not parsed:
            add(name, "format", "warning", f"{_LABELS.get(name, name.replace('_', ' ').title())} could not be read as a date.",
                "Check the printed date and extracted value.")
            continue
        parsed_dates[name] = parsed
        if name == "date_of_birth" and parsed > date.today():
            add(name, "invalid", "error", "Date of birth is in the future.", "Verify the printed date.")
        if name in {"expiry_date", "valid_until", "coverage_end"} and parsed < date.today():
            label = "visa or permit" if canonical == "visa" else "document"
            add(name, "expired", "error", f"The {label} validity date has passed.",
                "Contact the issuing authority or provider for renewal; do not alter the document.")

    for start_key, end_key in _DATE_ORDER:
        if start_key in parsed_dates and end_key in parsed_dates and parsed_dates[end_key] < parsed_dates[start_key]:
            add(end_key, "date_order", "error", f"{_LABELS.get(end_key, end_key)} is earlier than {_LABELS.get(start_key, start_key)}.",
                "Check both dates against the original document.")

    trip_arrival = _parse_date(fields.get("trip_arrival_date") or fields.get("departure_date"))
    if canonical == "passport" and trip_arrival and parsed_dates.get("expiry_date"):
        days_left = (parsed_dates["expiry_date"] - trip_arrival).days
        if days_left < 183:
            add("expiry_date", "passport_validity_for_entry", "warning",
                "Passport has less than six months validity after the supplied entry/departure date.",
                "Confirm the exact rule for the destination, nationality, and visa with the official authority.",
                "passport_validity", True,
                "https://visa.visitsaudi.com/Home/TermsConditions")

    name = fields.get("full_name") or fields.get("guest_name") or fields.get("insured_name") or fields.get("pilgrim_name")
    if name and re.search(r"\d", str(name)):
        add("full_name", "format", "warning", "The extracted name contains digits.", "Verify the name against the document.")

    for rule in (config or {}).get("rules", []):
        if rule.get("validator") == "pattern" and rule.get("verified"):
            field, value = rule.get("field"), fields.get(rule.get("field"))
            if value:
                try:
                    matches = re.fullmatch(rule["pattern"].removeprefix("^").removesuffix("$"), str(value).strip(), re.IGNORECASE)
                except (re.error, KeyError, TypeError):
                    continue
                if not matches:
                    add(field, "format", "warning", f"{_LABELS.get(field, field or 'Field')} does not match the published format ({rule.get('description', 'verify value')}).",
                        "Verify the OCR value and the issuing authority's format.", rule.get("id", "format"), True, rule.get("source_url", ""))
        elif rule.get("validator") == "mrz_td3" and fields.get("mrz"):
            try:
                result = mrz.parse_td3(fields["mrz"])
            except (ValueError, TypeError):
                # OCR uncertainty must not be presented as a confirmed document defect.
                continue
            if not result.valid:
                failed = [k.replace("_", " ") for k, ok in result.checks.items() if not ok]
                add("mrz", "check_digit", "warning", "MRZ check digits need manual review: " + ", ".join(failed) + ".",
                    "Compare the MRZ character-by-character with the passport. OCR can confuse similar characters.", rule.get("id", "mrz_td3"), True, rule.get("source_url", ""))
            else:
                conflicts = []
                if fields.get("document_number") and str(fields["document_number"]).replace("<", "").upper() != result.document_number:
                    conflicts.append("document number")
                if fields.get("nationality") and str(fields["nationality"]).upper() not in {result.nationality, result.issuing_country}:
                    conflicts.append("nationality")
                if conflicts:
                    add("mrz", "mrz_field_mismatch", "warning", "MRZ and printed fields differ for " + ", ".join(conflicts) + ".",
                        "Verify both readings against the original passport.", rule.get("id", "mrz_td3"), True, rule.get("source_url", ""))

    # Nationality vs issuer is meaningful for a passport only. Visa issuers
    # normally differ from the traveller's nationality (e.g. Saudi Hajj visa).
    nat, issuer = fields.get("nationality"), fields.get("issuing_country")
    if canonical == "passport" and nat and issuer:
        n = _NATIONALITY_ALIASES.get(str(nat).strip().upper(), str(nat).strip().upper())
        i = _NATIONALITY_ALIASES.get(str(issuer).strip().upper(), str(issuer).strip().upper())
        if len(n) in {2, 3} and len(i) in {2, 3} and n != i:
            add("nationality", "mismatch", "info", "Passport nationality differs from its issuing country.",
                "Confirm the OCR against the passport data page.")

    if canonical == "umrah_permit" and fields.get("status") and str(fields["status"]).casefold() not in {"confirmed", "active", "valid", "approved"}:
        add("status", "permit_status", "warning", "The permit status is not shown as active/confirmed.",
            "Check the permit in the official Nusuk service.", "permit_status_and_date", False, "https://www.nusuk.sa/")

    if canonical == "visa":
        vtype = str(fields.get("visa_type") or "").casefold()
        if "transit" in vtype or fields.get("stay_duration_hours"):
            duration = fields.get("stay_duration_hours")
            if duration not in (48, 96, "48", "96"):
                add("stay_duration_hours", "transit_visa_duration", "warning",
                    "UAE transit visas are issued for 48 or 96 hours; the extracted duration does not match those options.",
                    "Check the visa and airline/issuer record. A visa may only be needed to enter the UAE, not for every airside connection.",
                    "uae_transit_visa", True,
                    "https://u.ae/en/information-and-services/visa-and-emirates-id/residence-visas/transit-visa")

    if canonical == "vaccination_certificate":
        vaccine = " ".join(str(fields.get(k) or "") for k in ("disease", "vaccine_name")).casefold()
        if vaccine and any(word in vaccine for word in ("mening", "menveo", "menactra", "nimenrix", "acyw", "acwy")):
            travel_date = _parse_date(fields.get("trip_arrival_date"))
            dose_date = parsed_dates.get("vaccination_date")
            conjugate = any(word in (str(fields.get("vaccine_type") or vaccine)) for word in ("conjugate", "conjugated", "menveo", "menactra", "nimenrix"))
            validity_years = 5 if conjugate else 3
            if travel_date and dose_date:
                age_days = (travel_date - dose_date).days
                if age_days < 10:
                    add("vaccination_date", "vaccine_minimum_interval", "warning",
                        "The meningococcal dose is less than 10 days before the supplied arrival date.",
                        "Confirm timing and vaccine acceptance with Saudi MOH or your authorized provider.",
                        "saudi_hajj_umrah_vaccines", True,
                        "https://www.moh.gov.sa/en/healthawareness/pilgrims-health/pages/default.aspx")
                elif age_days > validity_years * 366:
                    add("vaccination_date", "vaccine_validity", "warning",
                        f"The meningococcal dose is older than the {validity_years}-year window used for this vaccine type.",
                        "Confirm the vaccine formulation and current Hajj/Umrah season requirements with Saudi MOH.",
                        "saudi_hajj_umrah_vaccines", True,
                        "https://www.moh.gov.sa/en/healthawareness/pilgrims-health/pages/default.aspx")
            else:
                add("vaccination_date", "seasonal_requirement", "info",
                    "Saudi Arabia requires meningococcal vaccination evidence for Hajj/Umrah; timing and validity depend on the vaccine formulation and season.",
                    "Provide the planned arrival date and confirm the current season requirements with Saudi MOH or your authorized provider.",
                    "saudi_hajj_umrah_vaccines", True,
                    "https://www.moh.gov.sa/en/healthawareness/pilgrims-health/pages/default.aspx")

    findings.sort(key=lambda f: (f.get("field", ""), {"error": 0, "warning": 1, "info": 2}.get(f["severity"], 3), f["code"]))
    return findings, issues


def summarize(findings: list[dict]) -> str:
    errors = sum(f["severity"] == "error" for f in findings)
    warnings = sum(f["severity"] == "warning" for f in findings)
    if not findings:
        return "No rule-based issues detected. This is not an official travel authorization or authenticity check."
    parts = []
    if errors:
        parts.append(f"{errors} error{'s' if errors != 1 else ''}")
    if warnings:
        parts.append(f"{warnings} warning{'s' if warnings != 1 else ''}")
    if not parts:
        parts.append(f"{len(findings)} note{'s' if len(findings) != 1 else ''}")
    return "Found " + " and ".join(parts) + ". Review against the original and official requirements."

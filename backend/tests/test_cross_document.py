from __future__ import annotations

from app.services.documents.cross_document import check_documents


def test_cross_document_trip_checks_and_canonical_profile():
    docs = [
        {"doc_type": "passport", "fields": {"full_name": "Amina Noor Khan", "document_number": "P1234567", "date_of_birth": "1990-01-02", "nationality": "PAK", "expiry_date": "2027-05-01"}},
        {"doc_type": "visa", "fields": {"full_name": "Khan Amina Noor", "passport_number": "P1234567", "valid_from": "2026-01-01", "expiry_date": "2026-12-05"}},
        {"doc_type": "ticket", "fields": {"full_name": "Amina Noor Khan", "departure_date": "2026-12-01", "return_date": "2026-12-10"}},
        {"doc_type": "hotel_booking", "fields": {"guest_name": "Amina Noor Khan", "property_name": "Specimen Hotel", "check_in": "2026-12-01", "check_out": "2026-12-10"}},
        {"doc_type": "travel_insurance", "fields": {"insured_name": "Amina Noor Khan", "policy_number": "SYN-001", "provider": "Specimen Cover", "coverage_start": "2026-12-01", "coverage_end": "2026-12-10"}},
    ]
    result = check_documents(docs, requirements={"passport_validity_months": 6, "source_url": "https://example.invalid/rule", "verified": True})
    assert result["profile"]["passport_number"] == "P1234567"
    codes = {f["code"] for f in result["findings"]}
    assert "passport_validity_below_destination_rule" in codes
    assert "trip_ends_after_visa_validity" in codes
    assert "traveller_name_mismatch" not in codes  # name order is ignored


def test_cross_document_reports_mismatches_without_suggesting_edits():
    docs = [
        {"doc_type": "passport", "fields": {"full_name": "A PERSON", "document_number": "P1234567", "date_of_birth": "1990-01-02", "expiry_date": "2035-01-01"}},
        {"doc_type": "visa", "fields": {"full_name": "B PERSON", "passport_number": "X7654321", "date_of_birth": "1991-01-02", "expiry_date": "2030-01-01"}},
    ]
    findings = check_documents(docs)["findings"]
    codes = {f["code"] for f in findings}
    assert {"traveller_name_mismatch", "traveller_dob_mismatch", "visa_passport_number_mismatch"} <= codes
    assert all("suggestion" not in f for f in findings)


def test_invalid_hotel_order_and_incomplete_insurance_coverage():
    docs = [
        {"doc_type": "ticket", "fields": {"departure_date": "2026-12-01", "return_date": "2026-12-10"}},
        {"doc_type": "hotel_booking", "fields": {"check_in": "2026-12-05", "check_out": "2026-12-04"}},
        {"doc_type": "travel_insurance", "fields": {"coverage_start": "2026-12-03", "coverage_end": "2026-12-08"}},
    ]
    codes = {f["code"] for f in check_documents(docs)["findings"]}
    assert "hotel_date_order" in codes
    assert "insurance_does_not_cover_full_trip" in codes

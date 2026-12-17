from __future__ import annotations

from app.services.documents import registry, validation


def test_registry_resolves_canonical_types_and_aliases():
    assert registry.resolve_type("passport_pk") == "passport"
    assert registry.resolve_type("AE_EMIRATES_ID") == "emirates_id"
    assert registry.resolve_type("unknown") is None


def test_tier_one_registry_has_schemas_and_rule_provenance():
    docs = registry.all_documents()
    for doc_type in ("passport", "cnic", "emirates_id", "saudi_national_id", "iqama", "visa", "ticket", "hotel_booking", "travel_insurance", "passport_photo"):
        assert docs[doc_type]["tier"] == 1
        assert docs[doc_type]["fields"]
        for rule in docs[doc_type]["rules"]:
            assert "source_url" in rule
            assert isinstance(rule["verified"], bool)


def test_cnic_length_is_checked_but_checksum_is_not_guessed():
    base = {"full_name": "SYNTHETIC PERSON", "document_number": "1234567890123", "date_of_birth": "1990-01-01"}
    assert not [f for f in validation.validate("cnic", base)[0] if f["field"] == "document_number"]
    findings, _ = validation.validate("cnic", {**base, "document_number": "123456789012"})
    assert any(f["code"] == "format" and f["field"] == "document_number" for f in findings)


def test_saudi_national_id_and_iqama_prefixes_are_distinct():
    fields = {"full_name": "SYNTHETIC PERSON", "document_number": "1234567890", "date_of_birth": "1990-01-01"}
    assert not any(f["field"] == "document_number" and f["code"] == "format" for f in validation.validate("saudi_national_id", fields)[0])
    assert any(f["field"] == "document_number" and f["code"] == "format" for f in validation.validate("iqama", fields)[0])


def test_emirates_id_length_and_date_format():
    fields = {"full_name": "SYNTHETIC PERSON", "document_number": "784199012345678", "date_of_birth": "not-a-date", "expiry_date": "2030-01-01"}
    findings, _ = validation.validate("emirates_id", fields)
    assert any(f["code"] == "format" and f["field"] == "date_of_birth" for f in findings)
    assert not any(f["code"] == "format" and f["field"] == "document_number" for f in findings)


def test_passport_nationality_aliases_do_not_create_false_mismatch():
    findings, _ = validation.validate("passport", {
        "full_name": "SYNTHETIC PERSON", "document_number": "P1234567",
        "date_of_birth": "1990-01-01", "expiry_date": "2030-01-01",
        "nationality": "PAK", "issuing_country": "PK",
    })
    assert not any(f["code"] == "mismatch" for f in findings)

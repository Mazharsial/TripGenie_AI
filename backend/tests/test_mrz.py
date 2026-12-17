from __future__ import annotations

import pytest

from app.services.documents.mrz import check_digit, parse_td3
from app.services.documents.validation import validate


def _td3_lines() -> list[str]:
    doc_number = "L898902C<"
    dob = "690806"
    expiry = "940623"
    optional = "ZE184226B<<<<<"
    line2_without_composite = (
        doc_number + check_digit(doc_number) + "UTO" + dob + check_digit(dob)
        + "F" + expiry + check_digit(expiry) + optional + check_digit(optional)
    )
    line2 = line2_without_composite + check_digit(
        line2_without_composite[0:10] + line2_without_composite[13:20] + line2_without_composite[21:43]
    )
    name = "P<UTOERIKSSON<<ANNA<MARIA"
    line1 = name + "<" * (44 - len(name))
    assert len(line1) == len(line2) == 44
    return [line1, line2]


def test_icao_check_digit_reference_example():
    assert check_digit("AB2134<<<") == "5"


def test_td3_round_trip_fields_and_all_check_digits():
    result = parse_td3(_td3_lines())
    assert result.valid
    assert result.document_number == "L898902C"
    assert result.issuing_country == "UTO"
    assert result.surname == "ERIKSSON"
    assert result.given_names == ("ANNA", "MARIA")
    assert result.date_of_birth_raw == "690806"
    assert result.expiry_date_raw == "940623"


def test_td3_flags_changed_check_digit_and_rejects_wrong_layout():
    lines = _td3_lines()
    lines[1] = lines[1][:9] + ("0" if lines[1][9] != "0" else "1") + lines[1][10:]
    assert not parse_td3(lines).checks["document_number"]
    with pytest.raises(ValueError):
        parse_td3(["too short", "also too short"])


def test_invalid_mrz_characters_are_rejected():
    lines = _td3_lines()
    lines[0] = lines[0][:10] + "@" + lines[0][11:]
    with pytest.raises(ValueError):
        parse_td3(lines)


def test_passport_validator_surfaces_mrz_check_digit_failures():
    lines = _td3_lines()
    lines[1] = lines[1][:9] + ("0" if lines[1][9] != "0" else "1") + lines[1][10:]
    findings, _ = validate("passport", {
        "full_name": "ANNA MARIA ERIKSSON", "document_number": "L898902C",
        "date_of_birth": "1969-08-06", "expiry_date": "2030-01-01",
        "nationality": "UTO", "issuing_country": "UTO", "mrz": lines,
    })
    assert any(f["code"] == "check_digit" and f["field"] == "mrz" for f in findings)


def test_valid_mrz_is_cross_checked_against_extracted_fields():
    findings, _ = validate("passport", {
        "full_name": "ANNA MARIA ERIKSSON", "document_number": "WRONG",
        "date_of_birth": "1969-08-06", "expiry_date": "1994-06-23",
        "nationality": "UTO", "issuing_country": "UTO", "mrz": _td3_lines(),
    })
    assert any(f["code"] == "mrz_field_mismatch" and "document number" in f["message"] for f in findings)

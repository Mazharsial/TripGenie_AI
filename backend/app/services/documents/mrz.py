"""ICAO Doc 9303 TD3 passport MRZ parsing and check digit validation."""
from __future__ import annotations

from dataclasses import dataclass


WEIGHTS = (7, 3, 1)


def character_value(char: str) -> int:
    if char == "<":
        return 0
    if "0" <= char <= "9":
        return ord(char) - ord("0")
    if "A" <= char <= "Z":
        return ord(char) - ord("A") + 10
    raise ValueError(f"Unsupported MRZ character: {char!r}")


def check_digit(value: str) -> str:
    total = sum(character_value(char) * WEIGHTS[i % 3] for i, char in enumerate(value))
    return str(total % 10)


@dataclass(frozen=True)
class MRZResult:
    document_code: str
    issuing_country: str
    surname: str
    given_names: tuple[str, ...]
    document_number: str
    nationality: str
    date_of_birth_raw: str
    sex: str
    expiry_date_raw: str
    checks: dict[str, bool]

    @property
    def valid(self) -> bool:
        return all(self.checks.values())

    @property
    def full_name(self) -> str:
        return " ".join(part for part in (self.surname, *self.given_names) if part)


def parse_td3(lines: str | list[str]) -> MRZResult:
    """Parse two TD3 lines (44 chars each), checking all four data digits and composite."""
    if isinstance(lines, str):
        rows = [line.strip().upper() for line in lines.splitlines() if line.strip()]
    else:
        if not isinstance(lines, (list, tuple)) or any(not isinstance(line, str) for line in lines):
            raise ValueError("TD3 MRZ lines must be text.")
        rows = [line.strip().upper() for line in lines]
    if len(rows) != 2 or any(len(row) != 44 for row in rows):
        raise ValueError("A TD3 MRZ must contain exactly two 44-character lines.")
    if any(any(not ("A" <= ch <= "Z" or "0" <= ch <= "9" or ch == "<") for ch in row) for row in rows):
        raise ValueError("A TD3 MRZ may contain only A-Z, 0-9, and '<'.")

    first, second = rows
    doc_number = second[0:9]
    dob = second[13:19]
    expiry = second[21:27]
    optional = second[28:42]
    checks = {
        "document_number": check_digit(doc_number) == second[9],
        "date_of_birth": check_digit(dob) == second[19],
        "expiry_date": check_digit(expiry) == second[27],
        "optional_data": check_digit(optional) == second[42],
        "composite": check_digit(second[0:10] + second[13:20] + second[21:43]) == second[43],
    }
    name_parts = first[5:44].split("<<", 1)
    surname = name_parts[0].replace("<", " ").strip()
    given = name_parts[1].replace("<", " ").split() if len(name_parts) > 1 else []
    return MRZResult(
        document_code=first[:2], issuing_country=first[2:5], surname=surname,
        given_names=tuple(given), document_number=doc_number.rstrip("<"),
        nationality=second[10:13], date_of_birth_raw=dob, sex=second[20],
        expiry_date_raw=expiry, checks=checks,
    )

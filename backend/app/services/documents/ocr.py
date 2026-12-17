"""
Document OCR / field extraction.

Primary engine: Gemini Vision (multimodal) extracts structured fields and image
locations. A deterministic mock is available only when no API key is configured,
for offline tests. A failed live request returns an unavailable result, never
sample values presented as extracted data.
"""
from __future__ import annotations

import json
from io import BytesIO

from PIL import Image

from app.core.logging import get_logger
from app.services.ai import gemini_client
from app.services.documents import mrz
from app.services.documents import registry

logger = get_logger("ocr")

BASE_FIELDS = [
    "document_type", "full_name", "document_number", "nationality",
    "date_of_birth", "expiry_date", "issuing_country", "mrz",
]


def fields_for_type(doc_type: str) -> list[str]:
    config = registry.get_document(doc_type) or {}
    return list(dict.fromkeys([*BASE_FIELDS, *config.get("fields", {}).keys()]))


def _schema_type(field: str, doc_type: str) -> str:
    spec = (registry.get_document(doc_type) or {}).get("fields", {}).get(field, {})
    return {"boolean": "BOOLEAN", "integer": "INTEGER", "number": "NUMBER"}.get(spec.get("type"), "STRING")


# Kept for callers that need a stable core field set (legacy tests/exports).
FIELDS = BASE_FIELDS

_PROMPT = (
    "You are extracting data from a travel document image/PDF. Return ONLY a JSON object "
    "with these keys (use null if not present): "
    + ", ".join(FIELDS)
    + ". Dates must be ISO format YYYY-MM-DD. Names and numbers exactly as printed. "
    "For a passport, transcribe the machine-readable zone (MRZ) separately and exactly, "
    "preserving its two 44-character lines separated by a newline; use null if unreadable or absent. "
    "Include a tight bounding box for each visible field's printed value. Coordinates are integer "
    "x, y, width, height on a 0..1000 scale, origin top-left, relative to the supplied image. "
    "Use null for a field that is not visible; never guess. "
    "Do not include any text outside the JSON."
)

_BOX_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        key: {"type": "INTEGER"}
        for key in ("x", "y", "width", "height")
    },
    "required": ["x", "y", "width", "height"],
}
_OCR_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        **{key: {"type": "STRING", "nullable": True} for key in FIELDS},
        "field_boxes": {
            "type": "OBJECT",
            "properties": {
                key: {**_BOX_SCHEMA, "nullable": True} for key in FIELDS
            },
            "required": FIELDS,
        },
    },
    "required": [*FIELDS, "field_boxes"],
}


def _mrz_zoom(file_bytes: bytes, mime: str) -> tuple[bytes, str] | None:
    """Create a focused enlargement of the lower passport zone for the same vision call."""
    if mime not in {"image/jpeg", "image/png"}:
        return None
    try:
        with Image.open(BytesIO(file_bytes)) as image:
            width, height = image.size
            crop = image.crop((0, int(height * 0.66), width, height)).convert("RGB")
            # Upscaling gives the vision model a separate, focused view of the MRZ
            # without adding a second API request or changing the displayed image.
            crop = crop.resize((crop.width * 2, crop.height * 2), Image.Resampling.LANCZOS)
            output = BytesIO()
            crop.save(output, format="JPEG", quality=94, optimize=True)
            return output.getvalue(), "image/jpeg"
    except (OSError, ValueError):
        return None


def _parse_boxes(value, allowed_fields: set[str] | None = None) -> dict[str, dict[str, int]]:
    """Keep only plausible normalized boxes returned by the vision model."""
    if not isinstance(value, dict):
        return {}
    boxes = {}
    for field, box in value.items():
        if (field not in (allowed_fields or set(FIELDS))) or not isinstance(box, dict):
            continue
        try:
            coords = {key: int(box[key]) for key in ("x", "y", "width", "height")}
        except (KeyError, TypeError, ValueError):
            continue
        x, y, width, height = (coords[k] for k in ("x", "y", "width", "height"))
        if (0 <= x < 1000 and 0 <= y < 1000 and 0 < width <= 1000 - x
                and 0 < height <= 1000 - y):
            boxes[field] = coords
    return boxes


def _normalize_mrz(value):
    """Normalize OCR whitespace and restore omitted MRZ filler only when verified."""
    if not isinstance(value, str):
        return value
    lines = ["".join(line.upper().split()) for line in value.splitlines() if line.strip()]
    # Some vision responses preserve the two rows as one 88-character string.
    if len(lines) == 1 and len(lines[0]) == 88:
        lines = [lines[0][:44], lines[0][44:]]
    if len(lines) != 2 or any(len(line) > 44 for line in lines):
        return value

    first, second = lines
    valid_chars = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789<"
    if any(ch not in valid_chars for ch in first + second):
        return value
    if len(first) < 44:
        first = first.ljust(44, "<")
    if len(second) < 44 and len(second) >= 2 and second[-2:].isdigit():
        candidate = second[:-2] + "<" * (44 - len(second)) + second[-2:]
        try:
            if mrz.parse_td3([first, candidate]).valid:
                return f"{first}\n{candidate}"
        except ValueError:
            pass
    # Always return the cleaned transcription when its two lines are already
    # complete. Previously this returned the raw OCR string, so spaces or line
    # formatting from Gemini made a correctly read MRZ fail TD3 parsing.
    if len(first) == len(second) == 44:
        return f"{first}\n{second}"
    return value


def _parse_json(text: str) -> dict:
    t = text.strip()
    if t.startswith("```"):
        t = t.strip("`")
        if t.lower().startswith("json"):
            t = t[4:]
    start, end = t.find("{"), t.rfind("}")
    if start != -1 and end != -1:
        t = t[start : end + 1]
    return json.loads(t)


def _mock_fields() -> dict:
    # Intentionally contains issues (expired passport, missing nationality) so the
    # validation layer has something to detect in offline/CI runs.
    return {
        "document_type": "passport",
        "full_name": "JOHN DOE",
        "document_number": "P1234567",
        "nationality": None,
        "date_of_birth": "1990-05-14",
        "expiry_date": "2021-03-01",
        "issuing_country": "PK",
        "mrz": None,
    }


async def extract(file_bytes: bytes, mime: str, doc_type: str) -> tuple[dict, float, str, dict]:
    """Return (fields, overall_confidence, engine, normalized field boxes)."""
    fields_to_extract = fields_for_type(doc_type)
    fields_prompt = (
        "Extract only these fields for the selected document type; return null when absent: "
        + ", ".join(fields_to_extract)
        + ". Return all dates as YYYY-MM-DD, booleans as JSON booleans, and numbers as JSON numbers. "
        "Never infer a value from the selected type. For a passport, transcribe TD3 MRZ as two separate 44-character rows."
    )
    schema = {
        "type": "OBJECT",
        "properties": {
            **{key: {"type": _schema_type(key, doc_type), "nullable": True} for key in fields_to_extract},
            "field_boxes": {"type": "OBJECT", "properties": {
                key: {**_BOX_SCHEMA, "nullable": True} for key in fields_to_extract
            }, "required": fields_to_extract},
        },
        "required": [*fields_to_extract, "field_boxes"],
    }
    if gemini_client.is_configured():
        try:
            raw = await gemini_client.generate_vision(
                prompt=(f"{fields_prompt}\n{_PROMPT}\nThe user says this is a {doc_type}. "
                        "For a passport, the second image is an enlarged crop of the bottom of the same page; "
                        "use it to transcribe both MRZ rows precisely, including every '<' filler. "
                        "Do not report an MRZ issue solely because OCR could not transcribe it."),
                file_bytes=file_bytes, mime=mime, response_schema=schema,
                max_output_tokens=600,
                additional_images=[zoom] if doc_type == "passport" and (zoom := _mrz_zoom(file_bytes, mime)) else None,
            )
            payload = _parse_json(raw)
            boxes = _parse_boxes(payload.get("field_boxes"), set(fields_to_extract))
            fields = {
                k: (payload.get(k).strip() if isinstance(payload.get(k), str) else payload.get(k))
                for k in fields_to_extract
            }
            for key, value in fields.items():
                if isinstance(value, str) and value.casefold() in {"", "null", "none", "n/a", "unknown", "—", "-"}:
                    fields[key] = None
            fields["mrz"] = _normalize_mrz(fields.get("mrz"))
            if fields.get("mrz"):
                try:
                    parsed_mrz = mrz.parse_td3(fields["mrz"])
                except ValueError:
                    parsed_mrz = None
                if parsed_mrz and parsed_mrz.valid:
                    if not fields.get("nationality"):
                        fields["nationality"] = parsed_mrz.nationality
                    if not fields.get("issuing_country"):
                        fields["issuing_country"] = parsed_mrz.issuing_country
            present = sum(1 for v in fields.values() if v)
            required = [key for key, spec in (registry.get_document(doc_type) or {}).get("fields", {}).items()
                        if spec.get("required")]
            confidence = round(sum(bool(fields.get(k)) for k in required) / len(required), 2) if required else round(present / max(1, len(fields_to_extract)), 2)
            return fields, confidence, "gemini-vision", boxes
        except Exception as exc:  # noqa: BLE001 - report live-service failures without inventing data
            logger.warning("ocr_fallback", error=str(exc))
            # A configured live service failing must not make synthetic sample data look
            # like facts extracted from the user's document.
            return {key: None for key in fields_to_extract}, 0.0, "unavailable", {}
    return _mock_fields(), 0.4, "mock", {}

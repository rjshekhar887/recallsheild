import csv
import io
import re
from pathlib import Path

import fitz

from ..ocr.tesseract_adapter import TesseractOCR


MEDICINE_PATTERN = re.compile(
    r"(?i)\b(amoxicillin|metformin|lisinopril|azithromycin|paracetamol|ciprofloxacin)\b"
)
BATCH_PATTERN = re.compile(r"(?i)\b(?:batch(?:\s*(?:no|number|#)?)?|lot)\s*[:\-]?\s*([A-Z0-9][A-Z0-9\-]{3,20})")
MANUFACTURER_PATTERN = re.compile(
    r"(?i)\b(?:mfg|manufactured\s+by|manufacturer)\s*[:\-]\s*([A-Za-z][A-Za-z0-9 &.\-]{2,60})"
)


def classify_document(text: str, hint: str | None = None) -> str:
    if hint:
        return hint.lower()
    lower = text.lower()
    if "invoice" in lower or "hsn" in lower:
        return "pharmaceutical_invoice"
    if "opening stock" in lower or "closing stock" in lower or "stock register" in lower:
        return "inventory_register"
    if "batch" in lower or "manufacturer" in lower:
        return "medicine_packaging"
    return "unknown"


def extract_pdf_text(path: Path) -> str:
    parts = []
    with fitz.open(path) as document:
        for page in document:
            parts.append(page.get_text("text"))
    return "\n".join(parts)


def extract_text(path: Path, hint: str | None = None) -> tuple[str, str, float]:
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return extract_pdf_text(path), "pdf", 1.0
    if suffix == ".csv":
        return path.read_text(encoding="utf-8-sig"), "csv", 1.0
    if suffix in {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff"}:
        ocr = TesseractOCR()
        if not ocr.available:
            raise RuntimeError("Tesseract OCR is not available")
        text, confidence = ocr.extract_text(str(path))
        return text, "image", confidence
    return path.read_text(encoding="utf-8", errors="replace"), "text", 0.8


def parse_structured_text(text: str, document_type: str) -> tuple[dict, list, list]:
    fields = {}
    warnings = []

    medicine_match = MEDICINE_PATTERN.search(text)
    batch_match = BATCH_PATTERN.search(text)
    manufacturer_match = MANUFACTURER_PATTERN.search(text)

    fields["medicine_name"] = medicine_match.group(1).title() if medicine_match else None
    fields["batch_number"] = batch_match.group(1).strip().upper() if batch_match else None
    fields["manufacturer"] = manufacturer_match.group(1).strip().title() if manufacturer_match else None

    line_items = []
    if document_type in {"pharmaceutical_invoice", "inventory_register"}:
        for line in text.splitlines():
            batch = BATCH_PATTERN.search(line)
            medicine = MEDICINE_PATTERN.search(line)
            if batch or medicine:
                quantity_match = re.search(
                    r"(?i)\b(?:qty|quantity|stock)\s*[:=]\s*(\d+(?:\.\d+)?)\b",
                    line,
                )
                quantity = None
                if quantity_match:
                    quantity_text = quantity_match.group(1)
                    quantity = float(quantity_text) if "." in quantity_text else int(quantity_text)
                line_items.append({
                    "medicine_name": medicine.group(1).title() if medicine else None,
                    "batch_number": batch.group(1).upper() if batch else None,
                    "manufacturer": None,
                    "quantity": quantity,
                    "quantity_unit": "units",
                    "source_line": line,
                })

    if document_type == "pharmaceutical_invoice" and not line_items:
        warnings.append("Invoice parsed without recognizable line items.")
    if not fields["batch_number"]:
        warnings.append("Batch number could not be extracted.")
    if not fields["medicine_name"]:
        warnings.append("Medicine name could not be extracted.")

    return fields, line_items, warnings


def parse_csv_inventory(path: Path) -> tuple[dict, list, list]:
    text = path.read_text(encoding="utf-8-sig")
    reader = csv.DictReader(io.StringIO(text))
    line_items = []
    warnings = []
    for row in reader:
        normalized = {str(key).strip().lower().replace(" ", "_"): value for key, value in row.items()}
        quantity = normalized.get("quantity") or normalized.get("stock") or normalized.get("units")
        try:
            parsed_quantity = int(quantity) if quantity else None
        except ValueError:
            parsed_quantity = quantity
        line_items.append({
            "medicine_name": normalized.get("medicine_name") or normalized.get("medicine") or normalized.get("product"),
            "batch_number": (normalized.get("batch_number") or normalized.get("batch") or "").upper() or None,
            "manufacturer": normalized.get("manufacturer"),
            "quantity": parsed_quantity,
            "quantity_unit": normalized.get("quantity_unit") or normalized.get("unit") or "units",
        })
    if not line_items:
        warnings.append("Inventory CSV contains no data rows.")
    return {"record_count": len(line_items)}, line_items, warnings

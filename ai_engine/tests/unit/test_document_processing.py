from pathlib import Path

from app.extraction.document_processing import parse_csv_inventory, parse_structured_text


def test_packaging_text_extraction():
    text = "Manufacturer: MediCore Pharmaceuticals\nBatch No: RX-48291\nAmoxicillin 500mg"

    fields, line_items, warnings = parse_structured_text(text, "medicine_packaging")

    assert fields["medicine_name"] == "Amoxicillin"
    assert fields["batch_number"] == "RX-48291"
    assert fields["manufacturer"] == "Medicore Pharmaceuticals"
    assert line_items == []


def test_csv_inventory_extraction(tmp_path: Path):
    csv_path = tmp_path / "inventory.csv"
    csv_path.write_text(
        "medicine_name,batch_number,manufacturer,quantity,quantity_unit\n"
        "Amoxicillin,RX-48291,MediCore Pharmaceuticals,120,units\n",
        encoding="utf-8",
    )

    fields, line_items, warnings = parse_csv_inventory(csv_path)

    assert fields["record_count"] == 1
    assert line_items[0]["batch_number"] == "RX-48291"
    assert line_items[0]["quantity"] == 120
    assert warnings == []


def test_batch_number_suffix_is_not_inferred_as_invoice_quantity():
    text = "Invoice\nAmoxicillin Batch: RX-48291"

    _, line_items, _ = parse_structured_text(text, "pharmaceutical_invoice")

    assert line_items[0]["batch_number"] == "RX-48291"
    assert line_items[0]["quantity"] is None


def test_invoice_quantity_requires_an_explicit_quantity_label():
    text = "Invoice\nAmoxicillin Batch: RX-48291 Qty: 24"

    _, line_items, _ = parse_structured_text(text, "pharmaceutical_invoice")

    assert line_items[0]["batch_number"] == "RX-48291"
    assert line_items[0]["quantity"] == 24

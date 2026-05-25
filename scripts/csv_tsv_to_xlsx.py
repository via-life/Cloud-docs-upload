#!/usr/bin/env python3
"""Convert CSV/TSV text data to an XLSX workbook for stable Feishu Sheet import."""

from __future__ import annotations

import argparse
import csv
from pathlib import Path


def sniff_dialect(sample: str, delimiter: str | None) -> csv.Dialect:
    if delimiter:
        class Fixed(csv.excel):
            pass

        Fixed.delimiter = delimiter
        return Fixed
    return csv.Sniffer().sniff(sample, delimiters=",\t;|")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("input", type=Path)
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--delimiter", default=None)
    parser.add_argument("--encoding", default="utf-8-sig")
    parser.add_argument("--sheet-name", default="Sheet1")
    args = parser.parse_args()

    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill
    except Exception as exc:  # pragma: no cover - dependency guidance path
        raise SystemExit("Missing openpyxl. Install with: python -m pip install openpyxl") from exc

    source = args.input.resolve()
    output = (args.output or source.with_suffix(".xlsx")).resolve()
    text = source.read_text(encoding=args.encoding)
    dialect = sniff_dialect(text[:4096], args.delimiter)

    wb = Workbook()
    ws = wb.active
    ws.title = args.sheet_name[:31] or "Sheet1"
    reader = csv.reader(text.splitlines(), dialect)
    for row in reader:
        ws.append(row)

    if ws.max_row:
        fill = PatternFill("solid", fgColor="F2F4F7")
        for cell in ws[1]:
            cell.font = Font(bold=True)
            cell.fill = fill
    for col in ws.columns:
        length = max(len(str(cell.value or "")) for cell in col)
        ws.column_dimensions[col[0].column_letter].width = min(max(length + 2, 10), 48)

    wb.save(output)
    print(f"output: {output}")
    print(f"rows: {ws.max_row}")
    print(f"columns: {ws.max_column}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Render a PDF to PNG pages and report basic blank-page QA metrics."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path


def run(cmd: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, text=True, capture_output=True, check=False)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--out-dir", type=Path, default=None)
    parser.add_argument("--dpi", type=int, default=120)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    pdf = args.pdf.resolve()
    if not pdf.exists():
        raise SystemExit(f"PDF not found: {pdf}")

    pdfinfo = shutil.which("pdfinfo")
    pdftoppm = shutil.which("pdftoppm")
    if not pdfinfo:
        raise SystemExit("Missing pdfinfo. Install Poppler or TeX Live Poppler tools.")
    if not pdftoppm:
        raise SystemExit("Missing pdftoppm. Install Poppler or TeX Live Poppler tools.")

    out_dir = (args.out_dir or pdf.with_name(pdf.stem + "_pages")).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob("page-*.png"):
        old.unlink()

    info = run([pdfinfo, str(pdf)])
    if info.returncode != 0:
        raise SystemExit(info.stderr or info.stdout)

    render = run([pdftoppm, "-png", "-r", str(args.dpi), str(pdf), str(out_dir / "page")])
    if render.returncode != 0:
        raise SystemExit(render.stderr or render.stdout)

    try:
        from PIL import Image, ImageStat
    except Exception as exc:  # pragma: no cover - dependency guidance path
        raise SystemExit("Missing Pillow. Install with: python -m pip install pillow") from exc

    pages = []
    for path in sorted(out_dir.glob("page-*.png")):
        image = Image.open(path).convert("L")
        hist = image.histogram()
        total = image.width * image.height
        nonwhite = sum(hist[:248])
        stat = ImageStat.Stat(image)
        pages.append(
            {
                "name": path.name,
                "width": image.width,
                "height": image.height,
                "bytes": path.stat().st_size,
                "nonwhite_pct": round(nonwhite / total * 100, 2),
                "stddev": round(stat.stddev[0], 2),
            }
        )

    report = {
        "pdf": str(pdf),
        "out_dir": str(out_dir),
        "page_images": len(pages),
        "low_content_pages": [p for p in pages if p["nonwhite_pct"] < 0.5],
        "pages": pages,
    }

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"PDF: {pdf}")
        print(f"Rendered pages: {len(pages)}")
        print(f"Output dir: {out_dir}")
        if report["low_content_pages"]:
            print("Low-content pages:")
            for page in report["low_content_pages"]:
                print(f"  {page['name']}: {page['nonwhite_pct']}%")
        else:
            print("Low-content pages: none")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

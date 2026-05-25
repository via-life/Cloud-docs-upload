#!/usr/bin/env python3
"""Convert an EML message into Feishu-ready fidelity artifacts.

Outputs:
- <stem>_feishu_render.html
- <stem>_feishu_fidelity.pdf
- Optional <stem>_feishu_display.docx
- Optional <stem>_feishu_editable.docx
"""

from __future__ import annotations

import argparse
import mimetypes
import re
import shutil
import subprocess
import sys
from email import policy
from email.parser import BytesParser
from html import escape
from pathlib import Path


def require_lxml():
    try:
        from lxml import html
    except Exception as exc:  # pragma: no cover - dependency guidance path
        raise SystemExit("Missing lxml. Install with: python -m pip install lxml") from exc
    return html


def extract_eml(eml_path: Path, out_dir: Path) -> tuple[Path, int, int]:
    html_mod = require_lxml()
    assets = out_dir / "assets"
    assets.mkdir(parents=True, exist_ok=True)
    msg = BytesParser(policy=policy.default).parsebytes(eml_path.read_bytes())
    html_text = None
    plain_text = None
    cid_map: dict[str, str] = {}
    asset_count = 0

    for part in msg.walk():
        if part.is_multipart():
            continue
        ctype = part.get_content_type()
        if ctype == "text/html":
            html_text = part.get_content()
            continue
        if ctype == "text/plain":
            plain_text = part.get_content()
            continue

        payload = part.get_payload(decode=True) or b""
        filename = part.get_filename() or ""
        cid = (part.get("content-id") or "").strip("<>")
        is_image = ctype.startswith("image/") or filename.lower().endswith(
            (".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".svg")
        )
        if not payload or not is_image:
            continue
        asset_count += 1
        ext = Path(filename).suffix.lower() or mimetypes.guess_extension(ctype) or ".png"
        out_asset = assets / f"cid_{asset_count:03d}{ext}"
        out_asset.write_bytes(payload)
        rel = "assets/" + out_asset.name
        for key in (cid, filename, f"cid:{cid}", f"cid:{filename}"):
            if key and key != "cid:":
                cid_map[key.strip("<>").lower()] = rel

    if html_text:
        doc = html_mod.fromstring(html_text)
        for bad in doc.xpath(".//script|.//style|.//meta|.//link"):
            bad.drop_tree()
        missing_cid = 0
        for img in list(doc.xpath(".//img")):
            src = (img.get("src") or "").strip()
            key = src.lower()
            mapped = cid_map.get(key)
            if not mapped and key.startswith("cid:"):
                bare = src[4:].strip("<>").lower()
                mapped = cid_map.get(bare) or cid_map.get("cid:" + bare)
            if mapped:
                img.set("src", mapped)
            elif key.startswith("cid:"):
                missing_cid += 1
                img.drop_tree()

        head = doc.find(".//head")
        if head is None:
            head = html_mod.Element("head")
            doc.insert(0, head)
        style = html_mod.Element("style")
        style.text = (
            "\n@page { size: A4; margin: 10mm; }\n"
            "html, body { -webkit-print-color-adjust: exact !important; print-color-adjust: exact !important; }\n"
            "img { max-width: 100%; height: auto; page-break-inside: avoid; }\n"
            "table { page-break-inside: auto; }\n"
            "tr { page-break-inside: avoid; page-break-after: auto; }\n"
        )
        head.append(style)
        rendered = html_mod.tostring(doc, encoding="unicode", method="html")
    else:
        missing_cid = 0
        rendered = (
            "<!doctype html><html><head><meta charset='utf-8'></head><body><pre>"
            + escape(plain_text or "")
            + "</pre></body></html>"
        )

    html_path = out_dir / f"{eml_path.stem}_feishu_render.html"
    html_path.write_text(rendered, encoding="utf-8")
    return html_path, asset_count, missing_cid


def find_browser(explicit: str | None) -> str:
    candidates = []
    if explicit:
        candidates.append(explicit)
    candidates.extend(
        [
            shutil.which("msedge") or "",
            shutil.which("chrome") or "",
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        ]
    )
    for candidate in candidates:
        if candidate and Path(candidate).exists():
            return candidate
    raise SystemExit("No Edge/Chrome executable found. Pass --browser or install a browser.")


def print_pdf(html_path: Path, pdf_path: Path, browser: str) -> None:
    try:
        from playwright.sync_api import sync_playwright
    except Exception as exc:  # pragma: no cover - dependency guidance path
        raise SystemExit("Missing playwright. Install with: python -m pip install playwright") from exc

    with sync_playwright() as p:
        b = p.chromium.launch(
            executable_path=browser,
            headless=True,
            args=["--disable-gpu", "--no-sandbox", "--allow-file-access-from-files"],
        )
        page = b.new_page(viewport={"width": 1200, "height": 1600}, device_scale_factor=1)
        page.goto(html_path.resolve().as_uri(), wait_until="networkidle", timeout=60000)
        page.emulate_media(media="print")
        page.pdf(
            path=str(pdf_path),
            format="A4",
            print_background=True,
            display_header_footer=False,
            margin={"top": "10mm", "right": "10mm", "bottom": "10mm", "left": "10mm"},
            prefer_css_page_size=True,
            scale=1,
        )
        b.close()


def render_pdf_pages(pdf_path: Path, pages_dir: Path, dpi: int) -> list[Path]:
    pdftoppm = shutil.which("pdftoppm")
    if not pdftoppm:
        print("WARN: pdftoppm not found; skipping PDF page rendering.", file=sys.stderr)
        return []
    pages_dir.mkdir(parents=True, exist_ok=True)
    for old in pages_dir.glob("page-*.png"):
        old.unlink()
    result = subprocess.run(
        [pdftoppm, "-png", "-r", str(dpi), str(pdf_path), str(pages_dir / "page")],
        text=True,
        capture_output=True,
        check=False,
    )
    if result.returncode != 0:
        print(result.stderr or result.stdout, file=sys.stderr)
        return []
    return sorted(pages_dir.glob("page-*.png"))


def build_display_docx(page_images: list[Path], out_docx: Path) -> None:
    try:
        from docx import Document
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        from docx.shared import Inches, Pt
    except Exception as exc:  # pragma: no cover - dependency guidance path
        raise SystemExit("Missing python-docx. Install with: python -m pip install python-docx") from exc

    doc = Document()
    section = doc.sections[0]
    section.page_width = Inches(8.27)
    section.page_height = Inches(11.69)
    section.top_margin = section.bottom_margin = Inches(0.15)
    section.left_margin = section.right_margin = Inches(0.15)
    doc.styles["Normal"].font.size = Pt(10)
    for index, image in enumerate(page_images):
        para = doc.add_paragraph()
        para.alignment = WD_ALIGN_PARAGRAPH.CENTER
        para.paragraph_format.space_before = Pt(0)
        para.paragraph_format.space_after = Pt(0)
        para.add_run().add_picture(str(image), width=Inches(7.97))
        if index != len(page_images) - 1:
            doc.add_page_break()
    doc.save(out_docx)


def build_editable_docx(html_path: Path, out_docx: Path, work_dir: Path) -> None:
    try:
        import pypandoc
    except Exception as exc:  # pragma: no cover - dependency guidance path
        raise SystemExit("Missing pypandoc_binary. Install with: python -m pip install pypandoc_binary") from exc
    pypandoc.convert_file(
        str(html_path),
        "docx",
        outputfile=str(out_docx),
        extra_args=["--standalone", "--resource-path", str(work_dir), "--wrap=none"],
    )


def safe_suffix(stem: str) -> str:
    return re.sub(r"[^\w\u4e00-\u9fff.-]+", "_", stem)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("eml", type=Path)
    parser.add_argument("--out-dir", type=Path, default=None)
    parser.add_argument("--browser", default=None)
    parser.add_argument("--dpi", type=int, default=120)
    parser.add_argument("--display-docx", action="store_true")
    parser.add_argument("--editable-docx", action="store_true")
    args = parser.parse_args()

    eml = args.eml.resolve()
    if not eml.exists():
        raise SystemExit(f"EML not found: {eml}")
    stem = safe_suffix(eml.stem)
    out_dir = (args.out_dir or eml.with_name(stem + "_feishu_artifacts")).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    html_path, assets, missing_cid = extract_eml(eml, out_dir)
    pdf_path = out_dir / f"{stem}_feishu_fidelity.pdf"
    print_pdf(html_path, pdf_path, find_browser(args.browser))
    page_images = render_pdf_pages(pdf_path, out_dir / "pages", args.dpi)

    outputs = {"html": str(html_path), "pdf": str(pdf_path), "assets": assets, "missing_cid": missing_cid}
    if args.display_docx:
        if not page_images:
            raise SystemExit("Cannot build display DOCX without rendered page images.")
        display_docx = out_dir / f"{stem}_feishu_display.docx"
        build_display_docx(page_images, display_docx)
        outputs["display_docx"] = str(display_docx)
    if args.editable_docx:
        editable_docx = out_dir / f"{stem}_feishu_editable.docx"
        build_editable_docx(html_path, editable_docx, out_dir)
        outputs["editable_docx"] = str(editable_docx)
    for key, value in outputs.items():
        print(f"{key}: {value}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

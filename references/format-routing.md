# Format Routing

Use this reference after `cloud-docs-upload` triggers and the source file type is known.

## Destination Matrix

| Source | Preferred Feishu destination | Preferred WeCom destination | Fidelity fallback | Notes |
|---|---|---|---|---|
| `.eml` | Feishu Drive PDF, or fixed-layout DOCX imported only when a Doc container is required | WeDrive PDF file | High-fidelity PDF from rendered HTML | Native editable Docs are secondary because email HTML tables/images often shift. |
| `.docx` | Native Feishu Doc import | WeDrive DOCX file | PDF upload | Use Feishu native import when editing/collaboration matters; WeCom defaults to file storage. |
| `.pdf` | Feishu Drive PDF | WeDrive PDF file | OCR/native Doc only with user consent | PDF-to-native conversion can lose layout and reading order. |
| `.xlsx`, `.xls` | Native Feishu Sheet import | WeDrive workbook file | Original workbook upload | Verify formulas, merged cells, sheet names, and row/column counts. |
| `.csv`, `.tsv` | Feishu Sheet import; XLSX wrapper if stability matters | WeDrive CSV/TSV or XLSX wrapper file | Original CSV/TSV upload | Convert to XLSX first for encoding, column types, formatting, or multi-table delivery. |

## EML Recipe

Bundled script: `scripts/eml_to_feishu_artifacts.py`.

1. Parse the message:
   - `BytesParser(policy=policy.default).parsebytes(path.read_bytes())`
   - Read headers: subject, from, to, date.
   - Select `text/html`; keep `text/plain` only as fallback.
2. Extract assets:
   - Save inline images with `Content-ID`.
   - Map both `cid:<id>` and `<id>` to local relative paths.
   - Count extracted assets and missing CID references.
3. Prepare HTML:
   - Preserve original inline styles.
   - Replace CID image sources with local files.
   - Add minimal print CSS only: A4 page, margins, print background, page-break hints.
   - Do not rewrite email tables into new layouts if visual fidelity is the goal.
4. Print PDF:
   - Prefer Playwright with installed Edge/Chrome.
   - Use `print_background=True`, `display_header_footer=False`, A4, and stable margins.
   - If using browser command-line printing, verify no browser header/footer appears.
5. Review PDF:
   - `pdfinfo` for page count and page size.
   - `pdftoppm -png -r 120 input.pdf output-prefix` for page images.
   - Check page count equals rendered image count, no blank pages, and inspect first/middle/last pages.
6. Build optional DOCX display copy:
   - Rendered PDF pages become one full-page image per DOCX page.
   - Label as display/fixed-layout copy, not editable source.
7. Build optional editable DOCX:
   - Use Pandoc/pypandoc from prepared HTML.
   - Treat as best-effort and inspect for table/image drift.

Example:

```powershell
python skills\cloud-docs-upload\scripts\eml_to_feishu_artifacts.py .\weekly.eml --display-docx --editable-docx
python skills\cloud-docs-upload\scripts\pdf_render_qa.py .\weekly_feishu_artifacts\weekly_feishu_fidelity.pdf
```

## DOCX Recipe

1. Inspect whether the user wants editing or exact appearance.
2. For native Feishu Doc:
   - Upload/import the original DOCX if it is already clean.
   - Run Documents render QA when available before upload.
3. For exact appearance:
   - Export/render to PDF and upload the PDF.
   - If Feishu Doc container is required, create a fixed-layout DOCX from rendered pages.
4. After native import, inspect title, first section, major tables, and images.

## PDF Recipe

Bundled script: `scripts/pdf_render_qa.py`.

1. Keep the PDF as the authoritative high-fidelity artifact.
2. Render to PNG pages for QA when possible.
3. Upload to Feishu Drive.
4. Convert to native Doc only when the user explicitly asks for editability and accepts OCR/layout loss.

## Excel/CSV Recipe

Bundled script for CSV/TSV: `scripts/csv_tsv_to_xlsx.py`.

1. Use the Spreadsheets skill to inspect workbook structure:
   - sheet names
   - dimensions
   - formulas
   - merged cells
   - charts/images if any
2. For `.xlsx`/`.xls`, upload/import as Feishu Sheet.
3. For `.csv`/`.tsv`, detect encoding and delimiter; convert to `.xlsx` when:
   - Chinese text or mixed encodings are present
   - column typing matters
   - formatting should be applied
   - multiple tables need separation
4. After upload/import, verify sheet names, row/column counts, and sample cells.

Example:

```powershell
python skills\cloud-docs-upload\scripts\csv_tsv_to_xlsx.py .\data.csv --output .\data_飞书导入版.xlsx
```

## Upload Rules

Bundled OpenAPI scripts:

- `scripts/cloud_docs_upload.py`: common dispatcher.
- `scripts/feishu_openapi_import.py`: Feishu-specific upload/import.
- `scripts/wework_wedrive_upload.py`: WeCom-specific WeDrive upload.

- Prefer OpenAPI when the user provides `FEISHU_ACCESS_TOKEN` and `folder_token`.
- Accept `folder_token` as either a Drive folder token/URL or a Wiki node token/URL; use `--file-format` to honor the user's chosen delivery format.
- Use `--file-format pdf` for direct PDF/file upload. If the destination is a Wiki node, upload the PDF to Drive first and move it into Wiki as a file node.
- Use `--file-format docx`, `excel`, `csv`, `tsv`, or `markdown` for native Feishu import. If the destination is a Wiki node, import first and then move the object into Wiki.
- For WeCom, prefer OpenAPI when the user provides `WEWORK_ACCESS_TOKEN` and a WeDrive destination:
  - `WEWORK_FOLDER_TOKEN=spaceid=<spaceid>;fatherid=<fatherid>`
  - `WEWORK_FOLDER_TOKEN=<spaceid>:<fatherid>`
  - `WEWORK_FOLDER_TOKEN=selected_ticket=<selected_ticket>`
- For WeCom, upload PDF/DOCX/XLSX/CSV/TSV as WeDrive files. Do not claim native conversion parity with Feishu.
- For WeCom files larger than 10 MB, require `WEWORK_BLOCK_SHA_TOOL` pointing to the official block-SHA binary before using chunk upload.
- Prefer Chrome automation only when OpenAPI credentials are unavailable and the user's browser session is already logged in.
- Use Feishu web UI file upload/import controls or an approved connector/API.
- Use absolute paths with file chooser APIs.
- Stop for QR login, SSO, CAPTCHA, or permission prompts.
- Never inspect cookies, local storage, passwords, or token files.
- If enterprise/browser policy blocks Feishu, do not bypass it. Return local artifacts and tell the user which file to upload.

OpenAPI examples:

```powershell
# Common entrypoint
python skills\cloud-docs-upload\scripts\cloud_docs_upload.py .\report.pdf --provider feishu --file-format pdf
python skills\cloud-docs-upload\scripts\cloud_docs_upload.py .\report.pdf --provider wework --file-format pdf

# Feishu direct entrypoint
$env:FEISHU_ACCESS_TOKEN = "<feishu_user_access_token>"
$env:FEISHU_FOLDER_TOKEN = "<drive_folder_or_wiki_node_token_or_url>"
python skills\cloud-docs-upload\scripts\feishu_openapi_import.py .\report.pdf --file-format pdf
python skills\cloud-docs-upload\scripts\feishu_openapi_import.py .\report.docx --file-format docx
python skills\cloud-docs-upload\scripts\feishu_openapi_import.py .\table.xlsx --file-format excel

# WeCom direct entrypoint
$env:WEWORK_ACCESS_TOKEN = "<wework_access_token>"
$env:WEWORK_FOLDER_TOKEN = "spaceid=<spaceid>;fatherid=<fatherid>"
python skills\cloud-docs-upload\scripts\wework_wedrive_upload.py .\report.pdf --file-format pdf
```

## Naming

Use Chinese suffixes when working with Chinese project files:

- `_飞书高保真版.pdf`
- `_飞书显示稿.docx`
- `_飞书可编辑版.docx`
- `_飞书表格版.xlsx`
- `_飞书导入版.xlsx`

Keep the original source file untouched.

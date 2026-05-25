---
name: cloud-docs-upload
description: Convert and upload local EML, DOCX, PDF, Excel, CSV, and TSV files to Feishu/Lark cloud documents, Feishu Drive/Wiki, or WeCom/WeWork WeDrive. Use when the user asks to send, import, upload, convert, or sync files into Feishu docs/sheets/cloud documents, Feishu Drive/Wiki, or enterprise WeChat WeDrive, especially when preserving visual fidelity or using native document formats matters.
---

# Cloud Docs Upload

## Goal

Convert local files into the best cloud-docs destination format, validate the result, then upload/import through OpenAPI when the user provides a platform access token and destination token. Use the logged-in browser only when OpenAPI credentials are not available.

Default priority:

1. Use Feishu native documents when the source format maps cleanly: DOCX -> Feishu Doc, XLSX/CSV/TSV -> Feishu Sheet.
2. Use WeCom WeDrive as file storage by default; treat native editable WeCom micro-doc creation as a separate workflow unless explicitly requested.
3. Preserve original visual fidelity when the source is layout-heavy: EML/PDF -> PDF upload, plus fixed-layout DOCX only when the user needs a document-shaped artifact.
4. Ask only when the native-vs-fidelity tradeoff changes the result materially.

For detailed format routing, read `references/format-routing.md`. For reproducible setup commands, bundled scripts, and platform API upload/import methods, read `references/toolchain-and-upload.md`.

## Workflow

1. Locate the source file and treat its containing folder as the working project unless the user says otherwise.
2. Determine file type and target:
   - `.eml`: create a high-fidelity PDF from the rendered HTML email; optionally create a fixed-layout DOCX and an editable DOCX fallback.
   - `.docx`: upload/import as Feishu native Doc; export a PDF first only when the user prioritizes exact appearance.
   - `.pdf`: upload as PDF for fidelity; convert to DOCX/native Doc only when the user explicitly accepts possible OCR/layout loss.
   - `.xlsx`, `.xls`, `.csv`, `.tsv`: upload/import as Feishu Sheet; convert CSV/TSV to XLSX first when formatting, multiple sheets, formulas, or stable import behavior matter.
3. Create derived artifacts next to the source file using clear suffixes such as `_飞书高保真版.pdf`, `_飞书显示稿.docx`, `_飞书可编辑版.docx`, or `_飞书表格版.xlsx`.
4. Run an automatic review before upload:
   - PDF: use `pdfinfo` for pages/size, render with `pdftoppm`, and inspect representative pages visually.
   - DOCX: use the Documents skill render gate when LibreOffice is available; otherwise perform structural checks and disclose missing visual render QA.
   - Excel/CSV: use the Spreadsheets skill to inspect sheets, formulas, row/column counts, and obvious data loss.
   - EML: verify all `cid:` images are extracted and replaced; report missing remote or CID assets.
5. Upload/import to the requested platform:
   - Prefer `scripts/cloud_docs_upload.py` as the common Codex/ClaudeCode entrypoint.
   - For Feishu, use `scripts/feishu_openapi_import.py` when the user provides `FEISHU_ACCESS_TOKEN` and `folder_token`.
   - Treat `folder_token` as either a Drive folder token/URL or a Wiki node token/URL; let the script auto-detect the destination when possible.
   - For Drive folders: upload PDFs/files directly, and import DOCX/XLSX/CSV/TSV/Markdown as native Feishu Doc/Sheet when appropriate.
   - For Wiki nodes: upload PDFs/files to Drive first and move them under the Wiki node; import DOCX/XLSX/CSV/TSV/Markdown as native objects first, then move them under the Wiki node.
   - For WeCom, use `scripts/wework_wedrive_upload.py` when the user provides `WEWORK_ACCESS_TOKEN` and a WeDrive destination, either `spaceid/fatherid` or `selected_ticket`.
   - Treat WeCom DOCX/PDF/XLSX/CSV as files in WeDrive; do not promise native document conversion unless separately verified.
   - Use the Feishu web UI in the user's logged-in Chrome session only when OpenAPI is unavailable.
   - Use file chooser upload with absolute paths.
   - If a Feishu/Lark connector or official API integration is available and already configured, prefer native import endpoints over UI automation.
   - Do not read cookies, local storage, passwords, or session files.
   - If login, QR scan, CAPTCHA, SSO, or permission confirmation appears, stop and ask the user to complete it.
   - If browser or network policy blocks Feishu, do not work around it; deliver the local artifacts and explain that the user must upload manually or provide an approved connector.
6. Verify the upload:
   - Confirm the Feishu page shows the expected file/document name.
   - Capture or report the final Feishu URL when available.
   - If importing to a native Doc/Sheet, inspect the first screen and key sections/tables to catch obvious conversion loss.

## Bundled Scripts

Use the bundled scripts when possible so the workflow is reproducible after this skill is shared in GitHub:

- `scripts/eml_to_feishu_artifacts.py`: Parse `.eml`, extract CID images, render email HTML to high-fidelity PDF, and optionally build fixed-layout/editable DOCX artifacts.
- `scripts/pdf_render_qa.py`: Render any PDF to PNG pages with Poppler and report blank-page/content metrics.
- `scripts/csv_tsv_to_xlsx.py`: Convert CSV/TSV into a styled XLSX file for stable Feishu Sheet import.
- `scripts/cloud_docs_upload.py`: Unified dispatcher for Feishu and WeCom upload workflows.
- `scripts/feishu_openapi_import.py`: Upload a file to Feishu Drive, import DOCX/XLSX/CSV/TSV/Markdown into native Feishu Doc/Sheet, or place uploaded/imported objects under a Wiki node through official OpenAPI.
- `scripts/wework_wedrive_upload.py`: Upload a local file to WeCom/WeWork WeDrive with simple upload for files up to 10 MB and optional chunk upload when the official block-SHA tool is available.

Always keep user credentials outside the repository. Scripts accept access tokens from environment variables or runtime arguments; do not write tokens into files.

## Minimum OpenAPI Inputs

When the user wants Codex or ClaudeCode to complete the upload without browser interaction, collect only:

- Platform: `feishu` or `wework`.
- Source file path or generated artifact path.
- User-selected source format: `pdf`, `docx`, `excel`, `csv`, `tsv`, `markdown`, or `file`.
- Platform access token:
  - Feishu: `FEISHU_ACCESS_TOKEN`, preferably a short-lived `user_access_token`.
  - WeCom: `WEWORK_ACCESS_TOKEN` obtained from an app with WeDrive permission.
- Destination token:
  - Feishu `folder_token`: a Drive folder token/URL or a Wiki node token/URL.
  - WeCom `folder_token`: `spaceid:fatherid`, `spaceid=<spaceid>;fatherid=<fatherid>`, or `selected_ticket=<ticket>`.

Then run:

```powershell
# Feishu
$env:FEISHU_ACCESS_TOKEN = "<user_access_token>"
$env:FEISHU_FOLDER_TOKEN = "<drive_folder_or_wiki_node_token_or_url>"
python skills\cloud-docs-upload\scripts\cloud_docs_upload.py <file> --provider feishu --file-format <pdf|docx|excel|csv|tsv|markdown|file>

# WeCom / enterprise WeChat
$env:WEWORK_ACCESS_TOKEN = "<wework_access_token>"
$env:WEWORK_FOLDER_TOKEN = "spaceid=<spaceid>;fatherid=<fatherid>"
python skills\cloud-docs-upload\scripts\cloud_docs_upload.py <file> --provider wework --file-format <pdf|docx|excel|csv|tsv|markdown|file>
```

Required permissions depend on the route:

- Drive PDF/file upload: cloud drive file upload permission, commonly `drive:drive`.
- Native DOCX/Sheet import: import material upload and import task permissions, including `docs:document.media:upload` and document/sheet import scopes.
- Wiki destination: Wiki node read/manage permissions, including `wiki:node:read` and `wiki:wiki`.
- WeCom WeDrive upload: app token with WeDrive permission and access to the target `spaceid/fatherid` or `selected_ticket`.

If a Wiki URL is provided and the script cannot read it, stop and ask the user to refresh the token after adding Wiki permissions. Do not ask for account passwords, app secrets, cookies, or browser session files.
If WeCom upload is larger than 10 MB, use chunk upload and require `WEWORK_BLOCK_SHA_TOOL` pointing to the official `file_block_digest` binary; do not invent block-SHA values.

## EML Conversion Standard

For `.eml` files, preserve the email-client display first:

1. Parse MIME with Python `email.policy.default`.
2. Prefer the `text/html` body over `text/plain`.
3. Extract all inline images and attachments with `Content-ID`; replace `cid:` references with local asset paths.
4. Remove or ignore remote decorative mail-client icons if they fail to load; do not silently drop inline CID images.
5. Render the prepared HTML with Edge/Chrome/Playwright to PDF with `displayHeaderFooter=False` and print backgrounds enabled.
6. Render the PDF pages to PNG for QA.
7. If a DOCX is needed for Feishu import, create a fixed-layout DOCX by embedding the reviewed page images, and label it as a display copy.
8. Generate an editable DOCX only as a secondary artifact because complex email tables and styles may shift.

## Native Preference

Use native Feishu import only when it is likely to improve the user outcome:

- DOCX -> native Feishu Doc is usually preferred for editing and collaboration.
- XLSX/CSV/TSV -> native Feishu Sheet is usually preferred.
- PDF -> keep as PDF unless the user explicitly wants conversion.
- EML -> do not treat editable DOCX as authoritative when the user's goal is visual consistency; upload PDF or fixed-layout DOCX first.
- WeCom -> upload source artifacts as WeDrive files by default. Native micro-doc creation is not equivalent to importing the original local DOCX/XLSX layout and should be treated as a separate explicit workflow.

When native import and fidelity conflict, state the tradeoff in one sentence and choose the option that matches the user's stated goal.

## Dependencies

Use existing project and bundled runtimes first. If a dependency is missing and needed, ask or use the user's standing permission before installing temporary tools under `C:\tmp`; do not add project dependencies unless requested. If this skill is being prepared for GitHub reuse, document the exact install commands used in the final response.

Useful tools:

- Documents skill for DOCX creation/render QA.
- Spreadsheets skill for Excel/CSV inspection and XLSX generation.
- PDF skill for PDF render QA.
- Chrome skill for authenticated Feishu uploads.
- WeCom OpenAPI method: upload to WeDrive with `file_upload`; for files larger than 10 MB use `file_upload_init`, `file_upload_part`, and `file_upload_finish` with official block-SHA values.
- Python packages: `lxml`, `playwright`, `python-docx`, `pillow`, `pypandoc_binary`, `openpyxl`.
- System tools: Edge or Chrome, `pdfinfo`, `pdftoppm`; Poppler or TeX Live may provide the PDF tools.
- Feishu OpenAPI method: upload file/material to obtain `file_token`, create import task, poll import result.

## Final Response

Report:

- The local artifact paths created.
- Which one was uploaded/imported to Feishu or WeCom and why.
- The returned Feishu URL/Wiki URL or WeCom `fileid`/file info when available.
- Any conversion limitations, especially native import layout loss or skipped visual QA.

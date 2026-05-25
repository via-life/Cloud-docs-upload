# Cloud Docs Upload Skill

`cloud-docs-upload` is a Codex/ClaudeCode skill for converting local files when needed and uploading them to supported cloud document platforms through official OpenAPI flows.

Current platform support is intentionally limited to:

- Feishu/Lark
- WeCom/enterprise WeChat

Other platforms such as DingTalk, Google Drive, SharePoint, Notion, or Dropbox are not supported yet.

## What It Does

This skill gives Codex or ClaudeCode a repeatable way to handle the common workflow:

1. Accept a local source file.
2. Choose the intended file format, such as PDF, DOCX, Excel, CSV, TSV, Markdown, or a generic file.
3. Convert or validate the file when needed.
4. Upload the final artifact to Feishu or WeCom using an access token and destination token.
5. Return the created cloud document URL, Wiki URL, file token, or file ID when the platform provides one.

## Supported Routes

| Platform | Destination | PDF / generic file | DOCX / Markdown | Excel / CSV / TSV |
|---|---|---|---|---|
| Feishu/Lark | Drive folder | Upload as Drive file | Import as native Feishu Doc | Import as native Feishu Sheet |
| Feishu/Lark | Wiki node | Upload to Drive, then move under Wiki as a file node | Import as native Doc, then move under Wiki | Import as native Sheet, then move under Wiki |
| WeCom/enterprise WeChat | WeDrive folder | Upload as WeDrive file | Upload as WeDrive file | Upload as WeDrive file |

Feishu supports native Doc/Sheet import. WeCom support currently focuses on WeDrive file upload; it does not claim native online document conversion parity with Feishu.

## Repository Layout

```text
.
├── SKILL.md
├── README.md
├── agents/
│   └── openai.yaml
├── references/
│   ├── format-routing.md
│   └── toolchain-and-upload.md
└── scripts/
    ├── cloud_docs_upload.py
    ├── feishu_openapi_import.py
    ├── wework_wedrive_upload.py
    ├── eml_to_feishu_artifacts.py
    ├── pdf_render_qa.py
    └── csv_tsv_to_xlsx.py
```

## Common Entry Point

Use `scripts/cloud_docs_upload.py` for both supported platforms.

```powershell
python scripts\cloud_docs_upload.py ".\report.pdf" --provider feishu --file-format pdf
python scripts\cloud_docs_upload.py ".\report.pdf" --provider wework --file-format pdf
```

`--file-format` accepts:

- `auto`
- `pdf`
- `docx`
- `excel`
- `csv`
- `tsv`
- `markdown`
- `file`

## Feishu / Lark Usage

Set a short-lived Feishu user access token and a destination token:

```powershell
$env:FEISHU_ACCESS_TOKEN = "<feishu_user_access_token>"
$env:FEISHU_FOLDER_TOKEN = "<drive_folder_or_wiki_node_token_or_url>"
python scripts\cloud_docs_upload.py ".\report.pdf" --provider feishu --file-format pdf
```

`FEISHU_FOLDER_TOKEN` can be:

- a Drive folder token
- a Drive folder URL, such as `https://example.feishu.cn/drive/folder/<token>`
- a Wiki node token
- a Wiki node URL, such as `https://example.feishu.cn/wiki/<token>`

Examples:

```powershell
# Upload a PDF directly. If the target is Wiki, the PDF is moved under the Wiki node.
python scripts\cloud_docs_upload.py ".\report.pdf" --provider feishu --file-format pdf

# Import DOCX as a native Feishu Doc.
python scripts\cloud_docs_upload.py ".\report.docx" --provider feishu --file-format docx

# Import workbook-like files as native Feishu Sheets.
python scripts\cloud_docs_upload.py ".\table.xlsx" --provider feishu --file-format excel
python scripts\cloud_docs_upload.py ".\data.csv" --provider feishu --file-format csv
```

Typical Feishu permissions needed:

- Drive file upload permission, commonly `drive:drive`.
- Native document import permissions, including `docs:document.media:upload` and the relevant document or sheet import scopes.
- Wiki target permissions, including `wiki:node:read` and `wiki:wiki`, when placing files under a Wiki node.

## WeCom / Enterprise WeChat Usage

Set a WeCom access token and a WeDrive destination:

```powershell
$env:WEWORK_ACCESS_TOKEN = "<access_token>"
$env:WEWORK_FOLDER_TOKEN = "spaceid=<spaceid>;fatherid=<fatherid>"
python scripts\cloud_docs_upload.py ".\report.pdf" --provider wework --file-format pdf
```

`WEWORK_FOLDER_TOKEN` can be:

```powershell
$env:WEWORK_FOLDER_TOKEN = "spaceid=<spaceid>;fatherid=<fatherid>"
$env:WEWORK_FOLDER_TOKEN = "<spaceid>:<fatherid>"
$env:WEWORK_FOLDER_TOKEN = "selected_ticket=<selected_ticket>"
```

Examples:

```powershell
python scripts\cloud_docs_upload.py ".\report.pdf" --provider wework --file-format pdf
python scripts\cloud_docs_upload.py ".\report.docx" --provider wework --file-format docx
python scripts\cloud_docs_upload.py ".\table.xlsx" --provider wework --file-format excel
```

WeCom files up to 10 MB use simple upload. Files larger than 10 MB require chunk upload and the official block SHA helper:

```powershell
$env:WEWORK_BLOCK_SHA_TOOL = "C:\path\to\file_block_digest.exe"
python scripts\cloud_docs_upload.py ".\large.pdf" --provider wework --file-format pdf
```

Typical WeCom permissions needed:

- App access token with WeDrive permission.
- Permission to access the target `spaceid/fatherid`, or a valid `selected_ticket`.

## EML Conversion

For `.eml` files, use the bundled conversion script first:

```powershell
python scripts\eml_to_feishu_artifacts.py ".\mail.eml" --display-docx
```

This creates a rendered HTML file, a high-fidelity PDF, and optionally a display DOCX. Upload the PDF when visual fidelity matters most.

## Validation Helpers

Render and inspect PDF pages:

```powershell
python scripts\pdf_render_qa.py ".\report.pdf" --out-dir ".\report_pages" --json
```

Convert CSV/TSV to a stable XLSX wrapper:

```powershell
python scripts\csv_tsv_to_xlsx.py ".\data.csv" --output ".\data_导入版.xlsx"
```

## Security Notes

- Do not commit access tokens, app secrets, cookies, browser profiles, or local session files.
- Prefer short-lived user tokens.
- Pass tokens through environment variables or runtime arguments only.
- Revoke or rotate tokens after ad hoc upload work.

## Current Limitations

- Only Feishu/Lark and WeCom/enterprise WeChat are supported.
- The Feishu simple upload script is limited to files up to 20 MB.
- WeCom simple upload is limited to 10 MB; larger files require the official block SHA helper.
- WeCom support uploads files to WeDrive and does not import DOCX/XLSX into a native editable online document.

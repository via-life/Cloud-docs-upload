# Toolchain and Upload Methods

This reference makes the workflow reproducible when the skill is committed to GitHub.

## Required Local Tools

Use Python 3.10+.

Install Python packages:

```powershell
python -m pip install lxml playwright python-docx pillow pypandoc_binary openpyxl
```

Use an installed browser for HTML-to-PDF rendering:

- Windows Edge: `C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe`
- Windows Edge alternate: `C:\Program Files\Microsoft\Edge\Application\msedge.exe`
- Chrome paths are also supported by `scripts/eml_to_feishu_artifacts.py`.

Install or expose PDF tools:

- Required commands for PDF QA: `pdfinfo`, `pdftoppm`
- Sources: Poppler, TeX Live, or another package that provides these executables.

Optional visual QA tools:

- Codex Documents skill for DOCX render QA.
- Codex PDF skill for PDF render QA.
- Codex Spreadsheets skill for workbook inspection.
- Codex Chrome skill for logged-in Feishu Web UI uploads.

## Bundled Scripts

Run scripts from the project root that contains `skills/cloud-docs-upload`.

### EML to Feishu artifacts

```powershell
python skills\cloud-docs-upload\scripts\eml_to_feishu_artifacts.py .\mail.eml --display-docx --editable-docx
```

Outputs are written under `mail_feishu_artifacts\`:

- `*_feishu_render.html`
- `*_feishu_fidelity.pdf`
- `*_feishu_display.docx` when `--display-docx` is used
- `*_feishu_editable.docx` when `--editable-docx` is used

Dependencies: `lxml`, `playwright`, Edge/Chrome, `pdftoppm`; optional `python-docx`, `pypandoc_binary`.

### PDF render QA

```powershell
python skills\cloud-docs-upload\scripts\pdf_render_qa.py .\report.pdf --out-dir .\report_pages --json
```

Dependencies: `pdfinfo`, `pdftoppm`, `pillow`.

### CSV/TSV to XLSX

```powershell
python skills\cloud-docs-upload\scripts\csv_tsv_to_xlsx.py .\data.tsv --delimiter "`t" --output .\data_飞书导入版.xlsx
```

Dependencies: `openpyxl`.

### Feishu OpenAPI upload/import

Never commit tokens. Provide the access token at runtime:

```powershell
$env:FEISHU_ACCESS_TOKEN = "<feishu_user_access_token>"
$env:FEISHU_FOLDER_TOKEN = "<drive_folder_or_wiki_node_token_or_url>"
```

One-command route for Codex and ClaudeCode:

```powershell
python skills\cloud-docs-upload\scripts\feishu_openapi_import.py .\report.pdf --file-format pdf
python skills\cloud-docs-upload\scripts\feishu_openapi_import.py .\report.docx --file-format docx
python skills\cloud-docs-upload\scripts\feishu_openapi_import.py .\table.xlsx --file-format excel
```

`FEISHU_FOLDER_TOKEN` may be either:

- a Drive folder token or URL, such as `https://xxx.feishu.cn/drive/folder/<token>`
- a Wiki node token or URL, such as `https://xxx.feishu.cn/wiki/<token>`

The script auto-detects the destination:

- PDF and other fidelity files are uploaded as Feishu Drive files. For Wiki destinations, they are uploaded to Drive first and then moved under the Wiki node as file nodes.
- DOCX/Markdown are uploaded as import materials, imported as native Feishu Docs, and optionally moved under a Wiki node.
- XLSX/XLS/CSV/TSV are uploaded as import materials, imported as native Feishu Sheets, and optionally moved under a Wiki node.

Backward-compatible explicit commands still work. Upload a fidelity file as a normal Feishu Drive file:

```powershell
python skills\cloud-docs-upload\scripts\feishu_openapi_import.py .\report.pdf --mode upload-file --folder-token <folder_token>
```

Import DOCX/XLSX/CSV/TSV as native Feishu Doc/Sheet:

```powershell
python skills\cloud-docs-upload\scripts\feishu_openapi_import.py .\report.docx --mode import-native --target-type docx --folder-token <folder_token>
python skills\cloud-docs-upload\scripts\feishu_openapi_import.py .\table.xlsx --mode import-native --target-type sheet --mount-key <folder_token>
```

Limit: the bundled OpenAPI script supports files up to 20 MB, matching the simple upload endpoints. Use Feishu multipart upload APIs for larger files.

### Unified Feishu / WeCom uploader

Use this entrypoint when the user wants the same Codex/ClaudeCode workflow across platforms:

```powershell
# Feishu Drive or Wiki
$env:FEISHU_ACCESS_TOKEN = "<feishu_user_access_token>"
$env:FEISHU_FOLDER_TOKEN = "https://xxx.feishu.cn/wiki/<token>"
python skills\cloud-docs-upload\scripts\cloud_docs_upload.py .\report.pdf --provider feishu --file-format pdf

# WeCom / enterprise WeChat WeDrive
$env:WEWORK_ACCESS_TOKEN = "<access_token>"
$env:WEWORK_FOLDER_TOKEN = "spaceid=<spaceid>;fatherid=<fatherid>"
python skills\cloud-docs-upload\scripts\cloud_docs_upload.py .\report.pdf --provider wework --file-format pdf
```

The unified script keeps credentials in environment variables, dispatches to the platform-specific script, and preserves the same `--file-format` vocabulary for both platforms.

### WeCom / enterprise WeChat WeDrive upload

Never commit tokens. Provide the access token and destination at runtime:

```powershell
$env:WEWORK_ACCESS_TOKEN = "<wework_access_token>"
$env:WEWORK_FOLDER_TOKEN = "spaceid=<spaceid>;fatherid=<fatherid>"
python skills\cloud-docs-upload\scripts\wework_wedrive_upload.py .\report.pdf --file-format pdf
```

Alternative WeDrive destination forms:

```powershell
$env:WEWORK_FOLDER_TOKEN = "<spaceid>:<fatherid>"
$env:WEWORK_FOLDER_TOKEN = "selected_ticket=<selected_ticket>"
python skills\cloud-docs-upload\scripts\wework_wedrive_upload.py .\report.docx --file-format docx
```

WeCom behavior:

- PDF/DOCX/XLSX/CSV/TSV are uploaded as WeDrive files.
- The simple upload endpoint accepts files up to 10 MB and sends `file_base64_content`.
- Files larger than 10 MB require chunk upload. Provide the official block-SHA binary:

```powershell
$env:WEWORK_BLOCK_SHA_TOOL = "C:\path\to\file_block_digest.exe"
python skills\cloud-docs-upload\scripts\wework_wedrive_upload.py .\large.pdf --file-format pdf
```

Do not hand-roll block-SHA values. The script parses `cumulate_sha1:` lines from the official tool and then calls init, part, and finish endpoints.

## Feishu Official API Flow

Use official docs as the source of truth for parameters and permissions:

- Upload file to Drive: `POST /open-apis/drive/v1/files/upload_all`
- Get root Drive folder: `GET /open-apis/drive/explorer/v2/root_folder/meta`
- Upload material for import: `POST /open-apis/drive/v1/medias/upload_all` with `parent_type=ccm_import_open` and `extra={"obj_type": "...", "file_extension": "..."}`
- Create import task: `POST /open-apis/drive/v1/import_tasks`
- Query import task result: `GET /open-apis/drive/v1/import_tasks/:ticket`
- Read Wiki node: `GET /open-apis/wiki/v2/spaces/get_node?token=<wiki_node_token>`
- Move Drive/Doc object to Wiki: `POST /open-apis/wiki/v2/spaces/:space_id/nodes/move_docs_to_wiki`
- Query Wiki move task: `GET /open-apis/wiki/v2/tasks/:task_id?task_type=move`
- Move Wiki node under a parent: `POST /open-apis/wiki/v2/spaces/:space_id/nodes/:node_token/move`

Native import sequence:

1. Upload source file/material and capture `file_token`.
2. Create import task with:
   - `file_extension`: exact source extension such as `docx`, `xlsx`, `csv`, `md`.
   - `file_token`: token from upload.
   - `type`: `docx`, `sheet`, or `bitable`.
   - `point`: mount destination, usually `{ "mount_type": 1, "mount_key": "<folder_token>" }`.
3. Poll the import task until success or failure.
4. Report ticket, final status, and returned document URL/token when available.

Wiki destination sequence:

1. Read the target Wiki node with `spaces/get_node` and capture `space_id` plus `node_token`.
2. For PDF/file fidelity upload:
   - Get root Drive folder token.
   - Upload the file to Drive with `drive/v1/files/upload_all`.
   - Move the resulting `file_token` into Wiki with `obj_type=file`.
3. For native DOCX/Sheet import:
   - Upload import material with `drive/v1/medias/upload_all`.
   - Include `extra` with `obj_type` and `file_extension`; omitting this can return `403 forbidden`.
   - Create and poll the import task, then move the returned object token into Wiki.
4. Query the Wiki move task with `task_type=move`.
5. If the returned node is created at the Wiki root, call the Wiki node move endpoint to place it under the requested parent node.

Minimal permissions observed in practice:

- Drive upload: `drive:drive` or equivalent cloud drive upload permission.
- Native import material upload: `docs:document.media:upload` plus the relevant document/sheet import scopes.
- Wiki target: `wiki:node:read` and `wiki:wiki`.

If Feishu returns `99991672`, the token is missing one or more scopes. If it returns `1061004 forbidden` during `medias/upload_all`, verify that `extra` is present and that the user token has import material upload permission.

## WeCom Official API Flow

Use official docs as the source of truth for parameters and permissions:

- Simple WeDrive upload: `POST /cgi-bin/wedrive/file_upload`
- Chunk upload init: `POST /cgi-bin/wedrive/file_upload_init`
- Chunk upload part: `POST /cgi-bin/wedrive/file_upload_part`
- Chunk upload finish: `POST /cgi-bin/wedrive/file_upload_finish`
- File info verification: `POST /cgi-bin/wedrive/file_info`

Simple upload sequence:

1. Parse destination as either `spaceid/fatherid` or `selected_ticket`.
2. Base64 encode the file content.
3. Call `wedrive/file_upload` with `file_name` and `file_base64_content`.
4. Report returned `fileid`; query `file_info` when possible.

Chunk upload sequence:

1. Split the file into 2 MB blocks.
2. Generate official cumulative block SHA values with the `file_block_digest` binary.
3. Call `wedrive/file_upload_init` with `block_sha`.
4. If `hit_exist` is true, report the returned `fileid`.
5. Otherwise upload each block with `wedrive/file_upload_part`, then call `wedrive/file_upload_finish`.

WeCom permissions and inputs:

- The app access token must have WeDrive permission and access to the target space.
- `spaceid/fatherid` and `selected_ticket` are mutually exclusive; provide exactly one destination form.
- Simple upload is limited to 10 MB. Larger uploads require the official block-SHA tool.

## Feishu Web UI Method

Use this when no API token is available and the user has a logged-in browser session:

1. Open Feishu Drive in Chrome through the Chrome skill.
2. Use the visible upload/import button.
3. Attach the local file through a file chooser with an absolute path.
4. Wait for upload/import completion.
5. Open the imported native Doc/Sheet or uploaded file and inspect key pages/sections.
6. Stop and ask the user to handle QR login, SSO, CAPTCHA, or permission prompts.

If browser policy blocks `feishu.cn` or `larksuite.com`, do not bypass it. Return the local artifacts and tell the user exactly which file to upload manually.

## Official References

- Feishu upload file: https://open.feishu.cn/document/server-docs/docs/drive-v1/upload/upload_all
- Feishu upload material: https://open.feishu.cn/document/uAjLw4CM/ukTMukTMukTM/reference/drive-v1/media/upload_all
- Feishu import overview: https://open.feishu.cn/document/server-docs/docs/drive-v1/import_task/import-user-guide
- Feishu create import task: https://open.feishu.cn/document/server-docs/docs/drive-v1/import_task/create
- Feishu query import task: https://open.feishu.cn/document/server-docs/docs/drive-v1/import_task/get
- WeCom upload file: https://developer.work.weixin.qq.com/document/path/97880
- WeCom chunk upload: https://developer.work.weixin.qq.com/document/path/98004
- WeCom create file/micro-doc: https://developer.work.weixin.qq.com/document/path/97882

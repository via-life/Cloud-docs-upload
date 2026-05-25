#!/usr/bin/env python3
"""Upload files to Feishu Drive, import native cloud docs, or place them under Wiki.

Requires a valid access token. Do not store tokens in the repository.
Set FEISHU_ACCESS_TOKEN or pass --access-token at runtime.
Set FEISHU_FOLDER_TOKEN or pass --folder-token at runtime.
"""

from __future__ import annotations

import argparse
import json
import mimetypes
import os
import re
import time
import uuid
from pathlib import Path
from urllib import error, parse, request


IMPORT_EXTENSIONS = {
    ".docx": "docx",
    ".md": "docx",
    ".markdown": "docx",
    ".xlsx": "sheet",
    ".xls": "sheet",
    ".csv": "sheet",
    ".tsv": "sheet",
}


def multipart(fields: dict[str, str], file_field: str, file_path: Path) -> tuple[bytes, str]:
    boundary = "----feishu-skill-" + uuid.uuid4().hex
    chunks: list[bytes] = []
    for name, value in fields.items():
        chunks.append(f"--{boundary}\r\n".encode())
        chunks.append(f'Content-Disposition: form-data; name="{name}"\r\n\r\n'.encode())
        chunks.append(str(value).encode())
        chunks.append(b"\r\n")
    mime = mimetypes.guess_type(file_path.name)[0] or "application/octet-stream"
    chunks.append(f"--{boundary}\r\n".encode())
    chunks.append(
        (
            f'Content-Disposition: form-data; name="{file_field}"; filename="{file_path.name}"\r\n'
            f"Content-Type: {mime}\r\n\r\n"
        ).encode()
    )
    chunks.append(file_path.read_bytes())
    chunks.append(b"\r\n")
    chunks.append(f"--{boundary}--\r\n".encode())
    return b"".join(chunks), f"multipart/form-data; boundary={boundary}"


def call_json(method: str, url: str, token: str, body: bytes | None, content_type: str | None) -> dict:
    headers = {"Authorization": f"Bearer {token}"}
    if content_type:
        headers["Content-Type"] = content_type
    req = request.Request(url, data=body, headers=headers, method=method)
    try:
        with request.urlopen(req, timeout=60) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")
        raise SystemExit(f"HTTP {exc.code} {method} {url}: {detail}") from exc


def try_call_json(method: str, url: str, token: str, body: bytes | None, content_type: str | None) -> dict | None:
    headers = {"Authorization": f"Bearer {token}"}
    if content_type:
        headers["Content-Type"] = content_type
    req = request.Request(url, data=body, headers=headers, method=method)
    try:
        with request.urlopen(req, timeout=60) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except error.HTTPError:
        return None


def require_ok(payload: dict, action: str) -> dict:
    if payload.get("code") != 0:
        raise SystemExit(f"{action} failed: {json.dumps(payload, ensure_ascii=False)}")
    return payload.get("data") or {}


def parse_target_token(raw: str | None) -> tuple[str | None, str | None, str | None]:
    """Return token, site domain, and URL hint kind: wiki, drive, or None."""
    if not raw:
        return None, None, None
    value = raw.strip()
    if not re.match(r"^https?://", value, re.I):
        return value, None, None

    parsed = parse.urlparse(value)
    site_domain = f"{parsed.scheme}://{parsed.netloc}" if parsed.netloc else None
    parts = [p for p in parsed.path.split("/") if p]
    for index, part in enumerate(parts):
        if part == "wiki" and index + 1 < len(parts):
            return parts[index + 1], site_domain, "wiki"
        if part == "folder" and index > 0 and parts[index - 1] == "drive" and index + 1 < len(parts):
            return parts[index + 1], site_domain, "drive"
    return parts[-1] if parts else value, site_domain, None


def infer_target_type(file_path: Path, file_format: str, target_type: str | None) -> tuple[str, str]:
    if target_type:
        return "import-native", target_type
    ext = file_path.suffix.lower()
    if file_format == "pdf":
        return "upload-file", "file"
    if file_format == "docx":
        return "import-native", "docx"
    if file_format in {"excel", "csv", "tsv"}:
        return "import-native", "sheet"
    if file_format == "markdown":
        return "import-native", "docx"
    if file_format == "file":
        return "upload-file", "file"
    if ext == ".pdf":
        return "upload-file", "file"
    if ext in IMPORT_EXTENSIONS:
        return "import-native", IMPORT_EXTENSIONS[ext]
    return "upload-file", "file"


def get_wiki_node(domain: str, token: str, node_token: str) -> dict | None:
    query = parse.urlencode({"token": node_token})
    payload = try_call_json("GET", f"{domain}/open-apis/wiki/v2/spaces/get_node?{query}", token, None, None)
    if not payload or payload.get("code") != 0:
        return None
    data = payload.get("data") or {}
    return data.get("node")


def get_root_folder_token(domain: str, token: str) -> str:
    data = require_ok(
        call_json("GET", f"{domain}/open-apis/drive/explorer/v2/root_folder/meta", token, None, None),
        "get root folder",
    )
    return data["token"]


def upload_drive_file(domain: str, token: str, file_path: Path, folder_token: str) -> str:
    body, ctype = multipart(
        {
            "file_name": file_path.name,
            "parent_type": "explorer",
            "parent_node": folder_token,
            "size": str(file_path.stat().st_size),
        },
        "file",
        file_path,
    )
    data = require_ok(
        call_json("POST", f"{domain}/open-apis/drive/v1/files/upload_all", token, body, ctype),
        "drive upload",
    )
    return data["file_token"]


def upload_import_media(domain: str, token: str, file_path: Path, target_type: str) -> str:
    ext = file_path.suffix.lower().lstrip(".")
    body, ctype = multipart(
        {
            "file_name": file_path.name,
            "parent_type": "ccm_import_open",
            "size": str(file_path.stat().st_size),
            "extra": json.dumps({"obj_type": target_type, "file_extension": ext}, ensure_ascii=False),
        },
        "file",
        file_path,
    )
    data = require_ok(
        call_json("POST", f"{domain}/open-apis/drive/v1/medias/upload_all", token, body, ctype),
        "import media upload",
    )
    return data["file_token"]


def create_import_task(
    domain: str,
    token: str,
    file_path: Path,
    file_token: str,
    target_type: str,
    mount_key: str,
    mount_type: int,
    file_name: str | None,
) -> str:
    payload = {
        "file_extension": file_path.suffix.lower().lstrip("."),
        "file_token": file_token,
        "type": target_type,
        "point": {"mount_type": mount_type, "mount_key": mount_key},
    }
    if file_name:
        payload["file_name"] = file_name
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    data = require_ok(
        call_json(
            "POST",
            f"{domain}/open-apis/drive/v1/import_tasks",
            token,
            body,
            "application/json; charset=utf-8",
        ),
        "create import task",
    )
    return data["ticket"]


def poll_import_task(domain: str, token: str, ticket: str, attempts: int, delay: float) -> dict:
    last = {}
    for _ in range(attempts):
        payload = call_json("GET", f"{domain}/open-apis/drive/v1/import_tasks/{ticket}", token, None, None)
        data = require_ok(payload, "query import task")
        result = data.get("result") or data
        last = result
        status = result.get("job_status")
        print(json.dumps({"ticket": ticket, "job_status": status, "result": result}, ensure_ascii=False))
        if status in (0, 2, "0", "2", "success", "failed"):
            return result
        time.sleep(delay)
    return last


def move_obj_to_wiki(
    domain: str,
    token: str,
    space_id: str,
    parent_wiki_token: str,
    obj_token: str,
    obj_type: str,
    attempts: int,
    delay: float,
) -> dict:
    payload = {
        "obj_token": obj_token,
        "obj_type": obj_type,
        "parent_wiki_token": parent_wiki_token,
        "apply": True,
    }
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    data = require_ok(
        call_json(
            "POST",
            f"{domain}/open-apis/wiki/v2/spaces/{space_id}/nodes/move_docs_to_wiki",
            token,
            body,
            "application/json; charset=utf-8",
        ),
        "move docs to wiki",
    )
    task = poll_wiki_move_task(domain, token, data["task_id"], attempts, delay)
    node = task.get("node") or {}
    if node and node.get("parent_node_token") != parent_wiki_token:
        node = move_wiki_node(domain, token, space_id, node["node_token"], parent_wiki_token)
    return {"task_id": data["task_id"], "node": node, "raw_result": task}


def poll_wiki_move_task(domain: str, token: str, task_id: str, attempts: int, delay: float) -> dict:
    query = parse.urlencode({"task_type": "move"})
    last = {}
    for _ in range(attempts):
        payload = call_json("GET", f"{domain}/open-apis/wiki/v2/tasks/{task_id}?{query}", token, None, None)
        data = require_ok(payload, "query wiki move task")
        results = ((data.get("task") or {}).get("move_result") or [])
        if results:
            last = results[0]
            status = last.get("status")
            print(json.dumps({"task_id": task_id, "status": status, "result": last}, ensure_ascii=False))
            if status in (0, -1, "0", "-1"):
                return last
        time.sleep(delay)
    return last


def move_wiki_node(domain: str, token: str, space_id: str, node_token: str, parent_token: str) -> dict:
    payload = {"target_parent_token": parent_token, "target_space_id": space_id}
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    data = require_ok(
        call_json(
            "POST",
            f"{domain}/open-apis/wiki/v2/spaces/{space_id}/nodes/{node_token}/move",
            token,
            body,
            "application/json; charset=utf-8",
        ),
        "move wiki node",
    )
    return data["node"]


def wiki_url(site_domain: str | None, node_token: str | None) -> str | None:
    if not site_domain or not node_token:
        return None
    return f"{site_domain.rstrip('/')}/wiki/{node_token}"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("file", type=Path)
    parser.add_argument("--access-token", default=os.environ.get("FEISHU_ACCESS_TOKEN"))
    parser.add_argument("--folder-token", default=os.environ.get("FEISHU_FOLDER_TOKEN"))
    parser.add_argument("--domain", default="https://open.feishu.cn")
    parser.add_argument("--site-domain", default=None, help="Tenant domain used to print Wiki URLs, e.g. https://xxx.feishu.cn.")
    parser.add_argument("--mode", choices=["auto", "upload-file", "import-native"], default="auto")
    parser.add_argument(
        "--file-format",
        choices=["auto", "pdf", "docx", "excel", "csv", "tsv", "markdown", "file"],
        default="auto",
        help="User-selected source format. auto uses the file extension.",
    )
    parser.add_argument("--destination-type", choices=["auto", "drive", "wiki"], default="auto")
    parser.add_argument("--mount-key", help="Backward-compatible import destination mount key/folder token.")
    parser.add_argument("--mount-type", type=int, default=1)
    parser.add_argument("--target-type", choices=["docx", "sheet", "bitable"], default=None)
    parser.add_argument("--file-name", default=None)
    parser.add_argument("--poll-attempts", type=int, default=40)
    parser.add_argument("--poll-delay", type=float, default=3.0)
    args = parser.parse_args()

    if not args.access_token:
        raise SystemExit("Set FEISHU_ACCESS_TOKEN or pass --access-token.")
    path = args.file.resolve()
    if not path.exists():
        raise SystemExit(f"File not found: {path}")
    if path.stat().st_size > 20 * 1024 * 1024:
        raise SystemExit("This script handles <=20 MB files. Use Feishu multipart upload APIs for larger files.")

    raw_target = args.folder_token or args.mount_key
    target_token, parsed_site_domain, url_hint = parse_target_token(raw_target)
    site_domain = args.site_domain or parsed_site_domain
    if not target_token:
        raise SystemExit("Set FEISHU_FOLDER_TOKEN or pass --folder-token.")

    action, inferred_type = infer_target_type(path, args.file_format, args.target_type)
    if args.mode != "auto":
        action = args.mode

    wiki_node = None
    destination_type = args.destination_type
    if destination_type == "auto":
        wiki_node = get_wiki_node(args.domain, args.access_token, target_token)
        if wiki_node:
            destination_type = "wiki"
        elif url_hint == "wiki":
            raise SystemExit("Target looks like a Wiki URL, but the token cannot read it. Check wiki:node:read permission.")
        else:
            destination_type = "drive"
    elif destination_type == "wiki":
        wiki_node = get_wiki_node(args.domain, args.access_token, target_token)
        if not wiki_node:
            raise SystemExit("Cannot read target Wiki node. Check token, target token, and wiki:node:read permission.")

    output: dict[str, object] = {
        "file": str(path),
        "destination_type": destination_type,
        "action": action,
        "target_type": inferred_type,
    }

    if action == "upload-file":
        upload_folder = target_token
        if destination_type == "wiki":
            upload_folder = get_root_folder_token(args.domain, args.access_token)
        file_token = upload_drive_file(args.domain, args.access_token, path, upload_folder)
        output["file_token"] = file_token
        if destination_type == "wiki":
            assert wiki_node is not None
            moved = move_obj_to_wiki(
                args.domain,
                args.access_token,
                wiki_node["space_id"],
                wiki_node["node_token"],
                file_token,
                "file",
                args.poll_attempts,
                args.poll_delay,
            )
            node = moved.get("node") or {}
            output["wiki"] = moved
            output["wiki_url"] = wiki_url(site_domain, node.get("node_token"))
        print(json.dumps(output, ensure_ascii=False))
        return 0

    import_mount = target_token if destination_type == "drive" else ""
    source_token = upload_import_media(args.domain, args.access_token, path, inferred_type)
    ticket = create_import_task(
        args.domain,
        args.access_token,
        path,
        source_token,
        inferred_type,
        import_mount,
        args.mount_type,
        args.file_name or path.stem,
    )
    result = poll_import_task(args.domain, args.access_token, ticket, args.poll_attempts, args.poll_delay)
    output.update({"source_file_token": source_token, "ticket": ticket, "result": result})

    if destination_type == "wiki":
        assert wiki_node is not None
        obj_token = result.get("token")
        obj_type = result.get("type") or inferred_type
        if not obj_token:
            raise SystemExit(f"Import task did not return an object token: {json.dumps(result, ensure_ascii=False)}")
        moved = move_obj_to_wiki(
            args.domain,
            args.access_token,
            wiki_node["space_id"],
            wiki_node["node_token"],
            obj_token,
            obj_type,
            args.poll_attempts,
            args.poll_delay,
        )
        node = moved.get("node") or {}
        output["wiki"] = moved
        output["wiki_url"] = wiki_url(site_domain, node.get("node_token"))

    print(json.dumps(output, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

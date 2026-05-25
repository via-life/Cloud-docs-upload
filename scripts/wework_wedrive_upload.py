#!/usr/bin/env python3
"""Upload local files to WeCom/WeWork WeDrive.

Requires a valid WeCom access token. Do not store tokens in the repository.
Set WEWORK_ACCESS_TOKEN or pass --access-token at runtime.
Set WEWORK_FOLDER_TOKEN as one of:
- spaceid:fatherid
- spaceid=<spaceid>;fatherid=<fatherid>
- selected_ticket=<selected_ticket>
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import subprocess
import time
from pathlib import Path
from urllib import error, parse, request


SIMPLE_UPLOAD_LIMIT = 10 * 1024 * 1024
BLOCK_SIZE = 2 * 1024 * 1024


def call_json(method: str, url: str, token: str, payload: dict) -> dict:
    query = parse.urlencode({"access_token": token})
    separator = "&" if "?" in url else "?"
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = request.Request(
        f"{url}{separator}{query}",
        data=body,
        headers={"Content-Type": "application/json; charset=utf-8"},
        method=method,
    )
    try:
        with request.urlopen(req, timeout=60) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")
        raise SystemExit(f"HTTP {exc.code} {method} {url}: {detail}") from exc


def require_ok(payload: dict, action: str) -> dict:
    if payload.get("errcode") != 0:
        raise SystemExit(f"{action} failed: {json.dumps(payload, ensure_ascii=False)}")
    return payload


def parse_target(raw: str | None, spaceid: str | None, fatherid: str | None, selected_ticket: str | None) -> dict:
    if selected_ticket:
        return {"selected_ticket": selected_ticket}
    if spaceid and fatherid:
        return {"spaceid": spaceid, "fatherid": fatherid}
    if not raw:
        raise SystemExit("Set WEWORK_FOLDER_TOKEN or pass --spaceid/--fatherid or --selected-ticket.")

    value = raw.strip()
    if value.startswith("{"):
        try:
            data = json.loads(value)
        except json.JSONDecodeError as exc:
            raise SystemExit(f"Invalid JSON WEWORK_FOLDER_TOKEN: {exc}") from exc
        if data.get("selected_ticket"):
            return {"selected_ticket": data["selected_ticket"]}
        if data.get("spaceid") and data.get("fatherid"):
            return {"spaceid": data["spaceid"], "fatherid": data["fatherid"]}

    fields: dict[str, str] = {}
    for item in re.split(r"[;,]", value):
        if "=" in item:
            key, val = item.split("=", 1)
            fields[key.strip().lower()] = val.strip()
    if fields.get("selected_ticket"):
        return {"selected_ticket": fields["selected_ticket"]}
    if fields.get("spaceid") and fields.get("fatherid"):
        return {"spaceid": fields["spaceid"], "fatherid": fields["fatherid"]}

    if ":" in value:
        left, right = value.split(":", 1)
        if left and right:
            return {"spaceid": left, "fatherid": right}

    raise SystemExit(
        "Invalid WEWORK_FOLDER_TOKEN. Use 'spaceid:fatherid', "
        "'spaceid=...;fatherid=...', or 'selected_ticket=...'."
    )


def simple_upload(domain: str, token: str, file_path: Path, target: dict, file_name: str) -> dict:
    payload = {
        **target,
        "file_name": file_name,
        "file_base64_content": base64.b64encode(file_path.read_bytes()).decode("ascii"),
    }
    return require_ok(
        call_json("POST", f"{domain}/cgi-bin/wedrive/file_upload", token, payload),
        "wework simple file upload",
    )


def block_sha_from_tool(tool: str, file_path: Path) -> list[str]:
    result = subprocess.run([tool, str(file_path)], text=True, capture_output=True, check=False)
    if result.returncode != 0:
        raise SystemExit(result.stderr or result.stdout or f"block sha tool failed with {result.returncode}")
    hashes = re.findall(r"cumulate_sha1:\s*([0-9a-fA-F]{40})", result.stdout)
    if not hashes:
        raise SystemExit("Block SHA tool output did not contain 'cumulate_sha1:' lines.")
    return hashes


def chunk_upload(
    domain: str,
    token: str,
    file_path: Path,
    target: dict,
    file_name: str,
    block_sha_tool: str | None,
    skip_push_card: bool,
) -> dict:
    if not block_sha_tool:
        raise SystemExit(
            "WeCom files larger than 10 MB require chunk upload and block_sha values. "
            "Set WEWORK_BLOCK_SHA_TOOL to the official file_block_digest binary path."
        )

    block_sha = block_sha_from_tool(block_sha_tool, file_path)
    init_payload = {
        **target,
        "file_name": file_name,
        "size": file_path.stat().st_size,
        "block_sha": block_sha,
        "skip_push_card": skip_push_card,
    }
    init = require_ok(
        call_json("POST", f"{domain}/cgi-bin/wedrive/file_upload_init", token, init_payload),
        "wework chunk upload init",
    )
    if init.get("hit_exist"):
        return init
    upload_key = init.get("upload_key")
    if not upload_key:
        raise SystemExit(f"Chunk upload init did not return upload_key: {json.dumps(init, ensure_ascii=False)}")

    with file_path.open("rb") as handle:
        index = 1
        while True:
            chunk = handle.read(BLOCK_SIZE)
            if not chunk:
                break
            part_payload = {
                "upload_key": upload_key,
                "index": index,
                "file_base64_content": base64.b64encode(chunk).decode("ascii"),
            }
            require_ok(
                call_json("POST", f"{domain}/cgi-bin/wedrive/file_upload_part", token, part_payload),
                f"wework chunk upload part {index}",
            )
            index += 1

    finish = require_ok(
        call_json("POST", f"{domain}/cgi-bin/wedrive/file_upload_finish", token, {"upload_key": upload_key}),
        "wework chunk upload finish",
    )
    return finish


def file_info(domain: str, token: str, fileid: str) -> dict:
    return require_ok(
        call_json("POST", f"{domain}/cgi-bin/wedrive/file_info", token, {"fileid": fileid}),
        "wework file info",
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("file", type=Path)
    parser.add_argument("--access-token", default=os.environ.get("WEWORK_ACCESS_TOKEN"))
    parser.add_argument("--folder-token", default=os.environ.get("WEWORK_FOLDER_TOKEN"))
    parser.add_argument("--spaceid", default=os.environ.get("WEWORK_SPACEID"))
    parser.add_argument("--fatherid", default=os.environ.get("WEWORK_FATHERID"))
    parser.add_argument("--selected-ticket", default=os.environ.get("WEWORK_SELECTED_TICKET"))
    parser.add_argument("--domain", default="https://qyapi.weixin.qq.com")
    parser.add_argument("--file-format", default="auto", help="Accepted for parity with the unified uploader.")
    parser.add_argument("--file-name", default=None)
    parser.add_argument("--force-chunk", action="store_true")
    parser.add_argument("--block-sha-tool", default=os.environ.get("WEWORK_BLOCK_SHA_TOOL"))
    parser.add_argument("--skip-push-card", action="store_true")
    parser.add_argument("--no-file-info", action="store_true")
    args = parser.parse_args()

    if not args.access_token:
        raise SystemExit("Set WEWORK_ACCESS_TOKEN or pass --access-token.")
    path = args.file.resolve()
    if not path.exists():
        raise SystemExit(f"File not found: {path}")

    target = parse_target(args.folder_token, args.spaceid, args.fatherid, args.selected_ticket)
    file_name = args.file_name or path.name
    if path.stat().st_size <= SIMPLE_UPLOAD_LIMIT and not args.force_chunk:
        result = simple_upload(args.domain, args.access_token, path, target, file_name)
        mode = "simple"
    else:
        result = chunk_upload(
            args.domain,
            args.access_token,
            path,
            target,
            file_name,
            args.block_sha_tool,
            args.skip_push_card,
        )
        mode = "chunk"

    output: dict[str, object] = {
        "provider": "wework",
        "mode": mode,
        "file": str(path),
        "target": target,
        "result": result,
        "fileid": result.get("fileid"),
    }
    if result.get("fileid") and not args.no_file_info:
        try:
            output["file_info"] = file_info(args.domain, args.access_token, result["fileid"])
        except SystemExit as exc:
            output["file_info_error"] = str(exc)
    print(json.dumps(output, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Unified uploader for Feishu/Lark and WeCom/WeWork cloud storage."""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path


def choose_provider(provider: str) -> str:
    if provider != "auto":
        return provider
    if os.environ.get("FEISHU_ACCESS_TOKEN"):
        return "feishu"
    if os.environ.get("WEWORK_ACCESS_TOKEN"):
        return "wework"
    raise SystemExit("Set --provider or provide FEISHU_ACCESS_TOKEN / WEWORK_ACCESS_TOKEN.")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("file", type=Path)
    parser.add_argument("--provider", choices=["auto", "feishu", "wework"], default="auto")
    parser.add_argument(
        "--file-format",
        choices=["auto", "pdf", "docx", "excel", "csv", "tsv", "markdown", "file"],
        default="auto",
    )
    parser.add_argument("--access-token", default=None)
    parser.add_argument("--folder-token", default=None)
    parser.add_argument("--file-name", default=None)
    parser.add_argument("--site-domain", default=None)
    parser.add_argument("--spaceid", default=None)
    parser.add_argument("--fatherid", default=None)
    parser.add_argument("--selected-ticket", default=None)
    parser.add_argument("--force-chunk", action="store_true")
    parser.add_argument("--block-sha-tool", default=None)
    args = parser.parse_args()

    provider = choose_provider(args.provider)
    script_dir = Path(__file__).resolve().parent
    env = os.environ.copy()

    if provider == "feishu":
        if args.access_token:
            env["FEISHU_ACCESS_TOKEN"] = args.access_token
        if args.folder_token:
            env["FEISHU_FOLDER_TOKEN"] = args.folder_token
        cmd = [
            sys.executable,
            str(script_dir / "feishu_openapi_import.py"),
            str(args.file),
            "--file-format",
            args.file_format,
        ]
        if args.file_name:
            cmd.extend(["--file-name", args.file_name])
        if args.site_domain:
            cmd.extend(["--site-domain", args.site_domain])
    else:
        if args.access_token:
            env["WEWORK_ACCESS_TOKEN"] = args.access_token
        if args.folder_token:
            env["WEWORK_FOLDER_TOKEN"] = args.folder_token
        cmd = [
            sys.executable,
            str(script_dir / "wework_wedrive_upload.py"),
            str(args.file),
            "--file-format",
            args.file_format,
        ]
        if args.file_name:
            cmd.extend(["--file-name", args.file_name])
        if args.spaceid:
            cmd.extend(["--spaceid", args.spaceid])
        if args.fatherid:
            cmd.extend(["--fatherid", args.fatherid])
        if args.selected_ticket:
            cmd.extend(["--selected-ticket", args.selected_ticket])
        if args.force_chunk:
            cmd.append("--force-chunk")
        if args.block_sha_tool:
            cmd.extend(["--block-sha-tool", args.block_sha_tool])

    return subprocess.run(cmd, env=env, check=False).returncode


if __name__ == "__main__":
    raise SystemExit(main())

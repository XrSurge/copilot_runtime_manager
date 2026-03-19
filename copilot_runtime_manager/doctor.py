from __future__ import annotations

import hashlib
import json
import os
import subprocess
from pathlib import Path

from .detect import detect_platform
from .paths import read_json_file, resolve_install_paths, resolve_managed_paths, run, which


TERMUX_PACKAGES = [
    "nodejs",
    "make",
    "clang",
    "git",
    "ripgrep",
    "ndk-sysroot",
    "pkg-config",
]


def _sha256(path: Path) -> str | None:
    if not path.is_file():
        return None
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _safe_run(args: list[str]) -> dict[str, object]:
    try:
        result = run(args, check=False)
    except Exception as exc:
        return {
            "ok": False,
            "returncode": None,
            "stdout": "",
            "stderr": str(exc),
        }
    return {
        "ok": result.returncode == 0,
        "returncode": result.returncode,
        "stdout": result.stdout.strip(),
        "stderr": result.stderr.strip(),
    }


def _termux_package_state(name: str) -> bool:
    result = subprocess.run(
        ["dpkg", "-s", name],
        check=False,
        text=True,
        capture_output=True,
    )
    return result.returncode == 0 and "install ok installed" in result.stdout


def gather_doctor(
    copilot_bin: str | None = None,
    npm_root: str | None = None,
    prefix_override: str | None = None,
) -> dict[str, object]:
    platform_info = detect_platform()
    if platform_info.is_termux and not any([copilot_bin, npm_root, prefix_override]):
        managed = resolve_managed_paths()
        prefix_override = str(managed.prefix)
        copilot_bin = str(managed.copilot_bin)
        npm_root = str(managed.npm_root)
    paths = resolve_install_paths(copilot_bin=copilot_bin, npm_root=npm_root, prefix_override=prefix_override)
    package_json = read_json_file(paths.copilot_package_json) if paths.copilot_package_json.is_file() else {}
    gyp_text = paths.gyp_include.read_text(encoding="utf-8") if paths.gyp_include.is_file() else ""
    node_version = _safe_run(["node", "-v"])
    npm_version = _safe_run(["npm", "-v"])
    copilot_version = _safe_run([str(paths.copilot_bin), "--version"])
    termux_packages = {
        name: _termux_package_state(name)
        for name in TERMUX_PACKAGES
    } if platform_info.is_termux else {}
    pty_src_hash = _sha256(paths.node_pty_build)
    pty_dst_hash = _sha256(paths.pty_destination)
    rg_src_hash = _sha256(paths.rg_source)
    rg_dst_hash = _sha256(paths.rg_destination)
    return {
        "platform": platform_info.as_dict(),
        "commands": {
            "node": which("node"),
            "npm": which("npm"),
            "copilot": str(paths.copilot_bin),
            "host_copilot": which("copilot"),
            "rg": which("rg"),
        },
        "versions": {
            "node": node_version,
            "npm": npm_version,
            "copilot_cli": copilot_version,
            "copilot_package": package_json.get("version"),
        },
        "package_metadata": {
            "name": package_json.get("name"),
            "optionalDependencies": package_json.get("optionalDependencies", {}),
        },
        "paths": paths.as_dict(),
        "gyp": {
            "exists": paths.gyp_include.is_file(),
            "android_ndk_path_empty": "'android_ndk_path': ''" in gyp_text,
            "android_sdk_path_empty": "'android_sdk_path': ''" in gyp_text,
        },
        "assets": {
            "pty_source_exists": paths.node_pty_build.is_file(),
            "pty_destination_exists": paths.pty_destination.is_file(),
            "pty_destination_is_symlink": paths.pty_destination.is_symlink(),
            "pty_hash_match": bool(pty_src_hash and pty_src_hash == pty_dst_hash),
            "pty_source_sha256": pty_src_hash,
            "pty_destination_sha256": pty_dst_hash,
            "rg_source_exists": paths.rg_source.is_file(),
            "rg_destination_exists": paths.rg_destination.is_file(),
            "rg_destination_is_symlink": paths.rg_destination.is_symlink(),
            "rg_hash_match": bool(rg_src_hash and rg_src_hash == rg_dst_hash),
            "rg_source_sha256": rg_src_hash,
            "rg_destination_sha256": rg_dst_hash,
        },
        "termux_packages": termux_packages,
        "takeover": {
            "active": (
                os.path.realpath(which("copilot") or "") == str(paths.copilot_bin.resolve())
                if which("copilot") and paths.copilot_bin.exists()
                else False
            ),
            "host_copilot_resolved": os.path.realpath(which("copilot") or "") if which("copilot") else None,
            "managed_copilot_resolved": str(paths.copilot_bin.resolve()) if paths.copilot_bin.exists() else None,
        },
    }


def format_doctor_json(data: dict[str, object]) -> str:
    return json.dumps(data, indent=2, sort_keys=True)

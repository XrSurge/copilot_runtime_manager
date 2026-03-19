from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

from .detect import detect_platform
from .doctor import gather_doctor
from .paths import (
    build_managed_npm_env,
    read_json_file,
    resolve_managed_paths,
    run,
)
from .repair import repair_termux_install


TERMUX_PACKAGES = [
    "nodejs",
    "make",
    "clang",
    "git",
    "ripgrep",
    "ndk-sysroot",
    "pkg-config",
]


def _ensure_termux_packages() -> None:
    missing = []
    for name in TERMUX_PACKAGES:
        result = subprocess.run(
            ["dpkg", "-s", name],
            check=False,
            text=True,
            capture_output=True,
        )
        if result.returncode != 0 or "install ok installed" not in result.stdout:
            missing.append(name)
    if missing:
        run(["pkg", "install", "-y", *missing])


def _termux_host_prefix() -> Path:
    platform_info = detect_platform()
    prefix = platform_info.prefix or "/data/data/com.termux/files/usr"
    return Path(prefix).expanduser()


def _termux_host_npm_env() -> dict[str, str]:
    prefix = _termux_host_prefix()
    env = dict(os.environ)
    env["npm_config_prefix"] = str(prefix)
    env["PATH"] = f"{prefix / 'bin'}:{env.get('PATH', '')}"
    return env


def _termux_host_copilot_path() -> Path:
    return _termux_host_prefix() / "bin" / "copilot"


def _takeover_active(paths) -> bool:
    host_copilot = _termux_host_copilot_path()
    if not host_copilot.is_symlink():
        return False
    try:
        return host_copilot.resolve() == paths.copilot_bin.resolve()
    except FileNotFoundError:
        return False


def _write_state(paths, *, last_command: str, activated: bool | None = None) -> None:
    package_version = None
    if paths.copilot_package_json.is_file():
        package_version = read_json_file(paths.copilot_package_json).get("version")
    state_file = resolve_managed_paths().state_file
    state = {
        "platform": "termux-managed",
        "prefix": str(paths.prefix),
        "copilot_dir": str(paths.copilot_dir),
        "copilot_bin": str(paths.copilot_bin),
        "npm_root": str(paths.npm_root),
        "last_command": last_command,
        "copilot_version": package_version,
        "activated": _takeover_active(paths) if activated is None else bool(activated),
    }
    state_file.parent.mkdir(parents=True, exist_ok=True)
    state_file.write_text(json.dumps(state, indent=2, sort_keys=True), encoding="utf-8")


def install_termux_managed(
    *,
    version: str | None = None,
    rebuild_node_pty: bool = False,
) -> dict[str, object]:
    platform_info = detect_platform()
    if not platform_info.is_termux:
        raise RuntimeError("managed install is only implemented for Termux")

    _ensure_termux_packages()
    paths = resolve_managed_paths()
    paths.home.mkdir(parents=True, exist_ok=True)
    paths.prefix.mkdir(parents=True, exist_ok=True)
    env = build_managed_npm_env(paths)
    package_spec = "@github/copilot@latest" if not version else f"@github/copilot@{version}"
    run(["npm", "i", "-g", package_spec], env=env)
    run(["npm", "i", "-g", "node-pty@latest"], env=env)
    repair = repair_termux_install(
        copilot_bin=str(paths.copilot_bin),
        npm_root=str(paths.npm_root),
        prefix_override=str(paths.prefix),
        rebuild_node_pty=rebuild_node_pty,
        env=env,
    )
    _write_state(paths, last_command="install")
    return {
        "ok": True,
        "install_paths": paths.as_dict(),
        "repair": repair,
    }


def update_termux_managed(*, rebuild_node_pty: bool = False) -> dict[str, object]:
    result = install_termux_managed(version=None, rebuild_node_pty=rebuild_node_pty)
    result["updated"] = True
    return result


def ensure_termux_managed_install() -> dict[str, object]:
    platform_info = detect_platform()
    if not platform_info.is_termux:
        raise RuntimeError("managed install is only implemented for Termux")
    paths = resolve_managed_paths()
    if not paths.copilot_package_json.is_file():
        return install_termux_managed()
    doctor = gather_doctor(
        copilot_bin=str(paths.copilot_bin),
        npm_root=str(paths.npm_root),
        prefix_override=str(paths.prefix),
    )
    assets = doctor.get("assets") or {}
    cli = (doctor.get("versions") or {}).get("copilot_cli") or {}
    if not assets.get("pty_hash_match") or not assets.get("rg_hash_match") or not cli.get("ok"):
        env = build_managed_npm_env(paths)
        repair = repair_termux_install(
            copilot_bin=str(paths.copilot_bin),
            npm_root=str(paths.npm_root),
            prefix_override=str(paths.prefix),
            env=env,
        )
        _write_state(paths, last_command="repair")
        return {
            "ok": True,
            "install_paths": paths.as_dict(),
            "repair": repair,
        }
    _write_state(paths, last_command="check")
    return {
        "ok": True,
        "install_paths": paths.as_dict(),
        "doctor": doctor,
    }


def exec_termux_managed_copilot(argv: list[str]) -> int:
    ensure_termux_managed_install()
    paths = resolve_managed_paths()
    env = build_managed_npm_env(paths)
    os.execvpe(str(paths.copilot_bin), [str(paths.copilot_bin), *argv], env)
    raise AssertionError("os.execvpe returned unexpectedly")


def activate_termux_managed_takeover() -> dict[str, object]:
    platform_info = detect_platform()
    if not platform_info.is_termux:
        raise RuntimeError("managed takeover is only implemented for Termux")

    ensure_termux_managed_install()
    paths = resolve_managed_paths()
    host_prefix = _termux_host_prefix()
    host_copilot = _termux_host_copilot_path()
    host_package_dir = host_prefix / "lib" / "node_modules" / "@github" / "copilot"
    global_remove = None

    if host_package_dir.exists():
        global_remove = run(["npm", "rm", "-g", "@github/copilot"], env=_termux_host_npm_env(), check=False)
        if global_remove.returncode != 0 and host_package_dir.exists():
            raise RuntimeError(
                "Failed to remove global @github/copilot:\n"
                f"stdout:\n{global_remove.stdout}\n"
                f"stderr:\n{global_remove.stderr}"
            )

    host_copilot.parent.mkdir(parents=True, exist_ok=True)
    if host_copilot.exists() or host_copilot.is_symlink():
        host_copilot.unlink()
    host_copilot.symlink_to(paths.copilot_bin)

    _write_state(paths, last_command="activate", activated=True)
    return {
        "ok": True,
        "activated": True,
        "install_paths": paths.as_dict(),
        "host_copilot": str(host_copilot),
        "host_copilot_resolved": str(host_copilot.resolve()),
        "global_package_removed": not host_package_dir.exists(),
        "global_remove": None if global_remove is None else {
            "returncode": global_remove.returncode,
            "stdout": global_remove.stdout.strip(),
            "stderr": global_remove.stderr.strip(),
        },
    }

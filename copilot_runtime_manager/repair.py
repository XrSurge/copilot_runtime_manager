from __future__ import annotations

import json
import shutil
from pathlib import Path

from .detect import detect_platform
from .doctor import gather_doctor
from .paths import build_managed_npm_env, resolve_install_paths, resolve_managed_paths, run


GYP_INCLUDE_TEXT = """{
  'variables': {
    'android_ndk_path': '',
    'android_sdk_path': ''
  }
}
"""


def _write_gyp_include(path: Path) -> bool:
    path.parent.mkdir(parents=True, exist_ok=True)
    existing = path.read_text(encoding="utf-8") if path.exists() else None
    if existing == GYP_INCLUDE_TEXT:
        return False
    path.write_text(GYP_INCLUDE_TEXT, encoding="utf-8")
    return True


def _copy_file(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists() or dst.is_symlink():
        dst.unlink()
    shutil.copy2(src, dst)
    mode = src.stat().st_mode
    dst.chmod(mode)


def _ensure_node_pty_build(
    paths,
    *,
    rebuild: bool = False,
    env: dict[str, str] | None = None,
) -> dict[str, object]:
    installed = False
    if rebuild or not paths.node_pty_build.is_file():
        run(["npm", "i", "-g", "node-pty@latest"], env=env)
        installed = True
    if not paths.node_pty_build.is_file():
        raise RuntimeError(f"node-pty build output not found: {paths.node_pty_build}")
    return {
        "installed_or_rebuilt": installed,
        "source": str(paths.node_pty_build),
    }


def repair_termux_install(
    *,
    copilot_bin: str | None = None,
    npm_root: str | None = None,
    prefix_override: str | None = None,
    rebuild_node_pty: bool = False,
    env: dict[str, str] | None = None,
) -> dict[str, object]:
    platform_info = detect_platform()
    if not platform_info.is_termux:
        raise RuntimeError("repair is currently implemented only for Termux/Android")

    if not any([copilot_bin, npm_root, prefix_override]):
        managed = resolve_managed_paths()
        prefix_override = str(managed.prefix)
        copilot_bin = str(managed.copilot_bin)
        npm_root = str(managed.npm_root)
        env = build_managed_npm_env(managed)

    paths = resolve_install_paths(
        copilot_bin=copilot_bin,
        npm_root=npm_root,
        prefix_override=prefix_override,
    )
    if not paths.copilot_dir.is_dir():
        raise RuntimeError(f"Copilot package directory not found: {paths.copilot_dir}")

    gyp_changed = _write_gyp_include(paths.gyp_include)
    node_pty = _ensure_node_pty_build(paths, rebuild=rebuild_node_pty, env=env)
    if not paths.rg_source.is_file():
        raise RuntimeError(f"Termux ripgrep binary not found: {paths.rg_source}")

    _copy_file(paths.node_pty_build, paths.pty_destination)
    _copy_file(paths.rg_source, paths.rg_destination)

    smoke = run([str(paths.copilot_bin), "--version"], check=False)
    result = {
        "ok": smoke.returncode == 0,
        "gyp_changed": gyp_changed,
        "node_pty": node_pty,
        "copied": {
            "pty": {
                "source": str(paths.node_pty_build),
                "destination": str(paths.pty_destination),
            },
            "rg": {
                "source": str(paths.rg_source),
                "destination": str(paths.rg_destination),
            },
        },
        "smoke_test": {
            "returncode": smoke.returncode,
            "stdout": smoke.stdout.strip(),
            "stderr": smoke.stderr.strip(),
        },
        "doctor": gather_doctor(copilot_bin=str(paths.copilot_bin), npm_root=str(paths.npm_root)),
    }
    if not result["ok"]:
        raise RuntimeError(json.dumps(result, indent=2, sort_keys=True))
    return result

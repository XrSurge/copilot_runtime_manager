from __future__ import annotations

import json
import os
import shutil
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path


WRAPPER_HOME_ENV = "COPILOT_WRAPPER_HOME"
DEFAULT_WRAPPER_HOME = Path.home() / ".local/share/copilot_runtime_manager"


class UserFacingError(RuntimeError):
    pass


def get_current_cwd() -> Path | None:
    try:
        return Path.cwd()
    except FileNotFoundError:
        return None


def ensure_live_cwd() -> Path:
    cwd = get_current_cwd()
    if cwd is None:
        raise UserFacingError("Current working directory no longer exists. Change directories and retry.")
    return cwd


def run(
    args: list[str],
    *,
    check: bool = True,
    env: dict[str, str] | None = None,
    cwd: str | Path | None = None,
) -> subprocess.CompletedProcess[str]:
    if cwd is None:
        cwd = ensure_live_cwd()
    merged_env = dict(os.environ)
    if env:
        merged_env.update({key: str(value) for key, value in env.items()})
    return subprocess.run(
        args,
        check=check,
        text=True,
        capture_output=True,
        env=merged_env,
        cwd=str(cwd),
    )


def which(name: str) -> str | None:
    return shutil.which(name)


def require_which(name: str) -> Path:
    resolved = which(name)
    if not resolved:
        raise RuntimeError(f"Required command not found: {name}")
    return Path(resolved)


def read_json_file(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def get_wrapper_home(root: str | None = None) -> Path:
    if root:
        return Path(root).expanduser()
    env_root = os.environ.get(WRAPPER_HOME_ENV)
    if env_root:
        return Path(env_root).expanduser()
    return DEFAULT_WRAPPER_HOME


def get_managed_prefix(root: str | None = None) -> Path:
    return get_wrapper_home(root) / "runtime"


@dataclass
class InstallPaths:
    copilot_bin: Path
    prefix: Path
    npm_root: Path
    copilot_dir: Path
    copilot_package_json: Path
    node_pty_dir: Path
    node_pty_build: Path
    pty_destination: Path
    rg_source: Path
    rg_destination: Path
    gyp_include: Path

    def as_dict(self) -> dict[str, str]:
        raw = asdict(self)
        return {key: str(value) for key, value in raw.items()}


@dataclass
class ManagedPaths:
    home: Path
    prefix: Path
    npm_root: Path
    bin_dir: Path
    copilot_bin: Path
    copilot_dir: Path
    copilot_package_json: Path
    node_pty_dir: Path
    node_pty_build: Path
    pty_destination: Path
    rg_source: Path
    rg_destination: Path
    state_file: Path
    gyp_include: Path

    def as_dict(self) -> dict[str, str]:
        raw = asdict(self)
        return {key: str(value) for key, value in raw.items()}


def resolve_install_paths(
    copilot_bin: str | None = None,
    npm_root: str | None = None,
    prefix_override: str | None = None,
) -> InstallPaths:
    if prefix_override:
        prefix = Path(prefix_override).expanduser()
        npm_root_path = Path(npm_root).expanduser() if npm_root else prefix / "lib/node_modules"
        copilot_path = Path(copilot_bin).expanduser() if copilot_bin else prefix / "bin/copilot"
    else:
        copilot_path = Path(copilot_bin) if copilot_bin else require_which("copilot")
        prefix = copilot_path.parent.parent
        if npm_root:
            npm_root_path = Path(npm_root)
        else:
            npm_root_path = Path(run(["npm", "root", "-g"]).stdout.strip())
    copilot_dir = prefix / "lib/node_modules/@github/copilot"
    return InstallPaths(
        copilot_bin=copilot_path,
        prefix=prefix,
        npm_root=npm_root_path,
        copilot_dir=copilot_dir,
        copilot_package_json=copilot_dir / "package.json",
        node_pty_dir=npm_root_path / "node-pty",
        node_pty_build=npm_root_path / "node-pty/build/Release/pty.node",
        pty_destination=copilot_dir / "prebuilds/android-arm64/pty.node",
        rg_source=require_which("rg"),
        rg_destination=copilot_dir / "ripgrep/bin/android-arm64/rg",
        gyp_include=Path.home() / ".gyp/include.gypi",
    )


def resolve_managed_paths(root: str | None = None) -> ManagedPaths:
    home = get_wrapper_home(root)
    prefix = get_managed_prefix(root)
    npm_root = prefix / "lib/node_modules"
    bin_dir = prefix / "bin"
    copilot_dir = npm_root / "@github/copilot"
    return ManagedPaths(
        home=home,
        prefix=prefix,
        npm_root=npm_root,
        bin_dir=bin_dir,
        copilot_bin=bin_dir / "copilot",
        copilot_dir=copilot_dir,
        copilot_package_json=copilot_dir / "package.json",
        node_pty_dir=npm_root / "node-pty",
        node_pty_build=npm_root / "node-pty/build/Release/pty.node",
        pty_destination=copilot_dir / "prebuilds/android-arm64/pty.node",
        rg_source=require_which("rg"),
        rg_destination=copilot_dir / "ripgrep/bin/android-arm64/rg",
        state_file=home / "state.json",
        gyp_include=Path.home() / ".gyp/include.gypi",
    )


def build_managed_npm_env(paths: ManagedPaths) -> dict[str, str]:
    env = dict(os.environ)
    env["npm_config_prefix"] = str(paths.prefix)
    env["PATH"] = f"{paths.bin_dir}:{env.get('PATH', '')}"
    return env


def resolve_host_copilot_entrypoint() -> list[str] | None:
    try:
        npm_root = Path(run(["npm", "root", "-g"]).stdout.strip())
    except Exception:
        return None
    package_dir = npm_root / "@github/copilot"
    package_json = package_dir / "package.json"
    if not package_json.is_file():
        return None
    try:
        pkg = read_json_file(package_json)
    except Exception:
        return None
    bin_map = pkg.get("bin") or {}
    rel = None
    if isinstance(bin_map, dict):
        rel = bin_map.get("copilot")
    elif isinstance(bin_map, str):
        rel = bin_map
    if not rel:
        return None
    target = package_dir / rel
    if not target.exists():
        return None
    if target.suffix == ".js":
        node = which("node")
        if not node:
            return None
        return [node, str(target)]
    return [str(target)]

from __future__ import annotations

import os
import platform
from dataclasses import asdict, dataclass
from pathlib import Path


TERMUX_PREFIX = Path("/data/data/com.termux/files/usr")


@dataclass
class PlatformInfo:
    system: str
    machine: str
    release: str
    home: str
    prefix: str
    shell: str
    is_termux: bool
    is_linux: bool
    is_android: bool
    is_aarch64: bool
    platform_id: str

    def as_dict(self) -> dict[str, object]:
        return asdict(self)


def detect_platform() -> PlatformInfo:
    uname = os.uname()
    prefix = os.environ.get("PREFIX", "")
    is_termux = prefix.startswith(str(TERMUX_PREFIX)) or TERMUX_PREFIX.joinpath("bin/pkg").exists()
    system = platform.system() or uname.sysname
    machine = platform.machine() or uname.machine
    release = platform.release() or uname.release
    is_linux = system.lower() == "linux"
    is_android = is_termux or "android" in release.lower()
    is_aarch64 = machine.lower() in {"aarch64", "arm64"}
    platform_id = "termux" if is_termux else system.lower()
    return PlatformInfo(
        system=system,
        machine=machine,
        release=release,
        home=os.environ.get("HOME", str(Path.home())),
        prefix=prefix,
        shell=os.environ.get("SHELL", ""),
        is_termux=is_termux,
        is_linux=is_linux,
        is_android=is_android,
        is_aarch64=is_aarch64,
        platform_id=platform_id,
    )

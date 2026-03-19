from __future__ import annotations

import argparse
import json
import sys

from .detect import detect_platform
from .doctor import format_doctor_json, gather_doctor
from .installer import (
    activate_termux_managed_takeover,
    ensure_termux_managed_install,
    exec_termux_managed_copilot,
    install_termux_managed,
    update_termux_managed,
)
from .paths import UserFacingError, ensure_live_cwd
from .repair import repair_termux_install


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="copilot-runtime-manager")
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("detect", help="Print platform detection data as JSON.")

    doctor_parser = subparsers.add_parser("doctor", help="Inspect a Copilot install.")
    doctor_parser.add_argument("--copilot-bin", default=None)
    doctor_parser.add_argument("--npm-root", default=None)
    doctor_parser.add_argument("--prefix", default=None)

    repair_parser = subparsers.add_parser("repair", help="Repair a Termux Copilot install.")
    repair_parser.add_argument("--copilot-bin", default=None)
    repair_parser.add_argument("--npm-root", default=None)
    repair_parser.add_argument("--prefix", default=None)
    repair_parser.add_argument("--rebuild-node-pty", action="store_true")

    install_parser = subparsers.add_parser("install", help="Install managed Copilot for Termux.")
    install_parser.add_argument("--version", default=None)
    install_parser.add_argument("--rebuild-node-pty", action="store_true")

    update_parser = subparsers.add_parser("update", help="Update managed Copilot for Termux.")
    update_parser.add_argument("--rebuild-node-pty", action="store_true")

    subparsers.add_parser("activate", help="Replace the host `copilot` path with the managed runtime.")
    run_parser = subparsers.add_parser("run", help="Run the managed Copilot runtime directly.")
    run_parser.add_argument("args", nargs=argparse.REMAINDER)
    subparsers.add_parser("ensure", help="Ensure the managed Termux install is healthy.")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        if args.command == "detect":
            print(json.dumps(detect_platform().as_dict(), indent=2, sort_keys=True))
            return 0

        if args.command == "doctor":
            ensure_live_cwd()
            print(format_doctor_json(
                gather_doctor(
                    copilot_bin=args.copilot_bin,
                    npm_root=args.npm_root,
                    prefix_override=args.prefix,
                )
            ))
            return 0

        if args.command == "repair":
            ensure_live_cwd()
            result = repair_termux_install(
                copilot_bin=args.copilot_bin,
                npm_root=args.npm_root,
                prefix_override=args.prefix,
                rebuild_node_pty=args.rebuild_node_pty,
            )
            print(json.dumps(result, indent=2, sort_keys=True))
            return 0

        if args.command == "install":
            ensure_live_cwd()
            print(json.dumps(
                install_termux_managed(
                    version=args.version,
                    rebuild_node_pty=args.rebuild_node_pty,
                ),
                indent=2,
                sort_keys=True,
            ))
            return 0

        if args.command == "update":
            ensure_live_cwd()
            print(json.dumps(
                update_termux_managed(rebuild_node_pty=args.rebuild_node_pty),
                indent=2,
                sort_keys=True,
            ))
            return 0

        if args.command == "ensure":
            ensure_live_cwd()
            print(json.dumps(ensure_termux_managed_install(), indent=2, sort_keys=True))
            return 0

        if args.command == "activate":
            ensure_live_cwd()
            print(json.dumps(activate_termux_managed_takeover(), indent=2, sort_keys=True))
            return 0

        if args.command == "run":
            return copilot_main(args.args)

        parser.error(f"unknown command: {args.command}")
        return 2
    except UserFacingError as exc:
        print(f"copilot-runtime-manager: {exc}", file=sys.stderr)
        return 1


def copilot_main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args[:1] == ["--"]:
        args = args[1:]
    try:
        ensure_live_cwd()
        platform_info = detect_platform()
        if platform_info.is_termux and platform_info.is_aarch64:
            return exec_termux_managed_copilot(args)
        raise UserFacingError("Transparent `copilot` launch is only supported on Termux in this package.")
    except UserFacingError as exc:
        print(f"copilot: {exc}", file=sys.stderr)
        return 1

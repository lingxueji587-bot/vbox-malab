"""Command line interface for vbox-malab."""

from __future__ import annotations

import argparse
import json
import sys
from typing import List, Optional

from . import __version__
from .config import ConfigError, LabConfig
from .runner import LabRunner
from .vbox import VBoxManage


def _cmd_doctor(args: argparse.Namespace) -> int:
    cfg = LabConfig.from_json(args.config)
    runner = LabRunner(cfg, VBoxManage(executable=cfg.vboxmanage, dry_run=args.dry_run))
    result = runner.doctor()
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        for check in result["checks"]:
            mark = "ok  " if check["ok"] else "FAIL"
            print(f"[{mark}] {check['name']}: {check['detail']}")
    return 0 if result["ok"] else 1


def _cmd_plan(args: argparse.Namespace) -> int:
    cfg = LabConfig.from_json(args.config)
    runner = LabRunner(cfg, VBoxManage(executable=cfg.vboxmanage, dry_run=True))
    plan = runner.plan(args.sample)
    if args.json:
        print(json.dumps(plan, ensure_ascii=False, indent=2))
    else:
        for argv in plan:
            print(" ".join(f'"{a}"' if " " in a else a for a in argv))
    return 0


def _cmd_run(args: argparse.Namespace) -> int:
    cfg = LabConfig.from_json(args.config)
    runner = LabRunner(cfg, VBoxManage(executable=cfg.vboxmanage, dry_run=args.dry_run))
    report = runner.run(args.sample, args.out)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"ok={report['ok']} sample={report['sample']['sha256']}")
        for step in report["steps"]:
            mark = "ok  " if step["ok"] else "FAIL"
            print(f"[{mark}] {step['name']} {step['detail']}".rstrip())
    return 0 if report["ok"] else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="vbox-malab", description=__doc__)
    parser.add_argument("--version", action="version", version=__version__)
    sub = parser.add_subparsers(dest="command", required=True)

    p_doctor = sub.add_parser("doctor", help="check VBoxManage, VM, snapshot and password")
    p_doctor.add_argument("--config", required=True)
    p_doctor.add_argument("--json", action="store_true")
    p_doctor.add_argument("--dry-run", action="store_true")
    p_doctor.set_defaults(func=_cmd_doctor)

    p_plan = sub.add_parser("plan", help="print the VBoxManage commands without running them")
    p_plan.add_argument("--config", required=True)
    p_plan.add_argument("--sample", required=True)
    p_plan.add_argument("--json", action="store_true")
    p_plan.set_defaults(func=_cmd_plan)

    p_run = sub.add_parser("run", help="run one sample and write out/report.json")
    p_run.add_argument("--config", required=True)
    p_run.add_argument("--sample", required=True)
    p_run.add_argument("--out", default="out")
    p_run.add_argument("--json", action="store_true")
    p_run.add_argument("--dry-run", action="store_true")
    p_run.set_defaults(func=_cmd_run)

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except (ConfigError, FileNotFoundError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

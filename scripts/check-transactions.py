#!/usr/bin/env python3
"""check-transactions.py — validate append-only transaction records.

Checks naming, shared numeric sequence, explicit reply links, body metadata,
task references and state transitions.  `transaction/` is an optional input
area, never a spec layer; an absent directory passes.

Usage: python scripts/check-transactions.py [--json] [--root DIR]
Exit codes: 0 = pass, 1 = violation, 2 = usage/environment error.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from lib import transactions as tx  # noqa: E402

USAGE = (
    "用法: python scripts/check-transactions.py [--json] [--root DIR]\n"
    "退出码: 0=通过 1=存在违规 2=调用/环境错误\n"
)


def main(argv: list[str]) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    json_mode = False
    root_arg: str | None = None
    index = 0
    while index < len(argv):
        arg = argv[index]
        if arg == "--json":
            json_mode = True
        elif arg == "--root":
            index += 1
            if index >= len(argv):
                print("✗ --root 需要目录参数", file=sys.stderr)
                return 2
            root_arg = argv[index]
        elif arg.startswith("--root="):
            root_arg = arg.split("=", 1)[1]
        elif arg in ("--help", "-h"):
            print(USAGE, end="")
            return 0
        elif arg in ("--stage", "--stage=ready", "--stage=draft"):
            print("✗ 本门禁与阶段无关: 不接受 --stage", file=sys.stderr)
            return 2
        else:
            print(f"✗ 未知参数: {arg}", file=sys.stderr)
            print(USAGE, end="", file=sys.stderr)
            return 2
        index += 1
    root = Path(root_arg).resolve() if root_arg else Path(__file__).resolve().parent.parent
    if not root.is_dir():
        print(f"✗ --root 目录不存在: {root}", file=sys.stderr)
        return 2

    result = tx.validate_repository(root)
    code = 0 if result.ok else 1
    if json_mode:
        payload = {
            "script": "check-transactions.py",
            "root": str(root),
            "status": "pass" if result.ok else "violation",
            "exit_code": code,
            "error_count": len(result.problems),
            "transaction_count": len(result.views),
            "record_count": len(result.records),
            "errors": result.problems,
        }
        print(json.dumps(payload, ensure_ascii=False))
    elif result.ok:
        suffix = "" if result.enabled else "；输入目录未启用"
        print(
            f"✓ transaction 检查通过（{len(result.views)} 个 transaction，"
            f"{len(result.records)} 条记录{suffix}）"
        )
    else:
        print(f"✗ transaction 检查失败（{len(result.problems)} 项）")
        for problem in result.problems:
            print(f"  - {problem}")
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

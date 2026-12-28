#!/usr/bin/env python3
"""SSD-Template 仓内机器能力的单入口(契约 §5)。

用法(命令名、参数、退出码一律以实施契约 §5 为准):

    python scripts/ssdctl.py scan [--json] [--layer L] [--check]
    python scripts/ssdctl.py criteria <artifact> [--json]
    python scripts/ssdctl.py gate [--json]
    python scripts/ssdctl.py advance <artifact> --to <Ready|Implemented|Deprecated>
                                     [--actor agent:<id>] [--external <ref>] [--dry-run]
    python scripts/ssdctl.py queue <artifact> [--json]
    python scripts/ssdctl.py verify <artifact>

    python scripts/ssdctl.py task scan|list [--json]
    python scripts/ssdctl.py task brief <task-ref> [--json]
    python scripts/ssdctl.py task claim <task-ref> --actor agent:<id>
    python scripts/ssdctl.py task submit <task-ref> --actor <actor> --evidence <ref>
    python scripts/ssdctl.py task accept|reject <task-ref> --actor <actor> --evidence/--reason <text>
    python scripts/ssdctl.py task abandon|drop|block <task-ref> --actor <actor> --reason <text>
    python scripts/ssdctl.py task unblock <task-ref> --actor <actor> --evidence <text>
    python scripts/ssdctl.py task verify [--json]

    python scripts/ssdctl.py transaction scan [--json]
    python scripts/ssdctl.py transaction append <transaction-id> --direction <in|out>
                                     --kind <type> [--reply-to <record-id>] [--refs a,b]
                                     [--tasks a,b] [--outcome <outcome>] [--text <body>]
                                     [--at <ISO-8601>]

F9(单载体):仓内**没有控制平面**。状态与评审的唯一权威载体 = 制品本身;
人与 agent 跑的是**同一条** `advance` —— 差异只在署名来源:
agent 用 `--actor agent:<id>`(机器写复审块),人**先**在制品 `## 复审 (Review)`
段自己写好署名再跑同一条命令(机器原样保留、不覆盖)。

退出码(契约 INV-7):0=通过/成功,1=违规/校验失败,2=用法或内部错误。
判据文件缺失时一律退 2 并明确报错 —— **绝不静默放行**。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

if __package__ in (None, ""):  # 允许 `python scripts/ssdctl.py` 直接运行
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from lib import commands  # noqa: E402
from lib.commands import EXIT_OK, EXIT_USAGE, UsageError  # noqa: E402
from lib.paths import find_repo_root  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ssdctl.py",
        description="SSD-Template 仓内机器能力单入口(实施契约 §5)",
    )
    sub = parser.add_subparsers(dest="command", required=True, metavar="<command>")

    scan = sub.add_parser("scan", help="扫描制品并打印派生视图(不落盘)")
    scan.add_argument("--json", action="store_true", help="输出 JSON")
    scan.add_argument("--layer", default=None, help="只处理某一层(prd/td/test-case)")
    scan.add_argument("--check", action="store_true", help="跨制品一致性检查(上游闸门/PRD 与 Tech Design 规格双件 Implemented 同步/字段自洽),不通过退 1")

    criteria = sub.add_parser("criteria", help="对单个制品跑判据(或用 --repo 只跑仓库层判据)")
    criteria.add_argument("artifact", nargs="?", help="制品路径(仓库相对);与 --repo 互斥")
    criteria.add_argument(
        "--repo", action="store_true", help="只跑仓库层判据(与 gate 的仓库层同源)"
    )
    criteria.add_argument("--json", action="store_true", help="输出 JSON")

    gate = sub.add_parser("gate", help="跑全部仓内门禁 + 判据 + 制品自洽性")
    gate.add_argument("--json", action="store_true", help="输出 JSON")

    advance = sub.add_parser("advance", help="推进制品状态(先全量校验,再一次性写入)")
    advance.add_argument("artifact", help="制品路径(仓库相对)")
    advance.add_argument("--to", required=True, help="目标状态:Ready/Implemented/Deprecated")
    advance.add_argument("--actor", default="agent:ssdctl", help="操作者(只接受 agent:<id>;人工署名写在制品的 `## 复审 (Review)` 段内)")
    advance.add_argument("--external", default=None, help="外部事实依据 `external:<ref>`(Implemented / Deprecated 必填)")
    advance.add_argument("--dry-run", action="store_true", help="只校验并打印计划,不写任何文件")

    queue = sub.add_parser("queue", help="列出待人工裁决的判据项")
    queue.add_argument("artifact", help="制品路径(仓库相对)")
    queue.add_argument("--json", action="store_true", help="输出 JSON")

    verify = sub.add_parser("verify", help="校验状态块/复审块是否自洽")
    verify.add_argument("artifact", help="制品路径(仓库相对)")

    task = sub.add_parser("task", help="任务记录、尝试事件与派生派工视图（task/，非规格状态轴）")
    task_sub = task.add_subparsers(dest="task_command", required=True, metavar="<task-command>")

    task_parsers = {
        name: task_sub.add_parser(name, help=help_text)
        for name, help_text in (
            ("scan", "列出任务定义派生的状态、可派发性与原因（只读）"),
            ("list", "同 scan，按行列出任务"),
            ("brief", "渲染单个任务的简报"),
            ("claim", "领取任务：产生新的 Running 尝试"),
            ("submit", "提交当前 Running 尝试的证据（转为 Submitted）"),
            ("accept", "验收 Submitted 尝试，任务转为 Done"),
            ("reject", "退回 Submitted 尝试，任务保持 Open 可重试"),
            ("abandon", "放弃当前 Running 尝试，任务保持 Open"),
            ("drop", "丢弃 Open 任务（Dropped），同时取消未结束尝试"),
            ("block", "为 Open 任务登记阻塞（独立于任务生命周期）"),
            ("unblock", "解除任务的阻塞"),
            ("verify", "校验任务定义、事件账本与停滞提醒"),
        )
    }

    task_scan = task_parsers["scan"]
    task_scan.add_argument("--json", action="store_true", help="输出 JSON")

    task_list = task_parsers["list"]
    task_list.add_argument("--json", action="store_true", help="输出 JSON")

    task_brief = task_parsers["brief"]
    task_brief.add_argument("task_ref", help="任务引用 task/{transaction-id}/T-{名称}.md")
    task_brief.add_argument("--json", action="store_true", help="输出 JSON")

    event_help = {
        "claim": "领取任务，产生新的 Running 尝试",
        "submit": "提交当前尝试的产出证据",
        "accept": "验收当前已提交尝试",
        "reject": "退回当前已提交尝试",
        "abandon": "放弃当前 Running 尝试",
        "drop": "丢弃 Open 任务",
        "block": "登记阻塞",
        "unblock": "解除阻塞",
    }
    for event_name, help_text in event_help.items():
        parser_for_event = task_parsers[event_name]
        parser_for_event.set_defaults(task_event=event_name)
        parser_for_event.add_argument("task_ref", help="任务引用 task/{transaction-id}/T-{名称}.md")
        parser_for_event.add_argument("--actor", required=True, help="操作者 agent:<id> 或 human:<name>")
        if event_name in ("submit", "accept", "unblock"):
            parser_for_event.add_argument("--evidence", required=True, help="证据引用或说明")
        if event_name in ("reject", "abandon", "drop", "block"):
            parser_for_event.add_argument("--reason", required=True, help="原因")
        parser_for_event.add_argument("--at", default=None, help="事件时间(带时区 ISO-8601)；省略取当前时间")

    task_verify = task_parsers["verify"]
    task_verify.add_argument("--json", action="store_true", help="输出 JSON")

    transaction = sub.add_parser("transaction", help="追加事务输入/输出记录并查看派生状态(非规格层)")
    tx_sub = transaction.add_subparsers(dest="transaction_command", required=True, metavar="<transaction-command>")
    tx_commands = (
        ("scan", "列出 transaction 的派生状态与关联任务(不落盘)"),
        ("append", "追加一条事务记录(只创建新文件，绝不改写旧记录)"),
    )
    tx_parsers = {}
    for name, help_text in tx_commands:
        tx_parsers[name] = tx_sub.add_parser(name, help=help_text)
    tx_scan = tx_parsers["scan"]
    tx_scan.add_argument("--json", action="store_true", help="输出 JSON")

    tx_append = tx_parsers["append"]
    tx_append.add_argument("transaction_id", help="事务标识 {YYYY-MM-DD}-{name}")
    tx_append.add_argument("--direction", required=True, help="in=外部输入，out=系统输出")
    tx_append.add_argument("--kind", required=True, help="in: request/feedback/withdraw；out: reply/need-info/dispatch/continue/close")
    tx_append.add_argument("--reply-to", default=None, help="所回复记录的 id(文件名去掉 .md)")
    tx_append.add_argument("--refs", default=None, help="引用制品路径，逗号分隔")
    tx_append.add_argument("--tasks", default=None, help="派发/继续的任务引用 task/{transaction-id}/T-{名称}.md，逗号分隔")
    tx_append.add_argument("--outcome", default=None, help="out/close 的结果")
    tx_append.add_argument("--text", default=None, help="记录正文；省略时从标准输入读取")
    tx_append.add_argument("--at", default=None, help="记录时间(带时区 ISO-8601)；省略取当前时间")

    return parser


def _configure_stdio() -> None:
    """把 stdout/stderr 切到 UTF-8,避免控制台编码把脚本打崩。

    Windows 控制台默认 GBK,打印 `✓` / `✗` 会抛 `UnicodeEncodeError` ——
    契约 INV-7 要求退出码只有 0/1/2,脚本不能因为控制台编码而崩。
    没有 `reconfigure` 的流(被替换过的 stdout)静默跳过。
    """
    for name in ("stdout", "stderr"):
        stream = getattr(sys, name, None)
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            reconfigure(encoding="utf-8", errors="replace")
        except (ValueError, OSError):  # pragma: no cover - 极端流实现
            continue


def main(argv: list[str] | None = None) -> int:
    _configure_stdio()
    parser = build_parser()
    args = parser.parse_args(argv)
    root = find_repo_root()
    if args.command == "task":
        handler = {
            "scan": commands.cmd_task_scan,
            "list": commands.cmd_task_list,
            "brief": commands.cmd_task_brief,
            "verify": commands.cmd_task_verify,
            "claim": commands.cmd_task_event,
            "submit": commands.cmd_task_event,
            "accept": commands.cmd_task_event,
            "reject": commands.cmd_task_event,
            "abandon": commands.cmd_task_event,
            "drop": commands.cmd_task_event,
            "block": commands.cmd_task_event,
            "unblock": commands.cmd_task_event,
        }[args.task_command]
    elif args.command == "transaction":
        handler = {
            "scan": commands.cmd_transaction_scan,
            "append": commands.cmd_transaction_append,
        }[args.transaction_command]
    else:
        handler = {
            "scan": commands.cmd_scan,
            "criteria": commands.cmd_criteria,
            "gate": commands.cmd_gate,
            "advance": commands.cmd_advance,
            "queue": commands.cmd_queue,
            "verify": commands.cmd_verify,
        }[args.command]
    try:
        return handler(root, args)
    except UsageError as exc:
        print(f"✗ 用法错误: {exc}", file=sys.stderr)
        return EXIT_USAGE
    except FileNotFoundError as exc:
        print(f"✗ 内部错误(文件缺失): {exc}", file=sys.stderr)
        return EXIT_USAGE
    except OSError as exc:
        print(f"✗ 内部错误: {exc}", file=sys.stderr)
        return EXIT_USAGE


if __name__ == "__main__":
    sys.exit(main())

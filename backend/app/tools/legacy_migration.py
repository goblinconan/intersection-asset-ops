"""旧数据迁移命令行：执行迁移、输出逐表核对报告。

用法（在 backend 目录执行）：
  uv run python -m app.tools.legacy_migration verify --report ../reports/legacy-verify.json
  uv run python -m app.tools.legacy_migration apply  --report ../reports/legacy-verify.json

- verify：只读核对，不修改数据；存在缺失项时退出码为 1；
- apply：先执行 app.services.migrations.legacy_ipam 的幂等迁移，再核对。
"""

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from sqlalchemy import text

from app.core.logging import setup_logging
from app.db import engine
from app.services.migrations.legacy_ipam import migrate_legacy_ipam
from app.services.migrations.legacy_verify import verify_legacy_migration

DEFAULT_REPORT = Path("../reports/legacy-verify.json")


def _print_report(report: dict[str, Any]) -> None:
    print(f"{'检查项':<22}{'旧库':>8}{'已迁移':>8}{'缺失':>8}  结果")
    for item in report["checks"]:
        print(
            f"{item['label']:<22}{item['legacy_rows']:>8}{item['migrated_rows']:>8}"
            f"{item['missing_rows']:>8}  {item['status']}"
        )
    totals = report["totals"]
    print(
        f"合计 {totals['checks']} 项：通过 {totals['passed']}，失败 {totals['failed']}，"
        f"跳过 {totals['skipped']}；总体 {'通过' if report['ok'] else '未通过'}"
    )


def _write_report(report: dict[str, Any], path: Path) -> Path:
    target = path if path.is_absolute() else (Path.cwd() / path)
    target = target.resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return target


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="旧 IPAM 数据迁移与核对")
    parser.add_argument("command", choices=["verify", "apply"], help="verify=只读核对，apply=执行迁移后核对")
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT, help="JSON 报告输出路径")
    args = parser.parse_args(argv)

    setup_logging()

    with engine.begin() as connection:
        if args.command == "apply":
            # 会话级锁避免并发迁移；语句本身幂等，可重复执行
            connection.execute(text("SELECT pg_advisory_xact_lock(hashtext('iao:legacy-migration'))"))
            counts = migrate_legacy_ipam(connection)
            print("迁移写入行数：", json.dumps(counts, ensure_ascii=False))
        report = verify_legacy_migration(connection)

    path = _write_report(report, args.report)
    _print_report(report)
    print(f"报告已写入：{path}")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())

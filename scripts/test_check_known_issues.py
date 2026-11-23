#!/usr/bin/env python3
"""Self-tests for the workspace issue-ledger validator."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

WORKSPACE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WORKSPACE))

from scripts.check_known_issues import (  # noqa: E402
    closure_record_valid,
    evidence_owners,
    validate_issue_ledger,
)

LEDGER = WORKSPACE / "docs" / "known-issues.md"
PLAN = WORKSPACE / "docs" / "plans" / "2026-10-17-platform-architecture-hardening-plan.md"


class KnownIssuesLedgerTests(unittest.TestCase):
    def test_ledger_matches_plan(self) -> None:
        errors = validate_issue_ledger(
            LEDGER.read_text(encoding="utf-8"),
            PLAN.read_text(encoding="utf-8"),
        )
        self.assertEqual(errors, [])

    def test_closed_issue_requires_real_evidence(self) -> None:
        text = (
            "### [x] SEC-99 · demo\n\n"
            "- 严重级别: P0\n"
            "- 架构根因: ARC-01\n"
            "- 计划任务: T1.1\n"
            "- 关闭记录: 待修复\n"
        )
        errors = validate_issue_ledger(text)
        self.assertTrue(any("缺少验收证据" in error for error in errors))

    def test_placeholder_regression_is_not_closure(self) -> None:
        record = "2026-10-18 · Evidence: pytest -q -> 12 passed · Regression: not run"
        self.assertFalse(closure_record_valid(f"- 关闭记录: {record}"))

    def test_in_progress_record_is_not_closure(self) -> None:
        record = (
            "2026-10-18 · Evidence: pytest tests/test_route_security.py -q -> 12 passed；"
            "当前状态: 进行中，待 NAS 复验 · Regression: uv run pytest tests/ -q -> 863 passed"
        )
        self.assertFalse(closure_record_valid(f"- 关闭记录: {record}"))

    def test_valid_closure_record_passes(self) -> None:
        record = (
            "2026-10-18 · Evidence: pytest tests/test_route_security.py -q -> 12 passed · "
            "Regression: uv run pytest tests/ -q -> 863 passed"
        )
        self.assertTrue(closure_record_valid(f"- 关闭记录: {record}"))

    def test_duplicate_ids_are_rejected(self) -> None:
        text = (
            "### [ ] SEC-99 · first\n\n"
            "- 严重级别: P0\n"
            "- 架构根因: ARC-01\n"
            "- 计划任务: T1.1\n"
            "- 关闭记录: 待修复\n\n"
            "### [ ] SEC-99 · second\n\n"
            "- 严重级别: P0\n"
            "- 架构根因: ARC-01\n"
            "- 计划任务: T1.1\n"
            "- 关闭记录: 待修复\n"
        )
        errors = validate_issue_ledger(text)
        self.assertTrue(any("重复 ID" in error for error in errors))

    def test_evidence_tags_must_bind_to_the_same_issue(self) -> None:
        record = (
            "2026-10-18 · Evidence: [evidence:SEC-98] pytest -q -> 12 passed · "
            "Regression: uv run pytest tests/ -q -> 863 passed"
        )
        self.assertFalse(closure_record_valid(f"- 关闭记录: {record}") is False)
        self.assertEqual(evidence_owners(f"- 关闭记录: {record}"), {"SEC-98"})


if __name__ == "__main__":
    unittest.main()

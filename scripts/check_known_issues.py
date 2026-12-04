#!/usr/bin/env python3
"""Validate the issue ledger, architecture root causes, and plan references.

Architecture roots may close once their structural mechanism has evidence;
child issues remain independently tracked until each one passes its own
acceptance criteria.
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path

HEADING = re.compile(r"^### \[([ x])\] ([A-Z]+-\d+) · (.+)$", re.M)
BARE_ARC = re.compile(r"^### (ARC-\d+) · ", re.M)
PLAN_TASK = re.compile(r"^### Task (\d+\.\d+)：(.+)$", re.M)
PLAN_TASK_REF = re.compile(r"T(\d+\.\d+)")
REQUIRED_ISSUE_FIELDS = ("严重级别", "架构根因", "计划任务", "关闭记录")
REQUIRED_ARC_FIELDS = ("子问题", "关闭记录")
ISSUE_ID = re.compile(r"(?:SEC|EXEC|SYNC|CRAWL|CFG|DATA|OBS|UI|OPS|MCP|API)-\d+")
CLOSURE_DATE = re.compile(r"\b20\d{2}-\d{2}-\d{2}\b")
UNVERIFIED = re.compile(
    r"not run|未验证|未执行|待修复|待复验|待真实|进行中|尚未|TODO|TBD", re.I
)
EVIDENCE_TAG = re.compile(r"\[evidence:([A-Z]+-\d+)\]")


def field(body: str, name: str) -> str:
    prefixes = (f"- {name}:", f"- {name}：")
    for line in body.splitlines():
        for prefix in prefixes:
            if line.startswith(prefix):
                return line[len(prefix):].strip()
    return ""


def entries(text: str) -> dict[str, tuple[bool, str]]:
    matches = list(HEADING.finditer(text))
    result: dict[str, tuple[bool, str]] = {}
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        result[match.group(2)] = (match.group(1) == "x", text[match.end():end])
    return result


def duplicate_ids(text: str) -> list[str]:
    seen: set[str] = set()
    duplicates: list[str] = []
    for match in HEADING.finditer(text):
        issue_id = match.group(2)
        if issue_id in seen and issue_id not in duplicates:
            duplicates.append(issue_id)
        seen.add(issue_id)
    return duplicates


def ids(value: str, prefix: str) -> list[str]:
    return re.findall(rf"{prefix}-\d+", value)


def closure_record_valid(body: str) -> bool:
    record = field(body, "关闭记录")
    return (
        "待修复" not in record
        and len(record) >= 30
        and CLOSURE_DATE.search(record) is not None
        and "Evidence:" in record
        and "Regression:" in record
        and UNVERIFIED.search(record) is None
    )


def evidence_owners(body: str) -> set[str]:
    """Issue IDs explicitly bound to this closure record.

    Missing tags are still accepted for historical rows, but when tags are
    present they must include the row's own ID and may not point at an
    unrelated issue.
    """
    return set(EVIDENCE_TAG.findall(field(body, "关闭记录")))


def closure_record_claims(body: str) -> str:
    """Return the verification claim without date and regression noise.

    Reusing the same sentence for several issues is a common way to mark two
    things done with one piece of evidence.  Exact duplicate claims are
    therefore rejected separately by the ledger validator.
    """
    record = field(body, "关闭记录")
    evidence = record.split("Evidence:", 1)[-1].split("Regression:", 1)[0]
    return re.sub(r"\s+", " ", evidence).strip()


def validate_issue_ledger(text: str, plan_text: str | None = None) -> list[str]:
    errors: list[str] = []
    duplicates = duplicate_ids(text)
    for issue_id in duplicates:
        errors.append(f"重复 ID: {issue_id}")
    parsed = entries(text)
    issues = {key: value for key, value in parsed.items() if not key.startswith("ARC-")}
    arcs = {key: value for key, value in parsed.items() if key.startswith("ARC-")}

    for bare in BARE_ARC.finditer(text):
        errors.append(f"{bare.group(1)} 标题缺少复选框状态")

    if not issues:
        return ["未找到任何问题条目"]
    if not arcs:
        errors.append("未找到任何架构根因条目")

    claims: dict[str, list[str]] = {}

    for issue_id, (checked, body) in issues.items():
        for name in REQUIRED_ISSUE_FIELDS:
            if not field(body, name):
                errors.append(f"{issue_id} 缺少字段: {name}")

        severity = field(body, "严重级别")
        if severity and not re.fullmatch(r"P[0-3]", severity):
            errors.append(f"{issue_id} 非法严重级别: {severity}")

        roots = ids(field(body, "架构根因"), "ARC")
        if not roots:
            errors.append(f"{issue_id} 没有关联任何架构根因")
        for arc_id in roots:
            if arc_id not in arcs:
                errors.append(f"{issue_id} 引用了未知架构根因: {arc_id}")
            elif checked and not arcs[arc_id][0]:
                errors.append(f"{issue_id} 已勾选但架构根因 {arc_id} 仍未关闭")

        if checked and not closure_record_valid(body):
            errors.append(f"{issue_id} 已勾选但缺少验收证据")
        owners = evidence_owners(body)
        if owners:
            if issue_id not in owners:
                errors.append(f"{issue_id} 的证据绑定没有包含自身 ID")
            unknown = sorted(owner for owner in owners if owner not in parsed)
            if unknown:
                errors.append(f"{issue_id} 的证据绑定了未知问题: {', '.join(unknown)}")
        if checked:
            claim = closure_record_claims(body)
            if len(claim) >= 80:
                claims.setdefault(claim, []).append(issue_id)

    for claim, owners in claims.items():
        if len(owners) > 1:
            errors.append(f"关闭证据被复用: {', '.join(owners)}")

    for arc_id, (checked, body) in arcs.items():
        for name in REQUIRED_ARC_FIELDS:
            if not field(body, name):
                errors.append(f"{arc_id} 缺少字段: {name}")

        listed = ISSUE_ID.findall(field(body, "子问题"))
        duplicates = sorted({item for item in listed if listed.count(item) > 1})
        if duplicates:
            errors.append(f"{arc_id} 子问题列表重复: {', '.join(duplicates)}")

        children = {
            issue_id for issue_id, (_, issue_body) in issues.items()
            if arc_id in ids(field(issue_body, "架构根因"), "ARC")
        }
        for child in listed:
            if child not in issues:
                errors.append(f"{arc_id} 引用了未知子问题: {child}")
            elif child not in children:
                errors.append(f"{arc_id} 列出了 {child}，但该问题未回指此根因")
        for missing in sorted(children - set(listed)):
            errors.append(f"{arc_id} 漏列子问题: {missing}")

        if checked:
            if not closure_record_valid(body):
                errors.append(f"{arc_id} 已勾选但缺少结构性验收证据")
            if not any(field(body, name) for name in ("结构性验证", "架构级证据")):
                errors.append(f"{arc_id} 已勾选但缺少结构性验证字段")

    if plan_text is not None:
        task_matches = list(PLAN_TASK.finditer(plan_text))
        tasks = {match.group(1) for match in task_matches}
        task_targets: dict[str, set[str]] = {}
        infrastructure_tasks: set[str] = set()
        for index, match in enumerate(task_matches):
            end = task_matches[index + 1].start() if index + 1 < len(task_matches) else len(plan_text)
            body = plan_text[match.end():end]
            target_line = next((line for line in body.splitlines() if line.startswith("**Targets:**")), "")
            task_targets[match.group(1)] = set(ISSUE_ID.findall(target_line))
            if "无直接问题 ID" in target_line:
                infrastructure_tasks.add(match.group(1))

        for issue_id, (_, body) in issues.items():
            references = set(PLAN_TASK_REF.findall(field(body, "计划任务")))
            if not references:
                errors.append(f"{issue_id} 缺少有效计划任务引用")
            for task in sorted(references - tasks):
                errors.append(f"{issue_id} 引用了不存在的计划任务: T{task}")
            if issue_id not in plan_text:
                errors.append(f"{issue_id} 未在实施计划中映射")
            for task in sorted(references & tasks):
                if issue_id not in task_targets[task]:
                    errors.append(f"T{task} 的计划任务未在 Targets 中覆盖 {issue_id}")

        for task, targets in task_targets.items():
            if task not in infrastructure_tasks and not targets:
                errors.append(f"T{task} 没有 Target，也未标注为基础任务")
            for target in sorted(targets - set(issues)):
                errors.append(f"T{task} 的 Targets 引用了未知问题: {target}")

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ledger", nargs="?", default="docs/known-issues.md")
    parser.add_argument("--plan", help="implementation plan whose Task IDs must exist")
    args = parser.parse_args()

    ledger_path = Path(args.ledger)
    if not ledger_path.is_file():
        print(f"missing ledger: {ledger_path}")
        return 1

    plan_text = None
    if args.plan:
        plan_path = Path(args.plan)
        if not plan_path.is_file():
            print(f"missing plan: {plan_path}")
            return 1
        plan_text = plan_path.read_text(encoding="utf-8")

    errors = validate_issue_ledger(ledger_path.read_text(encoding="utf-8"), plan_text)
    if errors:
        for error in errors:
            print(error)
        return 1
    print(f"known-issues ledger OK: {ledger_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

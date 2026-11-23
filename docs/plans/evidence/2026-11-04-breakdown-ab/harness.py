"""新旧拆解逻辑 A/B（v2）：同素材、同模型、同网关，只换提示词构建与信号输入。

评分只用量表上能核对的东西：
1. 引用可核对：报告里引号内的原话，逐字 / 近似（ASR 错字）/ 查无此句，三档分开报
2. 时间点有效性：报告给的秒数是否落在片长内
3. 结构覆盖：structure 的区间是否覆盖全片，有无大空洞
4. 判据命中（新逻辑独有）：hook_matches 是否给出 criterion + 可在转录/画面核对的 evidence
5. 候选片段引用（新逻辑独有）：系统测得的窗口有没有真的被报告用上

不评「写得像不像爆款」——那需要人读，脚本不假装能算。
"""
import asyncio
import difflib
import json
import os
import re
import sys
import time

sys.path.insert(0, '/tmp/ab')
import old_breakdown as old_bd
from sqlalchemy import select

from app.db import SessionLocal
from app.models import ContentItem, MediaAsset, StorageRoot, Transcript, VideoUnderstanding
from app.modules import breakdown as new_bd
from app.modules import video_signals
from app.core.breakdown_settings import resolve_breakdown_settings_from_rows
from app.services.breakdown_service import _assemble_payload, _evidence_class
from app.services.model_access_service import ModelAccessService

# JSON 的键名不是内容，不能算进「术语/引用」的分母。
SCHEMA_KEYS = {
    "verdict", "score", "hook", "first_line", "first_frame", "hook_type", "why",
    "structure", "segment", "role", "summary", "pacing", "pattern_interrupts",
    "re_engagement_points", "emotion_curve", "script", "reusable_phrases",
    "money_lines", "psych_triggers", "cta", "type", "placement",
    "comment_insights", "top_themes", "controversies", "questions",
    "blueprint", "replication_tips", "hook_matches", "criterion", "evidence",
    "candidates", "signals", "loud", "motion", "cut", "drivers", "start", "end",
}
CJK = re.compile(r"[一-鿿]")


def norm(s: str) -> str:
    return re.sub(r"[\s，。、！？,.!?「」“”\"'（）()；;：:…—\-~·]+", "", s)


def parse_segments(spec: str) -> list[tuple[float, float]]:
    """'0-4s' / '33-38s' / '0-3秒' -> [(0,4)]"""
    out = []
    for a, b in re.findall(r"(\d+(?:\.\d+)?)\s*[-~至]\s*(\d+(?:\.\d+)?)", str(spec)):
        out.append((float(a), float(b)))
    return out


def all_times_text(data: dict) -> list[float]:
    """报告里所有显式给出的秒数（structure.segment + pattern_interrupts 开头）。"""
    vals: list[float] = []
    for seg in data.get("structure") or []:
        if isinstance(seg, dict):
            for a, b in parse_segments(seg.get("segment")):
                vals += [a, b]
    for line in (data.get("pacing") or {}).get("pattern_interrupts") or []:
        m = re.match(r"\s*(\d+(?:\.\d+)?)\s*s", str(line))
        if m:
            vals.append(float(m.group(1)))
    return vals


def verify_quotes(blob: str, transcript_norm: str) -> dict:
    quotes = re.findall(r"[「“]([^」”]{4,90})[」”]", blob)
    exact, fuzzy, missing = [], [], []
    for q in quotes:
        qn = norm(q)
        if not qn:
            continue
        if qn in transcript_norm:
            exact.append(q)
            continue
        # ASR 错字容忍：找转录里最像的窗口，相似度 >= 0.82 才算「近似可核对」
        best = 0.0
        step = max(1, len(qn) // 4)
        for i in range(0, max(1, len(transcript_norm) - len(qn) + 1), step):
            r = difflib.SequenceMatcher(None, qn, transcript_norm[i:i + len(qn)]).ratio()
            if r > best:
                best = r
                if best >= 0.95:
                    break
        (fuzzy if best >= 0.82 else missing).append((q, round(best, 2)))
    return {"total": len(quotes), "exact": exact, "fuzzy": fuzzy, "missing": missing}


def coverage(data: dict, duration: float) -> dict:
    spans = []
    for seg in data.get("structure") or []:
        if isinstance(seg, dict):
            spans += parse_segments(seg.get("segment"))
    if not spans or not duration:
        return {"covered": 0.0, "gaps": []}
    spans.sort()
    merged = [list(spans[0])]
    for a, b in spans[1:]:
        if a <= merged[-1][1] + 0.01:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    covered = sum(b - a for a, b in merged) / duration
    gaps = []
    prev = 0.0
    for a, b in merged:
        if a - prev > 3:
            gaps.append((round(prev, 1), round(a, 1)))
        prev = max(prev, b)
    if duration - prev > 3:
        gaps.append((round(prev, 1), round(duration, 1)))
    return {"covered": round(covered, 3), "gaps": gaps}


def score(data, *, transcript, transcript_norm, duration, moments):
    d = data if isinstance(data, dict) else {}
    blob = json.dumps(d, ensure_ascii=False)
    if duration:
        times = all_times_text(d)
        oob = [t for t in times if t > duration + 2]
    else:
        times, oob = [], []
    q = verify_quotes(blob, transcript_norm)
    cov = coverage(d, duration)

    hm = d.get("hook_matches") if isinstance(d.get("hook_matches"), list) else []
    hm_ok = 0
    for h in hm:
        if not isinstance(h, dict):
            continue
        ev = str(h.get("evidence") or "")
        if not ev or not h.get("criterion"):
            continue
        ev_norm = norm(ev)
        # 证据里的引文能对上，或证据里提到的时间落在片长内，都算可核对
        quoted = verify_quotes(ev, transcript_norm)
        has_quote_ok = bool(quoted["exact"] or quoted["fuzzy"]) or not quoted["total"]
        ev_times = [t for t in re.findall(r"(\d+(?:\.\d+)?)\s*(?:s|秒)", ev)]
        time_ok = any(float(t) <= duration + 2 for t in ev_times) if ev_times and duration else True
        if ev_norm and has_quote_ok and time_ok:
            hm_ok += 1

    # 候选片段是否被报告用上：报告里的时间点落在某个系统测得窗口内
    used = 0
    for m in moments or []:
        try:
            s0, e0 = float(m["start"]), float(m["end"])
        except (KeyError, TypeError, ValueError):
            continue
        if any(s0 - 2 <= t <= e0 + 2 for t in times):
            used += 1

    return {
        "duration": duration,
        "quotes_total": q["total"],
        "quotes_exact": len(q["exact"]),
        "quotes_fuzzy": len(q["fuzzy"]),
        "quotes_missing": len(q["missing"]),
        "quote_ok_pct": round(100 * (len(q["exact"]) + len(q["fuzzy"])) / max(q["total"], 1), 1),
        "missing_samples": [x[0][:50] for x in q["missing"]][:5],
        "times_given": len(times),
        "times_out_of_range": len(oob),
        "coverage_pct": round(100 * cov["covered"], 1),
        "coverage_gaps": cov["gaps"],
        "hook_matches": len(hm),
        "hook_matches_checkable": hm_ok,
        "windows_given": len(moments or []),
        # 注意：old 版根本没收到窗口，这个数对它只是「报告时间点碰巧落在测量窗口内」的比例，
        # 用来判断「喂窗口」是否真的改变了输出，而不是给 old 记分。
        "windows_hit": used,
        "structure_segments": len(d.get("structure") or []),
        "json_ok": bool(d.get("verdict")),
    }


def load(db, asset_id: int):
    asset = db.get(MediaAsset, asset_id)
    content = db.get(ContentItem, asset.content_id)
    root = db.get(StorageRoot, asset.storage_root_id) if asset.storage_root_id else None
    path = os.path.join(root.path, asset.relative_path, asset.video_file) if root else ""
    duration = float(content.duration_sec or 0)
    return asset, content, path, duration


MOMENT_WINDOW = float(os.environ.get("MOMENT_WINDOW", "30"))


def fresh_moments(path: str, duration: float, evidence: str):
    """现场用修好的代码重算信号与候选片段——库里存量可能是 CFG-29 修复前的脏数据。"""
    if not path or not os.path.exists(path):
        return [], None
    sig = video_signals.collect_signals(path, duration=duration)
    dur = duration or sig.duration
    return video_signals.fuse_moments(
        sig, evidence_class=evidence, window=MOMENT_WINDOW, limit=8
    ), sig


async def run_one(db, asset_id, which, moments_override, temperature=None):
    asset, content, path, duration = load(db, asset_id)
    settings = resolve_breakdown_settings_from_rows({})
    payload = _assemble_payload(
        db, content, asset, settings["prompt"], transcript_limit=24000,
        s_criteria=settings["hook_criteria"],
    )
    payload["moments"] = moments_override
    if which == "old":
        payload.pop("evidence_class", None)
        payload["hook_criteria"] = None
        payload["moments"] = []
        system, user = old_bd.build_breakdown_prompt(payload)
    elif which == "new":
        system, user = new_bd.build_breakdown_prompt(payload)
    elif which == "new_nomoments":  # 消融：有判据+证据类别，但不给候选片段
        payload["moments"] = []
        system, user = new_bd.build_breakdown_prompt(payload)
    elif which == "old_moments":  # 消融：旧提示词 + 候选片段，隔离「片段」的独立贡献
        payload.pop("evidence_class", None)
        payload["hook_criteria"] = None
        system, user = old_bd.build_breakdown_prompt(payload)
        user = old_bd._append_moments(user, moments_override)
    else:
        raise ValueError(which)

    gateway = ModelAccessService()

    async def call_model(*, request, parse_result, **kw):
        if temperature is not None:
            request = {**request, "temperature": temperature}
        return await gateway.call_with_fallback(
            db, work_type="text_analysis", operation="ab_breakdown",
            request=request, parse_result=parse_result, asset_id=asset_id,
        )

    t0 = time.time()
    res = await new_bd.run_llm(system, user, call_model=call_model, timeout=600)
    return {
        "variant": which, "elapsed_s": round(time.time() - t0, 1),
        "system_chars": len(system), "user_chars": len(user),
        "model": res.get("model"), "usage": res.get("usage"),
        "format_repair": bool(res.get("format_repair")), "data": res.get("data"),
    }


async def main():
    variants = os.environ.get("VARIANTS", "old,new").split(",")
    repeats = int(os.environ.get("REPEATS", "1"))
    temperature = os.environ.get("TEMPERATURE")
    temperature = float(temperature) if temperature not in (None, "") else None
    asset_ids = [int(x) for x in sys.argv[1:]] or [54, 79, 53, 80, 81, 83]
    out = []
    with SessionLocal() as db:
        for aid in asset_ids:
            asset, content, path, duration = load(db, aid)
            tr = db.scalar(select(Transcript).where(Transcript.asset_id == aid))
            tr_text = tr.full_text if tr else ""
            tr_norm = norm(tr_text)
            ev = _evidence_class(db, aid)
            moments, sig = fresh_moments(path, duration, ev)
            row = {
                "asset_id": aid, "title": (content.title or "")[:40], "duration_sec": duration,
                "evidence_class": ev, "transcript_chars": len(tr_text),
                "moments": moments, "runs": [],
            }
            print(f"### asset {aid} dur={duration} ev={ev} moments={len(moments)}")
            for m in moments or []:
                print("    moment", m)
            for which in variants:
                for rep in range(repeats):
                    r = await run_one(db, aid, which, moments, temperature)
                    r["rep"] = rep
                    r["score"] = score(
                        r["data"], transcript=tr_text, transcript_norm=tr_norm,
                        duration=duration, moments=moments,
                    )
                    row["runs"].append(r)
                    sc = r["score"]
                    print(f"  [{which}#{rep}] {r['elapsed_s']}s qok={sc['quote_ok_pct']}% "
                          f"(ex{sc['quotes_exact']}/fz{sc['quotes_fuzzy']}/mi{sc['quotes_missing']}) "
                          f"t_oob={sc['times_out_of_range']} cov={sc['coverage_pct']}% "
                          f"seg={sc['structure_segments']} hm={sc['hook_matches_checkable']}/{sc['hook_matches']}")
            out.append(row)
    json.dump(out, open("/tmp/ab/ab2_result.json", "w"), ensure_ascii=False, indent=2)
    print("saved /tmp/ab/ab2_result.json")


asyncio.run(main())

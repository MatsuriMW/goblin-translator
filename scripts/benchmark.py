#!/usr/bin/env python3
"""Two-layer benchmark runner for articulate (retrieval + E2E scoring)."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
LEXICON_SCRIPT = SKILL_ROOT / "scripts" / "lexicon.py"
EVALS_DIR = SKILL_ROOT / "evals"
DEFAULT_RETRIEVAL_CASES = EVALS_DIR / "retrieval_cases.json"
DEFAULT_E2E_CASES = EVALS_DIR / "e2e_cases.json"

HIT_LINE_RE = re.compile(r"^(?:\[[^\]]+\])?\[([a-z0-9-]+\.md):L\d+\]")
TEST_META_RE = re.compile(r"\[TEST_META\].*$", re.DOTALL)
BILINGUAL_TERM_RE = re.compile(
    r"[\u4e00-\u9fffA-Za-z0-9/\-]{2,20}\s*[（(][A-Za-z][A-Za-z0-9\s/\-&.,'+:]{2,45}[)）]"
)
NUMBERED_ITEM_RE = re.compile(r"(?m)^\s*(?:[-*]\s*)?\*{0,2}[1-4][.、)\s]")
CODE_BLOCK_RE = re.compile(r"```[\s\S]*?```")
BANNED_BUZZWORDS = (
    "赋能",
    "抓手",
    "闭环",
    "颗粒度",
    "生态化反",
    "组合拳",
    "链路拉通",
)
NEG_CONTEXT_RE = re.compile(r"(?:禁用|严禁|不用|去掉|不要|零出现|不含|避免|剔除|杜绝).{0,18}$")
CONTRAST_MARKERS = ("区别", "区分", "不同于", "而不是", "锚点", "差异", "相反", "—", "vs", "VS")


def write_json(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
        fh.write("\n")


def run_lexicon_search(query: str) -> list[str]:
    proc = subprocess.run(
        [sys.executable, str(LEXICON_SCRIPT), "search", query],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"lexicon.py search failed for {query!r}: {proc.stderr.strip()}")
    domains: list[str] = []
    for line in proc.stdout.splitlines():
        match = HIT_LINE_RE.match(line.strip())
        if match:
            domains.append(match.group(1))
    return domains


def unique_preserve_order(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out


def cmd_retrieval(cases_path: Path, save_path: Path | None) -> int:
    cases = json.loads(cases_path.read_text(encoding="utf-8"))
    results = []
    pos_total = 0
    pos_hit = 0
    expected_domains_total = 0
    expected_domains_matched = 0
    cross_total = 0
    cross_complete = 0
    neg_total = 0
    neg_fp = 0

    for case in cases:
        hit_domains_all = run_lexicon_search(case["query"])
        top5_domains = unique_preserve_order(hit_domains_all[:5])
        expected = case["expected_domains"]
        is_neg = bool(case.get("negative"))
        is_cross = bool(case.get("cross_domain"))

        if is_neg:
            neg_total += 1
            passed = len(hit_domains_all) == 0
            if not passed:
                neg_fp += 1
            matched = []
            missing = []
        else:
            pos_total += 1
            matched = [d for d in expected if d in top5_domains]
            missing = [d for d in expected if d not in top5_domains]
            expected_domains_total += len(expected)
            expected_domains_matched += len(matched)
            if matched:
                pos_hit += 1
            if is_cross:
                cross_total += 1
                if not missing:
                    cross_complete += 1
            passed = len(missing) == 0

        status = "PASS" if passed else ("PARTIAL" if matched else "MISS")
        print(
            f"  [{status:7s}] {case['id']} {case['query']} -> top5={top5_domains}"
            + (f" (missing={missing})" if missing else "")
        )
        results.append(
            {
                "id": case["id"],
                "category": case["category"],
                "query": case["query"],
                "expected_domains": expected,
                "cross_domain": is_cross,
                "negative": is_neg,
                "top5_domains": top5_domains,
                "all_hit_count": len(hit_domains_all),
                "matched": matched,
                "missing": missing,
                "passed": passed,
            }
        )

    metrics = {
        "positive_cases": pos_total,
        "positive_hit_rate": round(pos_hit / pos_total, 4) if pos_total else 0.0,
        "domain_recall_at_5": (
            round(expected_domains_matched / expected_domains_total, 4)
            if expected_domains_total
            else 0.0
        ),
        "cross_domain_cases": cross_total,
        "cross_domain_complete_rate": (
            round(cross_complete / cross_total, 4) if cross_total else 0.0
        ),
        "negative_cases": neg_total,
        "negative_fp_rate": round(neg_fp / neg_total, 4) if neg_total else 0.0,
        "passed_cases": sum(1 for r in results if r["passed"]),
        "total_cases": len(results),
    }

    print("\nSummary:")
    print(f"  Passed cases:               {metrics['passed_cases']}/{metrics['total_cases']}")
    print(f"  positive_hit_rate:          {metrics['positive_hit_rate'] * 100:.1f}%")
    print(f"  domain_recall_at_5:         {metrics['domain_recall_at_5'] * 100:.1f}%")
    print(f"  cross_domain_complete_rate: {metrics['cross_domain_complete_rate'] * 100:.1f}%")
    print(f"  negative_fp_rate:           {metrics['negative_fp_rate'] * 100:.1f}%")

    if save_path:
        write_json(save_path, {"metrics": metrics, "results": results})
        print(f"Saved: {save_path}")
    return 0


def cmd_compare(v1_path: Path, v2_path: Path) -> int:
    v1 = json.loads(v1_path.read_text(encoding="utf-8"))
    v2 = json.loads(v2_path.read_text(encoding="utf-8"))
    m1 = v1["metrics"]
    m2 = v2["metrics"]

    print(f"Compare: {v1_path.name} -> {v2_path.name}")
    for key in (
        "positive_hit_rate",
        "domain_recall_at_5",
        "cross_domain_complete_rate",
        "negative_fp_rate",
    ):
        a = m1[key] * 100
        b = m2[key] * 100
        diff = b - a
        print(f"  {key:28s}: {a:5.1f}% -> {b:5.1f}% ({diff:+.1f} pp)")
    print(
        f"  {'passed_cases':28s}: {m1['passed_cases']:2d}/{m1['total_cases']}"
        f" -> {m2['passed_cases']:2d}/{m2['total_cases']}"
        f" ({m2['passed_cases'] - m1['passed_cases']:+d})"
    )

    r1_map = {r["id"]: r for r in v1["results"]}
    r2_map = {r["id"]: r for r in v2["results"]}
    improved = []
    regressed = []
    for cid, r2 in r2_map.items():
        r1 = r1_map.get(cid)
        if not r1:
            continue
        if not r1["passed"] and r2["passed"]:
            improved.append(f"{cid}({r2['query']})")
        elif r1["passed"] and not r2["passed"]:
            regressed.append(f"{cid}({r2['query']})")

    print(f"\nFlipped FAIL->PASS ({len(improved)}): {', '.join(improved) or '-'}")
    print(f"Flipped PASS->FAIL ({len(regressed)}): {', '.join(regressed) or '-'}")
    return 0


def detect_buzzwords(text: str) -> list[str]:
    found: list[str] = []
    for word in BANNED_BUZZWORDS:
        for match in re.finditer(re.escape(word), text):
            prefix = text[max(0, match.start() - 22) : match.start()]
            # Allow explicit negation such as "严禁使用「赋能」" or "不写赋能".
            if NEG_CONTEXT_RE.search(prefix) or (
                match.start() > 0
                and text[match.start() - 1] in "「“\"'`"
                and NEG_CONTEXT_RE.search(prefix[:-1])
            ):
                continue
            found.append(word)
            break
    return found


def has_disambig_question(text: str) -> bool:
    tail = text[-180:]
    patterns = (
        r"哪(?:一条|条|个|种|几条|类)",
        r"认领",
        r"你指的是",
        r"更贴近",
        r"告诉我.{0,12}(?:是|哪)",
        r"属于.{0,10}还是",
        r"如果你能说一下",
        r"可以告诉我",
        r"说一下.{0,12}具体是什么",
    )
    if any(re.search(p, tail) for p in patterns):
        return True
    return "？" in tail or "?" in tail


def has_ai_block(text: str) -> bool:
    if CODE_BLOCK_RE.search(text):
        return True
    markers = ("给 AI", "给AI", "AI 指令", "提示词约束", "可直接复制给", "Spec 版", "重构约束")
    return any(m in text for m in markers)


def score_case(case: dict, entry: dict) -> dict:
    raw = entry.get("response", "")
    clean = TEST_META_RE.sub("", raw).strip()
    chars = len(clean)
    files_read = entry.get("files_read") or []
    mode = case["mode"]
    max_chars = int(case["max_chars"])

    # 1. zero_buzzwords (20)
    buzzwords = detect_buzzwords(clean)
    buzz_score = 20 if not buzzwords else 0

    # 2. mode_compliance (25)
    mode_notes: list[str] = []
    numbered_count = len(NUMBERED_ITEM_RE.findall(clean))
    ai_block = has_ai_block(clean)
    asks_pick = has_disambig_question(clean)
    has_code_block = bool(CODE_BLOCK_RE.search(clean))
    has_human = any(
        m in clean for m in ("给人", "口语", "书面", "直接发", "可以这么说", "你可以说", "方案", "版本", "「")
    )

    if mode == "disambiguate":
        ok_opts = 2 <= numbered_count <= 6
        ok_ask = asks_pick
        ok_no_dump = not has_code_block
        if not ok_opts:
            mode_notes.append(f"numbered_opts={numbered_count}")
        if not ok_ask:
            mode_notes.append("missing_pick_question")
        if not ok_no_dump:
            mode_notes.append("dumped_code_block")
        mode_score = (10 if ok_opts else 0) + (10 if ok_ask else 0) + (5 if ok_no_dump else 0)
    elif mode == "dual_mode":
        ok_concept = numbered_count >= 1 or any(
            m in clean for m in ("核心概念", "拆解", "维度", "对应", "术语", "问题")
        )
        ok_human = has_human
        ok_ai = ai_block
        if not ok_concept:
            mode_notes.append("missing_concept")
        if not ok_human:
            mode_notes.append("missing_human")
        if not ok_ai:
            mode_notes.append("missing_ai_block")
        mode_score = (7 if ok_concept else 0) + (8 if ok_human else 0) + (10 if ok_ai else 0)
    elif mode == "human_only":
        ok_concept = any(m in clean for m in ("概念", "拆解", "到底咋回事", "本质", "虚假共识", "言行不一致", "边界"))
        ok_human = has_human
        ok_no_ai = not has_code_block
        if not ok_concept:
            mode_notes.append("missing_concept")
        if not ok_human:
            mode_notes.append("missing_human")
        if not ok_no_ai:
            mode_notes.append("unexpected_ai_code_block")
        mode_score = (8 if ok_concept else 0) + (10 if ok_human else 0) + (7 if ok_no_ai else 0)
    elif mode == "stop_fallback":
        ok_opts = numbered_count >= 2 or any(m in clean for m in ("方向一", "候选", "版本一", "方案 A", "方案A", "选项 1"))
        # Forbid ending with a follow-up disambiguation question.
        tail = clean[-160:]
        stalled = any(
            p in tail for p in ("你指的是哪", "先告诉我", "认领一下", "具体是哪一种", "你更想改哪")
        )
        if not ok_opts:
            mode_notes.append("missing_2_3_candidates")
        if stalled:
            mode_notes.append("stalled_with_disambig_question")
        mode_score = (15 if ok_opts else 0) + (10 if not stalled else 0)
    else:
        mode_score = 0
        mode_notes.append(f"unknown_mode={mode}")

    # 3. bilingual_term_precision (20)
    bilingual_hits = unique_preserve_order(
        [m.group(0).strip() for m in BILINGUAL_TERM_RE.finditer(clean)]
    )
    if len(bilingual_hits) >= 2:
        term_base = 12
    elif len(bilingual_hits) == 1:
        term_base = 6
    else:
        term_base = 0
    anchors = case.get("expected_anchors", [])
    lower_clean = clean.lower()
    anchor_hits: list[str] = []
    for anchor in anchors:
        if isinstance(anchor, list):
            hit = next((syn for syn in anchor if syn.lower() in lower_clean), None)
            if hit is not None:
                anchor_hits.append(hit)
        elif anchor.lower() in lower_clean:
            anchor_hits.append(anchor)
    anchor_pts = round(8 * (len(anchor_hits) / len(anchors))) if anchors else 8
    term_score = term_base + anchor_pts
    avoid_clause = (
        any(m in clean for m in ("禁用", "禁止", "严禁", "Avoid", "avoid", "不要"))
        if mode == "dual_mode"
        else None
    )

    # 4. anchor_contrast (10)
    contrast_hits = [m for m in CONTRAST_MARKERS if m in clean]
    contrast_score = 10 if len(contrast_hits) >= 2 else (6 if contrast_hits else 0)

    # 5. conciseness (15)
    under_length = chars < 80
    if under_length:
        concise_score = 0
    elif chars <= max_chars:
        concise_score = 15
    elif chars >= max_chars * 1.6:
        concise_score = 0
    else:
        ratio = (chars - max_chars) / (max_chars * 0.6)
        concise_score = max(0, round(15 * (1.0 - ratio)))

    # 6. progressive_disclosure (10, N/A if no files_read)
    if files_read:
        domain_files = [
            f
            for f in files_read
            if f.endswith(".md") and f not in ("SKILL.md", "personal-lexicon.md")
        ]
        total_files = len(unique_preserve_order(files_read))
        if 1 <= len(domain_files) <= 3 and total_files <= 5:
            pd_score: int | None = 10
        elif total_files <= 6:
            pd_score = 5
        else:
            pd_score = 0
    else:
        pd_score = None

    core_score = buzz_score + mode_score + term_score + contrast_score + concise_score
    full_score = core_score + pd_score if pd_score is not None else None

    return {
        "case_id": case["id"],
        "mode": mode,
        "chars": chars,
        "max_chars": max_chars,
        "buzzwords": buzzwords,
        "mode_ok": mode_score == 25,
        "mode_notes": mode_notes,
        "bilingual_terms_count": len(bilingual_hits),
        "anchor_hits": anchor_hits,
        "has_avoid_clause": avoid_clause,
        "under_length": under_length,
        "scores": {
            "zero_buzzwords": buzz_score,
            "mode_compliance": mode_score,
            "bilingual_term_precision": term_score,
            "anchor_contrast": contrast_score,
            "conciseness": concise_score,
            "progressive_disclosure": pd_score,
        },
        "core_score_90": core_score,
        "full_score_100": full_score,
    }


def cmd_score_e2e(cases_path: Path, run_paths: list[Path], save_path: Path | None) -> int:
    case_map = {c["id"]: c for c in json.loads(cases_path.read_text(encoding="utf-8"))}
    report_arms = []

    print(
        f"{'Arm':20s} {'Case':4s} {'Core/90':>7s} {'Full':>6s} {'Chars':>6s} "
        f"{'Buzz':>5s} {'Mode':>5s} {'Terms':>5s} {'Conc':>5s}  Notes"
    )
    print("-" * 92)

    for run_path in run_paths:
        data = json.loads(run_path.read_text(encoding="utf-8"))
        arm = data["arm"]
        case_results = []
        for cid, entry in sorted(data["cases"].items()):
            case = case_map.get(cid)
            if not case:
                print(f"WARN: unknown case id {cid} in {run_path.name}", file=sys.stderr)
                continue
            scored = score_case(case, entry)
            case_results.append(scored)
            full_str = f"{scored['full_score_100']}/100" if scored["full_score_100"] is not None else "  N/A "
            notes = ",".join(scored["mode_notes"]) if scored["mode_notes"] else "-"
            if scored.get("has_avoid_clause") is False:
                notes = f"no_avoid {notes}".strip()
            elif scored.get("has_avoid_clause") is True:
                notes = f"avoid=ok {notes}".strip()
            if scored["buzzwords"]:
                notes = f"buzz={scored['buzzwords']} {notes}".strip()
            print(
                f"{arm:20s} {cid:4s} {scored['core_score_90']:>7d} {full_str:>6s} "
                f"{scored['chars']:>6d} {scored['scores']['zero_buzzwords']:>5d} "
                f"{scored['scores']['mode_compliance']:>5d} "
                f"{scored['scores']['bilingual_term_precision']:>5d} "
                f"{scored['scores']['conciseness']:>5d}  {notes}"
            )

        avg_core = (
            round(sum(r["core_score_90"] for r in case_results) / len(case_results), 1)
            if case_results
            else 0.0
        )
        full_vals = [r["full_score_100"] for r in case_results if r["full_score_100"] is not None]
        avg_full = round(sum(full_vals) / len(full_vals), 1) if full_vals else None
        avg_chars = (
            round(sum(r["chars"] for r in case_results) / len(case_results), 1)
            if case_results
            else 0.0
        )
        buzz_free_rate = (
            round(sum(1 for r in case_results if not r["buzzwords"]) / len(case_results), 4)
            if case_results
            else 0.0
        )
        mode_ok_rate = (
            round(sum(1 for r in case_results if r["mode_ok"]) / len(case_results), 4)
            if case_results
            else 0.0
        )
        report_arms.append(
            {
                "arm": arm,
                "source": run_path.name,
                "cases_count": len(case_results),
                "avg_core_90": avg_core,
                "avg_full_100": avg_full,
                "avg_chars": avg_chars,
                "buzz_free_rate": buzz_free_rate,
                "mode_ok_rate": mode_ok_rate,
                "results": case_results,
            }
        )

    print("\nArm Averages:")
    print(f"{'Arm':22s} {'N':>3s} {'AvgCore/90':>10s} {'AvgFull/100':>11s} {'AvgChars':>9s} {'BuzzFree':>9s} {'ModeOK':>8s}")
    for a in report_arms:
        af = f"{a['avg_full_100']:.1f}" if a["avg_full_100"] is not None else "N/A"
        print(
            f"{a['arm']:22s} {a['cases_count']:>3d} {a['avg_core_90']:>10.1f} {af:>11s} "
            f"{a['avg_chars']:>9.1f} {a['buzz_free_rate']*100:>8.1f}% {a['mode_ok_rate']*100:>7.1f}%"
        )

    if save_path:
        write_json(save_path, {"arms": report_arms})
        print(f"\nSaved: {save_path}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    p_ret = sub.add_parser("retrieval", help="Run retrieval benchmark against lexicon.py.")
    p_ret.add_argument("--cases", type=Path, default=DEFAULT_RETRIEVAL_CASES)
    p_ret.add_argument("--save", type=Path, default=None)

    p_cmp = sub.add_parser("compare", help="Compare two saved retrieval benchmark JSON files.")
    p_cmp.add_argument("v1", type=Path)
    p_cmp.add_argument("v2", type=Path)

    p_e2e = sub.add_parser("score-e2e", help="Score one or more E2E run JSON files.")
    p_e2e.add_argument("runs", nargs="+", type=Path)
    p_e2e.add_argument("--cases", type=Path, default=DEFAULT_E2E_CASES)
    p_e2e.add_argument("--save", type=Path, default=None)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "retrieval":
        return cmd_retrieval(args.cases, args.save)
    if args.command == "compare":
        return cmd_compare(args.v1, args.v2)
    if args.command == "score-e2e":
        return cmd_score_e2e(args.cases, args.runs, args.save)
    parser.error(f"Unknown command: {args.command}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())

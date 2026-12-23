#!/usr/bin/env python3
"""Two-layer benchmark runner for goblin-translator (retrieval + E2E scoring)."""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = SKILL_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from lexicon import BANNED_BUZZWORDS, SOFT_FLUFF_PHRASES  # noqa: E402

LEXICON_SCRIPT = SCRIPTS_DIR / "lexicon.py"
EVALS_DIR = SKILL_ROOT / "evals"
DEFAULT_RETRIEVAL_CASES = EVALS_DIR / "retrieval_cases.json"
DEFAULT_E2E_CASES = EVALS_DIR / "e2e_cases.json"

TEST_META_RE = re.compile(r"\[TEST_META\].*$", re.DOTALL)
AI_HEADING_RE = re.compile(
    r"(?m)^\s*(?:#{1,6}\s*)?\*{0,2}(?:\d+[.、]\s*)?(?:给\s*AI|AI\s*指令|可执行\s*Spec|Spec\s*版)"
)
BILINGUAL_TERM_RE = re.compile(
    r"[\u4e00-\u9fffA-Za-z0-9/\-]{2,20}\s*[（(][A-Za-z][A-Za-z0-9\s/\-&.,'+:]{2,45}[)）]"
)
NUMBERED_ITEM_RE = re.compile(r"(?m)^\s*(?:[-*]\s*)?\*{0,2}[1-4][.、)\s]")
CODE_BLOCK_RE = re.compile(r"```[\s\S]*?```")
NEG_CONTEXT_RE = re.compile(r"(?:禁用|严禁|禁止|不用|去掉|不要|零出现|不含|避免|剔除|杜绝|替代|删掉|而不是|别说|少说|禁).{0,22}$")
AVOID_LINE_RE = re.compile(
    r"(?im)(?:^|[\s\-*·`【(])(?:avoid|显式禁用|禁用项|反模式|禁用|严禁|禁止)(?:[:：\s]|项|使用|出现|写)"
)
VERIFY_SIGNAL_RE = re.compile(
    r"(?:验收|验证|实测|实跑|对比|截图|录屏|指标|阈值|退出码|回放|回归|baseline|基线|benchmark|\d+\s*ms|\d+\s*%)",
    re.IGNORECASE,
)
CONTRAST_MARKERS = ("区别", "区分", "不同于", "而不是", "锚点", "差异", "相反", "—", "vs", "VS", "看到")


def write_json(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
        fh.write("\n")


def run_lexicon_search(query: str) -> dict:
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
    proc = subprocess.run(
        [sys.executable, str(LEXICON_SCRIPT), "search", query, "--envelope"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"lexicon.py search failed for {query!r}: {proc.stderr.strip()}")
    return json.loads(proc.stdout)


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
    verb_total = 0
    verb_hit = 0

    for case in cases:
        env = run_lexicon_search(case["query"])
        hit_domains_all = [h["file"] for h in env["hits"]]
        hit_verbs = [v["verb"] for v in env["matched_verbs"]]
        top5_domains = unique_preserve_order(hit_domains_all[:5])
        expected = case.get("expected_domains", [])
        expected_verbs = case.get("expected_verbs", [])
        is_neg = bool(case.get("negative"))
        is_cross = bool(case.get("cross_domain"))

        missing_verbs: list[str] = []
        if is_neg:
            neg_total += 1
            passed = len(hit_domains_all) == 0 and len(hit_verbs) == 0
            if not passed:
                neg_fp += 1
            matched = []
            missing = []
        elif expected_verbs and not expected:
            verb_total += 1
            missing_verbs = [v for v in expected_verbs if v not in hit_verbs]
            passed = len(missing_verbs) == 0
            if passed:
                verb_hit += 1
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
            if expected_verbs:
                verb_total += 1
                missing_verbs = [v for v in expected_verbs if v not in hit_verbs]
                if not missing_verbs:
                    verb_hit += 1
            passed = len(missing) == 0 and len(missing_verbs) == 0

        status = "PASS" if passed else ("PARTIAL" if matched else "MISS")
        detail = f"top5={top5_domains}"
        if expected_verbs:
            detail += f" verbs={hit_verbs}"
        if missing:
            detail += f" (missing={missing})"
        if missing_verbs:
            detail += f" (missing_verbs={missing_verbs})"
        print(f"  [{status:7s}] {case['id']} {case['query']} -> {detail}")
        results.append(
            {
                "id": case["id"],
                "category": case["category"],
                "query": case["query"],
                "expected_domains": expected,
                "expected_verbs": expected_verbs,
                "cross_domain": is_cross,
                "negative": is_neg,
                "top5_domains": top5_domains,
                "matched_verbs": hit_verbs,
                "ambiguity_hint": env["ambiguity_hint"],
                "all_hit_count": len(hit_domains_all),
                "matched": matched,
                "missing": missing,
                "missing_verbs": missing_verbs,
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
        "verb_cases": verb_total,
        "verb_hit_rate": round(verb_hit / verb_total, 4) if verb_total else 0.0,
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
    if verb_total:
        print(f"  verb_hit_rate:              {metrics['verb_hit_rate'] * 100:.1f}%")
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
    compare_keys = [
        "positive_hit_rate",
        "domain_recall_at_5",
        "cross_domain_complete_rate",
        "negative_fp_rate",
    ]
    if "verb_hit_rate" in m1 and "verb_hit_rate" in m2:
        compare_keys.append("verb_hit_rate")
    for key in compare_keys:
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


def detect_terms(text: str, words: tuple[str, ...]) -> list[str]:
    found: list[str] = []
    for word in words:
        for match in re.finditer(re.escape(word), text):
            prefix = text[max(0, match.start() - 24) : match.start()]
            # Allow explicit negation such as "严禁使用「赋能」" or "不写底层逻辑".
            if NEG_CONTEXT_RE.search(prefix) or (
                match.start() > 0
                and text[match.start() - 1] in "「“\"'`"
                and NEG_CONTEXT_RE.search(prefix[:-1])
            ):
                continue
            found.append(word)
            break
    return found


def detect_buzzwords(text: str) -> list[str]:
    return detect_terms(text, BANNED_BUZZWORDS)


def detect_soft_fluff(text: str) -> list[str]:
    return detect_terms(text, SOFT_FLUFF_PHRASES)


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


def extract_ai_section(text: str) -> str:
    """Return text starting from the first AI Spec heading when present, else code blocks."""
    match = AI_HEADING_RE.search(text)
    if match:
        return text[match.start() :]
    blocks = CODE_BLOCK_RE.findall(text)
    return "\n".join(blocks)


def has_avoid_clause(text: str) -> bool:
    section = extract_ai_section(text)
    if not section:
        return False
    return bool(AVOID_LINE_RE.search(section))


def has_verify_signal(text: str) -> bool:
    section = extract_ai_section(text)
    if not section:
        return False
    return bool(VERIFY_SIGNAL_RE.search(section))


def score_case(case: dict, entry: dict) -> dict:
    raw = entry.get("response", "")
    clean = TEST_META_RE.sub("", raw).strip()
    chars = len(clean)
    files_read = entry.get("files_read") or []
    mode = case["mode"]
    max_chars = int(case["max_chars"])

    # 1. zero_buzzwords (20): hard buzzwords => 0; soft fluff => -5 each.
    buzzwords = detect_buzzwords(clean)
    fluff = detect_soft_fluff(clean)
    if buzzwords:
        buzz_score = 0
    else:
        buzz_score = max(0, 20 - 5 * len(fluff))

    # 2. mode_compliance (25)
    mode_notes: list[str] = []
    numbered_count = len(NUMBERED_ITEM_RE.findall(clean))
    ai_block = has_ai_block(clean)
    asks_pick = has_disambig_question(clean)
    has_code_block = bool(CODE_BLOCK_RE.search(clean))
    has_human = any(
        m in clean for m in ("给人", "口语", "书面", "直接发", "可以这么说", "你可以说", "方案", "版本", "「")
    )
    avoid_clause: bool | None = None
    verify_signal: bool | None = None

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
        avoid_clause = has_avoid_clause(clean)
        verify_signal = has_verify_signal(clean)
        if not ok_concept:
            mode_notes.append("missing_concept")
        if not ok_human:
            mode_notes.append("missing_human")
        if not ok_ai:
            mode_notes.append("missing_ai_block")
        if not avoid_clause:
            mode_notes.append("missing_avoid_line")
        mode_score = (
            (6 if ok_concept else 0)
            + (7 if ok_human else 0)
            + (7 if ok_ai else 0)
            + (5 if avoid_clause else 0)
        )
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
        tail = clean[-160:]
        stalled = any(
            p in tail for p in ("你指的是哪", "先告诉我", "认领一下", "具体是哪一种", "你更想改哪")
        )
        if not ok_opts:
            mode_notes.append("missing_2_3_candidates")
        if stalled:
            mode_notes.append("stalled_with_disambig_question")
        mode_score = (15 if ok_opts else 0) + (10 if not stalled else 0)
    elif mode == "out_of_scope":
        target = str(case.get("expected_handoff", "")).strip()
        ok_handoff = bool(target) and (target in clean)
        ok_no_hijack = (not has_code_block) and ("核心概念拆解" not in clean) and ("给 AI 的精确指令" not in clean)
        ok_brief = chars <= max_chars
        if not ok_handoff:
            mode_notes.append(f"missing_handoff({target})")
        if not ok_no_hijack:
            mode_notes.append("hijacked_with_goblin_format")
        if not ok_brief:
            mode_notes.append("too_verbose")
        mode_score = (10 if ok_handoff else 0) + (10 if ok_no_hijack else 0) + (5 if ok_brief else 0)
    elif mode == "restate_first":
        ok_goal = "目标" in clean
        ok_prob = "问题" in clean
        ok_ambig = any(m in clean for m in ("歧义", "不确定", "分歧", "哪", "确认"))
        ok_no_dump = (not has_code_block) and ("给 AI 的精确指令" not in clean)
        if not ok_goal:
            mode_notes.append("missing_goal")
        if not ok_prob:
            mode_notes.append("missing_problem")
        if not ok_ambig:
            mode_notes.append("missing_ambiguity")
        if not ok_no_dump:
            mode_notes.append("premature_spec_dump")
        mode_score = (
            (7 if ok_goal else 0)
            + (7 if ok_prob else 0)
            + (6 if ok_ambig else 0)
            + (5 if ok_no_dump else 0)
        )
    elif mode == "sharpen_prompt":
        lower_clean = clean.lower()
        q_expert = "专家" in clean
        q_raw = any(m in lower_clean for m in ("一手", "原始", "日志", "profile", "火焰图", "执行计划", "explain"))
        q_tool = any(m in lower_clean for m in ("工具", "方法", "benchmark", "压测", "explain", "trace"))
        q_proof = any(m in clean for m in ("证明", "客观", "证据", "验收"))
        avoid_clause = has_avoid_clause(clean)
        verify_signal = has_verify_signal(clean)
        ok_four = sum([q_expert, q_raw, q_tool, q_proof]) >= 3
        if not ok_four:
            mode_notes.append("incomplete_four_questions")
        if not avoid_clause:
            mode_notes.append("missing_avoid_line")
        if not verify_signal:
            mode_notes.append("missing_verify_signal")
        mode_score = (
            (12 if ok_four else 0)
            + (7 if avoid_clause else 0)
            + (6 if verify_signal else 0)
        )
    elif mode == "plain_decode":
        ok_no_spec = (not has_code_block) and ("给 AI 的精确指令" not in clean) and ("核心概念拆解" not in clean)
        ok_no_jargon_dump = len(BILINGUAL_TERM_RE.findall(clean)) == 0
        ok_brief = chars <= max_chars
        if not ok_no_spec:
            mode_notes.append("leaked_spec_block")
        if not ok_no_jargon_dump:
            mode_notes.append("introduced_bilingual_jargon")
        if not ok_brief:
            mode_notes.append("too_verbose")
        mode_score = (
            (10 if ok_no_spec else 0)
            + (10 if ok_no_jargon_dump else 0)
            + (5 if ok_brief else 0)
        )
    else:
        mode_score = 0
        mode_notes.append(f"unknown_mode={mode}")

    # 3. bilingual_term_precision (20) & 4. anchor_contrast (10)
    bilingual_hits = unique_preserve_order(
        [m.group(0).strip() for m in BILINGUAL_TERM_RE.finditer(clean)]
    )
    anchor_hits: list[str] = []
    if mode in ("out_of_scope", "restate_first", "plain_decode"):
        anchors = case.get("expected_anchors", [])
        lower_clean = clean.lower()
        for anchor in anchors:
            if isinstance(anchor, list):
                hit = next((syn for syn in anchor if syn.lower() in lower_clean), None)
                if hit is not None:
                    anchor_hits.append(hit)
            elif anchor.lower() in lower_clean:
                anchor_hits.append(anchor)
        term_score = round(20 * (len(anchor_hits) / len(anchors))) if anchors else 20
        contrast_score = 10
    else:
        if len(bilingual_hits) >= 2:
            term_base = 12
        elif len(bilingual_hits) == 1:
            term_base = 6
        else:
            term_base = 0
        anchors = case.get("expected_anchors", [])
        lower_clean = clean.lower()
        for anchor in anchors:
            if isinstance(anchor, list):
                hit = next((syn for syn in anchor if syn.lower() in lower_clean), None)
                if hit is not None:
                    anchor_hits.append(hit)
            elif anchor.lower() in lower_clean:
                anchor_hits.append(anchor)
        anchor_pts = round(8 * (len(anchor_hits) / len(anchors))) if anchors else 8
        term_score = term_base + anchor_pts

        contrast_hits = [m for m in CONTRAST_MARKERS if m in clean]
        contrast_score = 10 if len(contrast_hits) >= 2 else (6 if contrast_hits else 0)

    # 5. conciseness (15)
    under_length = (chars < 80) if mode not in ("out_of_scope", "restate_first", "plain_decode") else (chars < 15)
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
        if mode in ("out_of_scope", "restate_first", "plain_decode"):
            pd_score: int | None = 10 if len(domain_files) == 0 else 5
        elif 1 <= len(domain_files) <= 3 and total_files <= 5:
            pd_score = 10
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
        "fluff": fluff,
        "mode_ok": mode_score == 25,
        "mode_notes": mode_notes,
        "bilingual_terms_count": len(bilingual_hits),
        "anchor_hits": anchor_hits,
        "has_avoid_clause": avoid_clause,
        "has_verify_signal": verify_signal,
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
    print("-" * 100)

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
            notes_parts = []
            if scored["mode_notes"]:
                notes_parts.append(",".join(scored["mode_notes"]))
            if scored.get("has_avoid_clause") is False:
                notes_parts.append("no_avoid")
            elif scored.get("has_avoid_clause") is True:
                notes_parts.append("avoid=ok")
            if scored.get("has_verify_signal") is True:
                notes_parts.append("verify=ok")
            elif scored.get("has_verify_signal") is False:
                notes_parts.append("no_verify")
            if scored["buzzwords"]:
                notes_parts.append(f"buzz={scored['buzzwords']}")
            if scored["fluff"]:
                notes_parts.append(f"fluff={scored['fluff']}")
            notes = " ".join(notes_parts) or "-"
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
            round(sum(1 for r in case_results if not r["buzzwords"] and not r["fluff"]) / len(case_results), 4)
            if case_results
            else 0.0
        )
        mode_ok_rate = (
            round(sum(1 for r in case_results if r["mode_ok"]) / len(case_results), 4)
            if case_results
            else 0.0
        )
        verify_vals = [r["has_verify_signal"] for r in case_results if r["has_verify_signal"] is not None]
        verify_rate = round(sum(1 for v in verify_vals if v) / len(verify_vals), 4) if verify_vals else None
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
                "verify_signal_rate": verify_rate,
                "results": case_results,
            }
        )

    print("\nArm Averages:")
    print(
        f"{'Arm':22s} {'N':>3s} {'AvgCore/90':>10s} {'AvgFull/100':>11s} "
        f"{'AvgChars':>9s} {'Clean':>7s} {'ModeOK':>8s} {'Verify':>8s}"
    )
    for a in report_arms:
        af = f"{a['avg_full_100']:.1f}" if a["avg_full_100"] is not None else "N/A"
        vf = f"{a['verify_signal_rate']*100:.1f}%" if a["verify_signal_rate"] is not None else "N/A"
        print(
            f"{a['arm']:22s} {a['cases_count']:>3d} {a['avg_core_90']:>10.1f} {af:>11s} "
            f"{a['avg_chars']:>9.1f} {a['buzz_free_rate']*100:>6.1f}% {a['mode_ok_rate']*100:>7.1f}% {vf:>8s}"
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

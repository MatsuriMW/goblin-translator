#!/usr/bin/env python3
"""Search, append, and validate articulate reference lexicons (stdlib only)."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from pathlib import Path

DEFAULT_REFS_DIR = Path(__file__).resolve().parent.parent / "references"
PERSONAL_LEXICON = "personal-lexicon.md"
EXPECTED_DOMAINS = (
    "software-architecture.md",
    "ui-visual-design.md",
    "video-motion-editing.md",
    "audio-sound-mix.md",
    "writing-narrative-logic.md",
    "product-workflow.md",
    "photography-lighting-prompt.md",
    "communication-cognition-decision.md",
    "ai-agent-engineering.md",
)
BANNED_BUZZWORDS = (
    "赋能",
    "抓手",
    "闭环",
    "颗粒度",
    "生态化反",
    "组合拳",
    "链路拉通",
)
MIN_DOMAIN_ROWS = 10
SEP_ROW_RE = re.compile(r"^\|[\s:\-|]+\|$")
UNESCAPED_PIPE_RE = re.compile(r"(?<!\\)\|")
PUNCT_RE = re.compile(r"[\s/、，。！？,.\-—~·()（）:：]+")
COLLOQUIAL_PREFIXES = (
    "总觉得",
    "总感觉",
    "看起来",
    "听起来",
    "读起来",
    "动起来",
    "说不上",
    "不怎么",
    "感觉",
    "觉得",
    "老是",
    "总是",
    "一直",
    "有点",
    "有些",
    "特别",
    "非常",
    "真的",
    "不够",
    "不太",
    "看着",
    "听着",
    "读着",
    "写得",
    "跑着",
    "用着",
    "拍得",
    "剪得",
    "太",
    "很",
    "好",
    "真",
    "老",
    "总",
    "不",
    "没",
)
COLLOQUIAL_SUFFIXES = ("了", "的", "啊", "呀", "呢", "感")
SINGLE_CHAR_STOP = set("感性度人事做说看听写好坏大小多少高低新旧来去有没很太不老总这那")
STOP_BIGRAMS = {
    "感觉",
    "觉得",
    "一下",
    "有点",
    "怎么",
    "什么",
    "这个",
    "那个",
    "可以",
    "问题",
    "没有",
    "特别",
    "非常",
    "看着",
    "听着",
    "读着",
}


def split_md_row(line: str) -> list[str] | None:
    stripped = line.strip()
    if not (stripped.startswith("|") and stripped.endswith("|")):
        return None
    inner = stripped[1:-1]
    return [cell.strip() for cell in UNESCAPED_PIPE_RE.split(inner)]


def is_separator_row(line: str) -> bool:
    stripped = line.strip()
    return bool(SEP_ROW_RE.match(stripped)) and "-" in stripped


def iter_table_data_rows(path: Path) -> list[tuple[int, str, list[str]]]:
    """Return (line_no, raw_line, cells) for data rows, skipping header/separator."""
    rows: list[tuple[int, str, list[str]]] = []
    lines = path.read_text(encoding="utf-8").splitlines()
    saw_separator = False
    for idx, line in enumerate(lines, start=1):
        stripped = line.strip()
        if not stripped.startswith("|"):
            saw_separator = False
            continue
        if is_separator_row(stripped):
            saw_separator = True
            continue
        if not saw_separator:
            continue
        cells = split_md_row(stripped)
        if cells is not None:
            rows.append((idx, stripped, cells))
    return rows


def find_banned_buzzword(text: str) -> str | None:
    for word in BANNED_BUZZWORDS:
        if word in text:
            return word
    return None


def sanitize_cell(value: str) -> str:
    collapsed = re.sub(r"\s+", " ", value).strip()
    return collapsed.replace("|", r"\|")


def unescape_cell(value: str) -> str:
    return value.replace(r"\|", "|").strip()


def compact_text(text: str) -> str:
    return PUNCT_RE.sub("", text).lower()


def strip_colloquial(token: str) -> str:
    cur = token.strip()
    changed = True
    while changed and cur:
        changed = False
        for prefix in COLLOQUIAL_PREFIXES:
            if cur.startswith(prefix) and len(cur) > len(prefix):
                cur = cur[len(prefix) :]
                changed = True
                break
        for suffix in COLLOQUIAL_SUFFIXES:
            if cur.endswith(suffix) and len(cur) > len(suffix):
                cur = cur[: -len(suffix)]
                changed = True
                break
    return cur or token.strip()


def tight_subsequence_match(needle: str, haystack: str, max_slack: int = 3) -> bool:
    """Return True if all chars of needle appear in order within len(needle)+max_slack."""
    if not needle or not haystack:
        return False
    n_len = len(needle)
    max_span = n_len + max_slack
    for start in range(len(haystack)):
        if haystack[start] != needle[0]:
            continue
        pos = start
        ok = True
        for ch in needle[1:]:
            found = haystack.find(ch, pos + 1)
            if found == -1 or found - start + 1 > max_span:
                ok = False
                break
            pos = found
        if ok:
            return True
    return False


def bigram_overlap_match(needle: str, haystack: str) -> bool:
    if len(needle) < 3 or len(haystack) < 2:
        return False
    bigrams = {
        needle[i : i + 2]
        for i in range(len(needle) - 1)
        if needle[i : i + 2] not in STOP_BIGRAMS
    }
    if not any(bg in haystack for bg in bigrams):
        return False
    n_chars = set(needle)
    return (len(n_chars & set(haystack)) / len(n_chars)) >= 0.55


def score_row(
    raw_tokens: list[str],
    stems: list[str],
    raw_row: str,
    cells: list[str],
    is_personal: bool = False,
) -> tuple[str, int] | None:
    raw_lower = raw_row.lower()
    if is_personal and len(cells) >= 4:
        col1_lower = cells[2].lower()
        col2_lower = cells[3].lower()
    else:
        col1_lower = cells[0].lower() if cells else ""
        col2_lower = cells[1].lower() if len(cells) > 1 else ""
    personal_boost = 15 if is_personal else 0

    # Tier 3: exact match across the whole row (boost if in goblin column).
    if all(tok in raw_lower for tok in raw_tokens):
        in_col1 = all(tok in col1_lower for tok in raw_tokens)
        return ("exact", (110 if in_col1 else 100) + personal_boost)

    # Tier 2: stemmed match (goblin col for 1-char stems; goblin/term col for >=2-char stems).
    if stems != raw_tokens and all(stems):
        all_ok = True
        best_tier_score = 85
        for st in stems:
            if len(st) == 1:
                if st in SINGLE_CHAR_STOP or st not in col1_lower:
                    all_ok = False
                    break
                best_tier_score = min(best_tier_score, 75)
            else:
                if st in col1_lower:
                    continue
                if st in col2_lower:
                    best_tier_score = min(best_tier_score, 75)
                    continue
                all_ok = False
                break
        if all_ok:
            return ("stem", best_tier_score + personal_boost)

    # Tier 1: fuzzy match strictly against goblin phrasing column.
    q_comp = compact_text("".join(stems))
    c1_comp = compact_text(col1_lower)
    if len(q_comp) >= 2 and c1_comp:
        if tight_subsequence_match(q_comp, c1_comp, max_slack=3):
            return ("fuzzy", 65 + personal_boost)
        if bigram_overlap_match(q_comp, c1_comp):
            return ("fuzzy", 52 + personal_boost)
    return None


def cmd_search(
    refs_dir: Path,
    query: str,
    domain: str | None,
    limit: int = 8,
    as_json: bool = False,
) -> int:
    raw_tokens = [tok.lower() for tok in query.split() if tok.strip()]
    if not raw_tokens:
        print("Error: query must not be empty.", file=sys.stderr)
        return 2
    stems = [strip_colloquial(tok) for tok in raw_tokens]

    if domain:
        slug = domain[:-3] if domain.endswith(".md") else domain
        targets = [refs_dir / f"{slug}.md", refs_dir / PERSONAL_LEXICON]
        seen: set[Path] = set()
        files = []
        for path in targets:
            if path in seen:
                continue
            seen.add(path)
            if path.is_file():
                files.append(path)
        if not (refs_dir / f"{slug}.md").is_file():
            print(f"Error: domain file not found: {slug}.md", file=sys.stderr)
            return 2
    else:
        files = sorted(refs_dir.glob("*.md"))

    matches: list[dict] = []
    for path in files:
        is_personal = path.name == PERSONAL_LEXICON
        for line_no, raw, cells in iter_table_data_rows(path):
            res = score_row(raw_tokens, stems, raw, cells, is_personal=is_personal)
            if res is None:
                continue
            tier, score = res
            matches.append(
                {
                    "tier": tier,
                    "score": score,
                    "file": path.name,
                    "line": line_no,
                    "row": raw,
                }
            )

    matches.sort(key=lambda m: (-m["score"], m["file"], m["line"]))
    if limit and limit > 0:
        matches = matches[:limit]

    if as_json:
        print(json.dumps(matches, ensure_ascii=False, indent=2))
        return 0

    if not matches:
        print("No matches found.")
        return 0

    for item in matches:
        print(f"[{item['tier']}][{item['file']}:L{item['line']}] {item['row']}")
    print(f"Total: {len(matches)} match(es).")
    return 0


def cmd_append(
    refs_dir: Path,
    goblin: str,
    term: str,
    domain: str,
    note: str,
    date_str: str | None,
) -> int:
    clean_goblin = sanitize_cell(goblin)
    clean_term = sanitize_cell(term)
    clean_domain = sanitize_cell(domain)
    clean_note = sanitize_cell(note)

    if not clean_goblin or not clean_term:
        print("Error: --goblin and --term must not be empty.", file=sys.stderr)
        return 1

    banned = find_banned_buzzword(clean_term)
    if banned:
        print(
            f"Error: --term contains banned buzzword '{banned}'. Replace with a precise concept.",
            file=sys.stderr,
        )
        return 1

    entry_date = date_str or dt.date.today().isoformat()
    personal_path = refs_dir / PERSONAL_LEXICON
    if not personal_path.is_file():
        print(f"Error: missing {personal_path}", file=sys.stderr)
        return 1

    target_key = (clean_goblin.lower(), clean_term.lower())
    for _line_no, _raw, cells in iter_table_data_rows(personal_path):
        if len(cells) >= 4:
            existing_key = (cells[2].strip().lower(), cells[3].strip().lower())
            if existing_key == target_key:
                print(
                    f"Error: duplicate entry already exists for ({goblin!r}, {term!r}).",
                    file=sys.stderr,
                )
                return 1

    row = f"| {entry_date} | {clean_domain} | {clean_goblin} | {clean_term} | {clean_note} |\n"
    existing_text = personal_path.read_text(encoding="utf-8")
    prefix = "" if existing_text.endswith("\n") else "\n"
    with personal_path.open("a", encoding="utf-8", newline="\n") as fh:
        fh.write(prefix + row)

    print(f"Appended to {PERSONAL_LEXICON}: {unescape_cell(clean_goblin)} -> {unescape_cell(clean_term)}")
    return 0


def cmd_check(refs_dir: Path) -> int:
    errors: list[str] = []

    for filename in EXPECTED_DOMAINS:
        path = refs_dir / filename
        if not path.is_file():
            errors.append(f"MISSING {filename}")
            continue
        try:
            rows = iter_table_data_rows(path)
        except UnicodeDecodeError as exc:
            errors.append(f"{filename}: invalid UTF-8 ({exc})")
            continue

        if len(rows) < MIN_DOMAIN_ROWS:
            errors.append(f"{filename}: only {len(rows)} table row(s), need >= {MIN_DOMAIN_ROWS}")

        for line_no, _raw, cells in rows:
            if len(cells) != 4:
                errors.append(f"{filename}:L{line_no}: expected 4 columns, got {len(cells)}")
                continue
            for col_idx, cell in enumerate(cells, start=1):
                if not cell:
                    errors.append(f"{filename}:L{line_no}: empty column {col_idx}")
            for col_idx in (1, 3):  # col 2 (术语) and col 4 (落地说法)
                banned = find_banned_buzzword(cells[col_idx])
                if banned:
                    errors.append(
                        f"{filename}:L{line_no}: banned buzzword '{banned}' in column {col_idx + 1}"
                    )
        print(f"  {filename}: {len(rows)} rows")

    personal_path = refs_dir / PERSONAL_LEXICON
    if not personal_path.is_file():
        errors.append(f"MISSING {PERSONAL_LEXICON}")
    else:
        try:
            text = personal_path.read_text(encoding="utf-8")
        except UnicodeDecodeError as exc:
            errors.append(f"{PERSONAL_LEXICON}: invalid UTF-8 ({exc})")
            text = ""
        if "| --- |" not in text and "|---|" not in text:
            errors.append(f"{PERSONAL_LEXICON}: missing Markdown table header separator")
        else:
            personal_rows = iter_table_data_rows(personal_path)
            for line_no, _raw, cells in personal_rows:
                if len(cells) != 5:
                    errors.append(
                        f"{PERSONAL_LEXICON}:L{line_no}: expected 5 columns, got {len(cells)}"
                    )
                    continue
                banned = find_banned_buzzword(cells[3])
                if banned:
                    errors.append(
                        f"{PERSONAL_LEXICON}:L{line_no}: banned buzzword '{banned}' in column 4"
                    )
            print(f"  {PERSONAL_LEXICON}: {len(personal_rows)} rows")

    if errors:
        for err in errors:
            print(f"FAIL: {err}", file=sys.stderr)
        return 1

    print("OK")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--refs-dir",
        type=Path,
        default=DEFAULT_REFS_DIR,
        help="Path to references directory (default: ../references).",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_search = sub.add_parser("search", help="Search lexicon table rows.")
    p_search.add_argument("query", help="Keyword(s) to match.")
    p_search.add_argument("--domain", default=None, help="Optional domain file slug.")
    p_search.add_argument("--limit", type=int, default=8, help="Max results (0 for unlimited).")
    p_search.add_argument("--json", action="store_true", help="Emit JSON array.")

    p_append = sub.add_parser("append", help="Append a confirmed entry to personal-lexicon.md.")
    p_append.add_argument("--goblin", required=True, help="Original vague phrasing.")
    p_append.add_argument("--term", required=True, help="Precise target term.")
    p_append.add_argument("--domain", required=True, help="Domain slug or label.")
    p_append.add_argument("--note", default="-", help="Distinction anchor or usage note.")
    p_append.add_argument("--date", default=None, help="Optional date (YYYY-MM-DD).")

    sub.add_parser("check", help="Validate all domain lexicons and personal-lexicon.md.")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    refs_dir = args.refs_dir.resolve()

    if args.command == "search":
        return cmd_search(refs_dir, args.query, args.domain, limit=args.limit, as_json=args.json)
    if args.command == "append":
        return cmd_append(refs_dir, args.goblin, args.term, args.domain, args.note, args.date)
    if args.command == "check":
        return cmd_check(refs_dir)
    parser.error(f"Unknown command: {args.command}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())

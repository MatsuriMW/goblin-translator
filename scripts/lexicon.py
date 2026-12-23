#!/usr/bin/env python3
"""Search, append, upsert, delete, and validate goblin-translator lexicons (stdlib only)."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import sys
import tempfile
from pathlib import Path

DEFAULT_REFS_DIR = Path(__file__).resolve().parent.parent / "references"
CATALOG_FILENAME = "catalog.json"


def validate_catalog(data: object) -> list[str]:
    """Return human-readable schema errors for a catalog.json object."""
    if not isinstance(data, dict):
        return ["catalog root must be a JSON object"]
    errors: list[str] = []

    for key in ("personal_file", "personal_slug"):
        val = data.get(key)
        if not isinstance(val, str) or not val.strip():
            errors.append(f"'{key}' must be a non-empty string")

    min_rows = data.get("min_domain_rows")
    if isinstance(min_rows, bool) or not isinstance(min_rows, int) or min_rows <= 0:
        errors.append("'min_domain_rows' must be a positive integer")

    domains = data.get("domains")
    if not isinstance(domains, list) or not domains:
        errors.append("'domains' must be a non-empty list")
    else:
        for idx, item in enumerate(domains):
            if not isinstance(item, dict):
                errors.append(f"domains[{idx}] must be an object")
                continue
            for field in ("slug", "file", "label", "shortLabel"):
                val = item.get(field)
                if not isinstance(val, str) or not val.strip():
                    errors.append(f"domains[{idx}].{field} must be a non-empty string")

    verbs = data.get("steering_verbs")
    if not isinstance(verbs, list):
        errors.append("'steering_verbs' must be a list")
    else:
        for idx, item in enumerate(verbs):
            if not isinstance(item, dict):
                errors.append(f"steering_verbs[{idx}] must be an object")
                continue
            for field in ("id", "verb", "group", "action", "avoid"):
                val = item.get(field)
                if not isinstance(val, str) or not val.strip():
                    errors.append(f"steering_verbs[{idx}].{field} must be a non-empty string")

    for key in ("banned_buzzwords", "soft_fluff_phrases"):
        val = data.get(key)
        if not isinstance(val, list) or not all(isinstance(x, str) and x for x in val):
            errors.append(f"'{key}' must be a list of non-empty strings")

    quick_modes = data.get("quick_modes")
    if not isinstance(quick_modes, list) or not quick_modes:
        errors.append("'quick_modes' must be a non-empty list")
    else:
        for idx, item in enumerate(quick_modes):
            if not isinstance(item, dict):
                errors.append(f"quick_modes[{idx}] must be an object")
                continue
            for field in ("id", "label", "hint", "pill_label", "prompt"):
                val = item.get(field)
                if not isinstance(val, str) or not val.strip():
                    errors.append(f"quick_modes[{idx}].{field} must be a non-empty string")

    return errors


_FALLBACK_CATALOG: dict = {
    "personal_file": "personal-lexicon.md",
    "personal_slug": "personal-lexicon",
    "min_domain_rows": 10,
    "domains": [],
    "steering_verbs": [],
    "quick_modes": [],
    "banned_buzzwords": [],
    "soft_fluff_phrases": [],
}


def load_catalog(refs_dir: Path | None = None, *, strict: bool = False) -> dict:
    """Load and validate catalog.json from refs_dir, falling back to the canonical copy."""
    if refs_dir is not None:
        candidate = refs_dir / CATALOG_FILENAME
        if candidate.is_file():
            data = json.loads(candidate.read_text(encoding="utf-8"))
            schema_errors = validate_catalog(data)
            if schema_errors:
                raise ValueError(f"invalid {CATALOG_FILENAME}: " + "; ".join(schema_errors))
            return data
        if strict:
            raise FileNotFoundError(f"MISSING {CATALOG_FILENAME} in {refs_dir}")
    canonical = DEFAULT_REFS_DIR / CATALOG_FILENAME
    data = json.loads(canonical.read_text(encoding="utf-8"))
    schema_errors = validate_catalog(data)
    if schema_errors:
        raise ValueError(f"invalid {CATALOG_FILENAME}: " + "; ".join(schema_errors))
    return data


def _load_default_catalog_safe() -> dict:
    try:
        return load_catalog(DEFAULT_REFS_DIR, strict=True)
    except (OSError, json.JSONDecodeError, UnicodeDecodeError, ValueError):
        return _FALLBACK_CATALOG


_DEFAULT_CATALOG = _load_default_catalog_safe()
PERSONAL_LEXICON: str = _DEFAULT_CATALOG["personal_file"]
PERSONAL_SLUG: str = _DEFAULT_CATALOG["personal_slug"]
DOMAINS: tuple[dict, ...] = tuple(_DEFAULT_CATALOG["domains"])
EXPECTED_DOMAINS: tuple[str, ...] = tuple(d["file"] for d in DOMAINS)
VALID_DOMAIN_SLUGS: tuple[str, ...] = tuple(d["slug"] for d in DOMAINS)
STEERING_VERBS: tuple[dict, ...] = tuple(_DEFAULT_CATALOG["steering_verbs"])
QUICK_MODES: tuple[dict, ...] = tuple(_DEFAULT_CATALOG.get("quick_modes", ()))
BANNED_BUZZWORDS: tuple[str, ...] = tuple(_DEFAULT_CATALOG["banned_buzzwords"])
SOFT_FLUFF_PHRASES: tuple[str, ...] = tuple(_DEFAULT_CATALOG["soft_fluff_phrases"])
MIN_DOMAIN_ROWS: int = int(_DEFAULT_CATALOG["min_domain_rows"])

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


def atomic_write_text(path: Path, content: str) -> None:
    """Write UTF-8 LF text atomically via a temp file in the same directory."""
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(content)
        os.replace(tmp_path, path)
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise


def split_md_row(line: str) -> list[str] | None:
    stripped = line.strip()
    if not (stripped.startswith("|") and stripped.endswith("|")):
        return None
    inner = stripped[1:-1]
    return [cell.strip() for cell in UNESCAPED_PIPE_RE.split(inner)]


def is_separator_row(line: str) -> bool:
    stripped = line.strip()
    return bool(SEP_ROW_RE.match(stripped)) and "-" in stripped


def insert_table_row(content: str, new_row: str) -> str:
    """Insert new_row right after the last Markdown table row, preserving any footer text."""
    lines = content.splitlines()
    last_table_idx = -1
    for idx, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith("|") and (is_separator_row(stripped) or split_md_row(stripped) is not None):
            last_table_idx = idx
    if last_table_idx >= 0:
        lines.insert(last_table_idx + 1, new_row)
        return "\n".join(lines) + "\n"
    prefix = "" if (not content or content.endswith("\n")) else "\n"
    return content + prefix + new_row + "\n"


def is_valid_iso_date(date_str: str) -> bool:
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date_str):
        return False
    try:
        dt.date.fromisoformat(date_str)
    except ValueError:
        return False
    return True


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


def find_banned_buzzword(text: str, buzzwords: tuple[str, ...] = BANNED_BUZZWORDS) -> str | None:
    for word in buzzwords:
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


def split_human_and_ai(cell_text: str) -> tuple[str, str]:
    text = (cell_text or "").strip()
    ai_idx = text.find("给 AI：")
    human_idx = text.find("给人：")
    if human_idx == 0 and ai_idx > human_idx:
        return (
            text[3:ai_idx].strip().rstrip("。；;"),
            text[ai_idx + 5 :].strip(),
        )
    if ai_idx >= 0 and human_idx < 0:
        return ("", text[ai_idx + 5 :].strip())
    if human_idx >= 0 and ai_idx < 0:
        return (text[human_idx + 3 :].strip(), "")
    return (text, text)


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


def match_steering_verbs(query: str, verbs: list[dict] | tuple[dict, ...]) -> list[dict]:
    """Match steering verbs by exact/substring Chinese verb or word-boundary English id."""
    q_lower = query.strip().lower()
    q_comp = compact_text(query)
    if not q_comp:
        return []
    matched: list[dict] = []
    for item in verbs:
        verb_comp = compact_text(item["verb"])
        vid = item["id"].lower()
        verb_hit = bool(verb_comp) and verb_comp in q_comp
        id_hit = bool(re.search(rf"(?<![a-z0-9]){re.escape(vid)}(?![a-z0-9])", q_lower))
        if verb_hit or id_hit:
            matched.append(item)
    return matched


def compute_ambiguity_hint(matches: list[dict]) -> tuple[str, list[str]]:
    """Compute deterministic ambiguity signal from top-5 hits."""
    if not matches:
        return ("none", [])
    domain_scores: dict[str, int] = {}
    for item in matches[:5]:
        dslug = item["domain_slug"]
        if dslug not in domain_scores or item["score"] > domain_scores[dslug]:
            domain_scores[dslug] = item["score"]
    distinct_domains = list(domain_scores.keys())
    if len(distinct_domains) >= 2:
        top_two = sorted(domain_scores.values(), reverse=True)[:2]
        return ("high" if (top_two[0] - top_two[1]) <= 25 else "medium", distinct_domains)
    return ("low", distinct_domains)


def cmd_search(
    refs_dir: Path,
    query: str,
    domain: str | None,
    limit: int = 8,
    as_json: bool = False,
    as_envelope: bool = False,
) -> int:
    try:
        catalog = load_catalog(refs_dir)
    except (OSError, json.JSONDecodeError, UnicodeDecodeError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    personal_file = catalog["personal_file"]
    personal_slug = catalog["personal_slug"]
    domain_by_file = {d["file"]: d for d in catalog["domains"]}
    valid_slugs = {d["slug"] for d in catalog["domains"]}

    raw_tokens = [tok.lower() for tok in query.split() if tok.strip()]
    if not raw_tokens:
        print("Error: query must not be empty.", file=sys.stderr)
        return 2
    stems = [strip_colloquial(tok) for tok in raw_tokens]

    if domain:
        slug = domain[:-3] if domain.endswith(".md") else domain
        targets = [refs_dir / f"{slug}.md", refs_dir / personal_file]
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
        is_personal = path.name == personal_file
        for line_no, raw, cells in iter_table_data_rows(path):
            res = score_row(raw_tokens, stems, raw, cells, is_personal=is_personal)
            if res is None:
                continue
            tier, score = res
            if is_personal and len(cells) >= 4:
                date_str = unescape_cell(cells[0])
                p_domain = unescape_cell(cells[1])
                goblin = unescape_cell(cells[2])
                terms = unescape_cell(cells[3])
                note = unescape_cell(cells[4]) if len(cells) >= 5 else ""
                domain_slug = p_domain if p_domain in valid_slugs else personal_slug
                anchor = f"已沉淀的个人表达（{date_str}）" if note in ("", "-") else note
                human_phrase = f"{goblin} → {terms}"
                extra_note = f"（{note}）" if note and note != "-" else ""
                ai_phrase = f"按用户已确认表达理解：「{goblin}」指 {terms}{extra_note}。"
            else:
                domain_meta = domain_by_file.get(path.name)
                domain_slug = domain_meta["slug"] if domain_meta else path.stem
                goblin = unescape_cell(cells[0]) if cells else ""
                terms = unescape_cell(cells[1]) if len(cells) > 1 else ""
                anchor = unescape_cell(cells[2]) if len(cells) > 2 else ""
                human_phrase, ai_phrase = split_human_and_ai(
                    unescape_cell(cells[3]) if len(cells) > 3 else ""
                )
            matches.append(
                {
                    "tier": tier,
                    "score": score,
                    "file": path.name,
                    "line": line_no,
                    "domain_slug": domain_slug,
                    "goblin": goblin,
                    "terms": terms,
                    "anchor": anchor,
                    "human_phrase": human_phrase,
                    "ai_phrase": ai_phrase,
                    "is_personal": is_personal,
                    "row": raw,
                }
            )

    matches.sort(key=lambda m: (-m["score"], m["file"], m["line"]))
    ambiguity_hint, distinct_domains = compute_ambiguity_hint(matches)
    if limit and limit > 0:
        matches = matches[:limit]

    matched_verbs = match_steering_verbs(query, catalog["steering_verbs"])

    if as_envelope:
        envelope = {
            "query": query,
            "ambiguity_hint": ambiguity_hint,
            "distinct_domains": distinct_domains,
            "matched_verbs": matched_verbs,
            "hits": matches,
        }
        print(json.dumps(envelope, ensure_ascii=False, indent=2))
        return 0

    if as_json:
        print(json.dumps(matches, ensure_ascii=False, indent=2))
        return 0

    if not matches and not matched_verbs:
        print("No matches found.")
        return 0

    for item in matches:
        print(f"[{item['tier']}][{item['file']}:L{item['line']}] {item['row']}")
    for verb in matched_verbs:
        print(f"[verb][{CATALOG_FILENAME}] {verb['verb']}: {verb['action']} | Avoid: {verb['avoid']}")
    print(f"Total: {len(matches)} match(es) | domains={len(distinct_domains)} | ambiguity={ambiguity_hint}.")
    return 0


def cmd_append(
    refs_dir: Path,
    goblin: str,
    term: str,
    domain: str,
    note: str,
    date_str: str | None,
    upsert: bool = False,
) -> int:
    try:
        catalog = load_catalog(refs_dir)
    except (OSError, json.JSONDecodeError, UnicodeDecodeError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    personal_file = catalog["personal_file"]
    valid_slugs = {d["slug"] for d in catalog["domains"]} | {"general"}
    buzzwords = tuple(catalog["banned_buzzwords"])

    clean_goblin = sanitize_cell(goblin)
    clean_term = sanitize_cell(term)
    clean_domain = sanitize_cell(domain)
    clean_note = sanitize_cell(note) or "-"

    if not clean_goblin or not clean_term:
        print("Error: --goblin and --term must not be empty.", file=sys.stderr)
        return 1

    if clean_domain not in valid_slugs:
        allowed = ", ".join(sorted(valid_slugs))
        print(
            f"Error: invalid --domain '{clean_domain}'. Allowed: {allowed}.",
            file=sys.stderr,
        )
        return 1

    for field_name, field_val in (("--term", clean_term), ("--note", clean_note)):
        banned = find_banned_buzzword(field_val, buzzwords)
        if banned:
            print(
                f"Error: {field_name} contains banned buzzword '{banned}'. Replace with a precise concept.",
                file=sys.stderr,
            )
            return 1

    if date_str is not None and not is_valid_iso_date(date_str):
        print(f"Error: invalid --date '{date_str}'. Expected YYYY-MM-DD.", file=sys.stderr)
        return 1
    entry_date = date_str or dt.date.today().isoformat()
    personal_path = refs_dir / personal_file
    if not personal_path.is_file():
        print(f"Error: missing {personal_path}", file=sys.stderr)
        return 1

    new_row = f"| {entry_date} | {clean_domain} | {clean_goblin} | {clean_term} | {clean_note} |"
    target_goblin_key = clean_goblin.lower()
    target_pair_key = (target_goblin_key, clean_term.lower())

    existing_rows = iter_table_data_rows(personal_path)
    if upsert:
        lines = personal_path.read_text(encoding="utf-8").splitlines()
        updated_line: int | None = None
        for line_no, _raw, cells in existing_rows:
            if len(cells) >= 4 and cells[2].strip().lower() == target_goblin_key:
                lines[line_no - 1] = new_row
                updated_line = line_no
                break
        if updated_line is not None:
            atomic_write_text(personal_path, "\n".join(lines) + "\n")
            print(
                f"Updated {personal_file}:L{updated_line}: "
                f"{unescape_cell(clean_goblin)} -> {unescape_cell(clean_term)}"
            )
            return 0
    else:
        for _line_no, _raw, cells in existing_rows:
            if len(cells) >= 4:
                existing_key = (cells[2].strip().lower(), cells[3].strip().lower())
                if existing_key == target_pair_key:
                    print(
                        f"Error: duplicate entry already exists for ({goblin!r}, {term!r}).",
                        file=sys.stderr,
                    )
                    return 1

    existing_text = personal_path.read_text(encoding="utf-8")
    atomic_write_text(personal_path, insert_table_row(existing_text, new_row))

    print(f"Appended to {personal_file}: {unescape_cell(clean_goblin)} -> {unescape_cell(clean_term)}")
    return 0


def cmd_delete(
    refs_dir: Path,
    line_no: int | None = None,
    goblin: str | None = None,
    term: str | None = None,
) -> int:
    try:
        catalog = load_catalog(refs_dir)
    except (OSError, json.JSONDecodeError, UnicodeDecodeError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    personal_file = catalog["personal_file"]
    personal_path = refs_dir / personal_file
    if not personal_path.is_file():
        print(f"Error: missing {personal_path}", file=sys.stderr)
        return 1

    if line_no is None and not (goblin and goblin.strip()):
        print("Error: specify --line or --goblin.", file=sys.stderr)
        return 2

    rows = iter_table_data_rows(personal_path)
    target_line: int | None = None
    removed_label = ""

    if line_no is not None:
        g_key = sanitize_cell(goblin).lower() if goblin else None
        t_key = sanitize_cell(term).lower() if term else None
        for r_line, _raw, cells in rows:
            if r_line == line_no:
                if g_key is not None:
                    row_g = cells[2].strip().lower() if len(cells) >= 3 else ""
                    if row_g != g_key:
                        print("Error: entry at specified --line does not match --goblin (stale line).", file=sys.stderr)
                        return 1
                if t_key is not None:
                    row_t = cells[3].strip().lower() if len(cells) >= 4 else ""
                    if row_t != t_key:
                        print("Error: entry at specified --line does not match --term (stale line).", file=sys.stderr)
                        return 1
                target_line = r_line
                removed_label = f"L{r_line}" + (f" ({unescape_cell(cells[2])})" if len(cells) >= 3 else "")
                break
    else:
        g_key = sanitize_cell(goblin or "").lower()
        t_key = sanitize_cell(term).lower() if term else None
        for r_line, _raw, cells in rows:
            if len(cells) < 4:
                continue
            row_g = cells[2].strip().lower()
            row_t = cells[3].strip().lower()
            if row_g == g_key and (t_key is None or row_t == t_key):
                target_line = r_line
                removed_label = f"{unescape_cell(cells[2])} -> {unescape_cell(cells[3])}"
                break

    if target_line is None:
        print("Error: no matching entry found to delete.", file=sys.stderr)
        return 1

    lines = personal_path.read_text(encoding="utf-8").splitlines()
    del lines[target_line - 1]
    atomic_write_text(personal_path, "\n".join(lines) + "\n")
    print(f"Deleted from {personal_file}: {removed_label}")
    return 0


def cmd_check(refs_dir: Path, sync_dir: Path | None = None) -> int:
    errors: list[str] = []
    catalog_path = refs_dir / CATALOG_FILENAME
    if not catalog_path.is_file():
        errors.append(f"MISSING {CATALOG_FILENAME}")
        catalog = _DEFAULT_CATALOG
    else:
        try:
            catalog = load_catalog(refs_dir, strict=True)
        except (OSError, json.JSONDecodeError, UnicodeDecodeError, ValueError) as exc:
            errors.append(f"{CATALOG_FILENAME}: invalid catalog ({exc})")
            catalog = _DEFAULT_CATALOG

    expected_domains = [d["file"] for d in catalog["domains"]]
    valid_slugs = {d["slug"] for d in catalog["domains"]} | {"general"}
    buzzwords = tuple(catalog["banned_buzzwords"])
    min_rows = int(catalog["min_domain_rows"])
    personal_file = catalog["personal_file"]

    for filename in expected_domains:
        path = refs_dir / filename
        if not path.is_file():
            errors.append(f"MISSING {filename}")
            continue
        try:
            rows = iter_table_data_rows(path)
        except UnicodeDecodeError as exc:
            errors.append(f"{filename}: invalid UTF-8 ({exc})")
            continue

        if len(rows) < min_rows:
            errors.append(f"{filename}: only {len(rows)} table row(s), need >= {min_rows}")

        seen_goblins: dict[str, int] = {}
        for line_no, _raw, cells in rows:
            if len(cells) != 4:
                errors.append(f"{filename}:L{line_no}: expected 4 columns, got {len(cells)}")
                continue
            for col_idx, cell in enumerate(cells, start=1):
                if not cell:
                    errors.append(f"{filename}:L{line_no}: empty column {col_idx}")
            goblin_key = compact_text(unescape_cell(cells[0]))
            if goblin_key in seen_goblins:
                errors.append(
                    f"{filename}:L{line_no}: duplicate goblin key (same as L{seen_goblins[goblin_key]})"
                )
            else:
                seen_goblins[goblin_key] = line_no
            if "给人：" not in cells[3] or "给 AI：" not in cells[3]:
                errors.append(f"{filename}:L{line_no}: column 4 must contain both '给人：' and '给 AI：'")
            for col_idx in (1, 3):  # col 2 (术语) and col 4 (落地说法)
                banned = find_banned_buzzword(cells[col_idx], buzzwords)
                if banned:
                    errors.append(
                        f"{filename}:L{line_no}: banned buzzword '{banned}' in column {col_idx + 1}"
                    )
        print(f"  {filename}: {len(rows)} rows")

    personal_path = refs_dir / personal_file
    if not personal_path.is_file():
        errors.append(f"MISSING {personal_file}")
    else:
        try:
            text = personal_path.read_text(encoding="utf-8")
        except UnicodeDecodeError as exc:
            errors.append(f"{personal_file}: invalid UTF-8 ({exc})")
            text = ""
        if not any(is_separator_row(line) for line in text.splitlines()):
            errors.append(f"{personal_file}: missing Markdown table header separator")
        else:
            personal_rows = iter_table_data_rows(personal_path)
            for line_no, _raw, cells in personal_rows:
                if len(cells) != 5:
                    errors.append(
                        f"{personal_file}:L{line_no}: expected 5 columns, got {len(cells)}"
                    )
                    continue
                p_domain = unescape_cell(cells[1])
                if p_domain not in valid_slugs:
                    errors.append(
                        f"{personal_file}:L{line_no}: invalid domain '{p_domain}'"
                    )
                for col_idx in (3, 4):  # col 4 (term) and col 5 (note)
                    banned = find_banned_buzzword(cells[col_idx], buzzwords)
                    if banned:
                        errors.append(
                            f"{personal_file}:L{line_no}: banned buzzword '{banned}' in column {col_idx + 1}"
                        )
            print(f"  {personal_file}: {len(personal_rows)} rows")

    # Cross-file SSOT check against sibling SKILL.md when present.
    skill_md_path = refs_dir.parent / "SKILL.md"
    if skill_md_path.is_file():
        skill_text = skill_md_path.read_text(encoding="utf-8")
        for filename in expected_domains:
            if filename not in skill_text:
                errors.append(f"SKILL.md: missing reference to domain file '{filename}'")
        for verb_item in catalog["steering_verbs"]:
            if verb_item["verb"] not in skill_text:
                errors.append(f"SKILL.md: missing steering verb '{verb_item['verb']}'")
        for qm in catalog.get("quick_modes", []):
            if qm["label"] not in skill_text:
                errors.append(f"SKILL.md: missing quick mode '{qm['label']}'")

    # Optional byte-exact sync check against an installed skill directory.
    if sync_dir is not None:
        resolved_sync = sync_dir.resolve()
        repo_root = refs_dir.parent
        rel_files = [
            Path("SKILL.md"),
            Path("scripts") / "lexicon.py",
            Path("references") / CATALOG_FILENAME,
            *[Path("references") / name for name in expected_domains],
        ]
        mismatches = 0
        for rel in rel_files:
            src = repo_root / rel
            dst = resolved_sync / rel
            if not src.is_file():
                errors.append(f"SYNC source missing: {rel}")
                mismatches += 1
            elif not dst.is_file():
                errors.append(f"SYNC target missing: {dst}")
                mismatches += 1
            elif src.read_bytes() != dst.read_bytes():
                errors.append(f"SYNC drift: {rel} differs from {dst}")
                mismatches += 1
        if mismatches == 0:
            print(f"  sync ({resolved_sync}): OK ({len(rel_files)} files)")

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

    p_search = sub.add_parser("search", help="Search lexicon table rows and steering verbs.")
    p_search.add_argument("query", help="Keyword(s) to match.")
    p_search.add_argument("--domain", default=None, help="Optional domain file slug.")
    p_search.add_argument("--limit", type=int, default=8, help="Max results (0 for unlimited).")
    p_search.add_argument("--json", action="store_true", help="Emit JSON array of hits.")
    p_search.add_argument(
        "--envelope",
        action="store_true",
        help="Emit JSON object with ambiguity_hint, distinct_domains, matched_verbs, and hits.",
    )

    p_append = sub.add_parser("append", help="Append or upsert a confirmed entry in personal-lexicon.md.")
    p_append.add_argument("--goblin", required=True, help="Original vague phrasing.")
    p_append.add_argument("--term", required=True, help="Precise target term.")
    p_append.add_argument("--domain", required=True, help="Domain slug or 'general'.")
    p_append.add_argument("--note", default="-", help="Distinction anchor or usage note.")
    p_append.add_argument("--date", default=None, help="Optional date (YYYY-MM-DD).")
    p_append.add_argument(
        "--upsert",
        action="store_true",
        help="Update the existing row in place if the same --goblin already exists.",
    )

    p_delete = sub.add_parser("delete", help="Delete an entry from personal-lexicon.md.")
    p_delete.add_argument("--line", type=int, default=None, help="1-based line number to remove.")
    p_delete.add_argument("--goblin", default=None, help="Original vague phrasing to match.")
    p_delete.add_argument("--term", default=None, help="Optional exact term filter when matching --goblin.")

    p_check = sub.add_parser("check", help="Validate catalog.json, domain lexicons, personal-lexicon.md, and SKILL.md.")
    p_check.add_argument(
        "--sync-dir",
        type=Path,
        default=None,
        help="Optional installed skill directory to verify byte-exact sync against.",
    )
    return parser


def _configure_stdio_utf8() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8")
            except (OSError, ValueError):
                pass


def main(argv: list[str] | None = None) -> int:
    _configure_stdio_utf8()
    parser = build_parser()
    args = parser.parse_args(argv)
    refs_dir = args.refs_dir.resolve()

    if args.command == "search":
        return cmd_search(
            refs_dir,
            args.query,
            args.domain,
            limit=args.limit,
            as_json=args.json,
            as_envelope=args.envelope,
        )
    if args.command == "append":
        return cmd_append(
            refs_dir,
            args.goblin,
            args.term,
            args.domain,
            args.note,
            args.date,
            upsert=args.upsert,
        )
    if args.command == "delete":
        return cmd_delete(refs_dir, line_no=args.line, goblin=args.goblin, term=args.term)
    if args.command == "check":
        return cmd_check(refs_dir, sync_dir=args.sync_dir)
    parser.error(f"Unknown command: {args.command}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())

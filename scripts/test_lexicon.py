#!/usr/bin/env python3
"""Unit tests for lexicon.py (stdlib unittest, isolated temp directories)."""

from __future__ import annotations

import contextlib
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import lexicon  # noqa: E402


def run_cli(*args: str) -> tuple[int, str, str]:
    stdout = io.StringIO()
    stderr = io.StringIO()
    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
        code = lexicon.main(list(args))
    return code, stdout.getvalue(), stderr.getvalue()


def copy_catalog(refs_dir: Path) -> None:
    shutil.copy2(lexicon.DEFAULT_REFS_DIR / lexicon.CATALOG_FILENAME, refs_dir / lexicon.CATALOG_FILENAME)


def write_domain_file(
    path: Path,
    row_count: int = 10,
    term_override: str = "术语A",
    *,
    include_ai_prefix: bool = True,
    duplicate_goblin: bool = False,
) -> None:
    lines = [
        "# 测试领域 逆向体感词典",
        "",
        "| 哥布林语 / 模糊体感 | 背后可能的精准维度与术语 | 区分锚点 | 落地说法 |",
        "| --- | --- | --- | --- |",
    ]
    for i in range(row_count):
        goblin = "原话重复" if (duplicate_goblin and i in (0, 1)) else f"原话{i}"
        col4 = f"给人：说法{i}。给 AI：约束{i}。" if include_ai_prefix else f"给人：说法{i}。"
        lines.append(f"| {goblin} | {term_override} | 区分{i} | {col4} |")
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(lines) + "\n")


def write_personal_file(path: Path) -> None:
    content = (
        "# 个人表达盲区词典\n\n"
        "| 日期 | 领域 | 我的哥布林语 / 原话 | 精准术语 | 区分锚点 / 适用场景 |\n"
        "| --- | --- | --- | --- | --- |\n"
    )
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(content)


class TestLexicon(unittest.TestCase):
    def test_real_references_check_passes(self) -> None:
        code, out, err = run_cli("check")
        self.assertEqual(code, 0, msg=f"stdout={out}\nstderr={err}")
        self.assertIn("OK", out)

    def test_check_fails_on_missing_or_short_domain_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            refs = Path(tmp)
            copy_catalog(refs)
            write_personal_file(refs / lexicon.PERSONAL_LEXICON)
            for idx, filename in enumerate(lexicon.EXPECTED_DOMAINS[:-1]):
                write_domain_file(refs / filename, row_count=5 if idx == 0 else 10)
            code, _out, err = run_cli("--refs-dir", str(refs), "check")
            self.assertEqual(code, 1)
            self.assertIn(f"MISSING {lexicon.EXPECTED_DOMAINS[-1]}", err)
            self.assertIn("only 5 table row(s)", err)

    def test_check_fails_on_missing_catalog(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            refs = Path(tmp)
            write_personal_file(refs / lexicon.PERSONAL_LEXICON)
            for filename in lexicon.EXPECTED_DOMAINS:
                write_domain_file(refs / filename, row_count=10)
            code, _out, err = run_cli("--refs-dir", str(refs), "check")
            self.assertEqual(code, 1)
            self.assertIn("MISSING catalog.json", err)

    def test_check_fails_on_missing_ai_prefix_and_duplicate_goblin(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            refs = Path(tmp)
            copy_catalog(refs)
            write_personal_file(refs / lexicon.PERSONAL_LEXICON)
            for idx, filename in enumerate(lexicon.EXPECTED_DOMAINS):
                write_domain_file(
                    refs / filename,
                    row_count=10,
                    include_ai_prefix=(idx != 0),
                    duplicate_goblin=(idx == 1),
                )
            code, _out, err = run_cli("--refs-dir", str(refs), "check")
            self.assertEqual(code, 1)
            self.assertIn("must contain both '给人：' and '给 AI：'", err)
            self.assertIn("duplicate goblin key", err)

    def test_check_fails_on_banned_buzzword_in_term_column(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            refs = Path(tmp)
            copy_catalog(refs)
            write_personal_file(refs / lexicon.PERSONAL_LEXICON)
            for idx, filename in enumerate(lexicon.EXPECTED_DOMAINS):
                term = "业务赋能" if idx == 0 else "清晰术语"
                write_domain_file(refs / filename, row_count=10, term_override=term)
            code, _out, err = run_cli("--refs-dir", str(refs), "check")
            self.assertEqual(code, 1)
            self.assertIn("banned buzzword '赋能'", err)

    def test_search_cross_domain_and_domain_filter(self) -> None:
        code, out, err = run_cli("search", "发闷")
        self.assertEqual(code, 0, msg=err)
        self.assertIn("ui-visual-design.md", out)
        self.assertIn("audio-sound-mix.md", out)

        code2, out2, err2 = run_cli("search", "发闷", "--domain", "audio-sound-mix")
        self.assertEqual(code2, 0, msg=err2)
        self.assertIn("audio-sound-mix.md", out2)
        self.assertNotIn("ui-visual-design.md", out2)

    def test_search_envelope_ambiguity_and_steering_verbs(self) -> None:
        code, out, err = run_cli("search", "发闷", "--envelope")
        self.assertEqual(code, 0, msg=err)
        env = json.loads(out)
        self.assertEqual(env["ambiguity_hint"], "high")
        self.assertIn("ui-visual-design", env["distinct_domains"])
        self.assertIn("audio-sound-mix", env["distinct_domains"])
        self.assertEqual(env["hits"][0]["domain_slug"] in ("ui-visual-design", "audio-sound-mix"), True)
        self.assertTrue(env["hits"][0]["human_phrase"])
        self.assertTrue(env["hits"][0]["ai_phrase"])

        vcode, vout, verr = run_cli("search", "帮我左移校验一下", "--envelope")
        self.assertEqual(vcode, 0, msg=verr)
        venv = json.loads(vout)
        self.assertEqual([v["verb"] for v in venv["matched_verbs"]], ["左移校验"])

        ncode, nout, nerr = run_cli("search", "delegate navigate", "--envelope")
        self.assertEqual(ncode, 0, msg=nerr)
        nenv = json.loads(nout)
        self.assertEqual(nenv["matched_verbs"], [])

    def test_append_guards_upsert_and_delete(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            refs = Path(tmp)
            copy_catalog(refs)
            personal = refs / lexicon.PERSONAL_LEXICON
            write_personal_file(personal)

            # Invalid domain rejected.
            bad_dom, _o, bad_dom_err = run_cli(
                "--refs-dir",
                str(refs),
                "append",
                "--goblin",
                "太乱",
                "--term",
                "视觉降噪 (Declutter)",
                "--domain",
                "ui-design-typo",
            )
            self.assertEqual(bad_dom, 1)
            self.assertIn("invalid --domain", bad_dom_err)

            # Banned buzzword in --note rejected.
            bad_note, _o, bad_note_err = run_cli(
                "--refs-dir",
                str(refs),
                "append",
                "--goblin",
                "要更顺手",
                "--term",
                "降低操作摩擦 (Low Friction)",
                "--domain",
                "product-workflow",
                "--note",
                "打造业务闭环",
            )
            self.assertEqual(bad_note, 1)
            self.assertIn("闭环", bad_note_err)

            # Normal append with pipe escaping.
            code, out, err = run_cli(
                "--refs-dir",
                str(refs),
                "append",
                "--goblin",
                "这东西 | 太晃眼",
                "--term",
                "过冲阻尼 (Overshoot)",
                "--domain",
                "ui-visual-design",
                "--note",
                "动效落位弹性过头",
                "--date",
                "2026-12-23",
            )
            self.assertEqual(code, 0, msg=err)
            self.assertIn("Appended", out)
            content = personal.read_text(encoding="utf-8")
            self.assertIn(r"这东西 \| 太晃眼", content)

            rows = lexicon.iter_table_data_rows(personal)
            self.assertEqual(len(rows), 1)
            self.assertEqual(len(rows[0][2]), 5)

            # Duplicate entry without --upsert rejected.
            dup_code, _dup_out, dup_err = run_cli(
                "--refs-dir",
                str(refs),
                "append",
                "--goblin",
                "这东西 | 太晃眼",
                "--term",
                "过冲阻尼 (Overshoot)",
                "--domain",
                "ui-visual-design",
                "--note",
                "重复",
            )
            self.assertEqual(dup_code, 1)
            self.assertIn("duplicate", dup_err)

            # --upsert updates existing row in place.
            up_code, up_out, up_err = run_cli(
                "--refs-dir",
                str(refs),
                "append",
                "--goblin",
                "这东西 | 太晃眼",
                "--term",
                "阻尼过冲 (Damping Overshoot)",
                "--domain",
                "ui-visual-design",
                "--note",
                "已修订锚点",
                "--date",
                "2026-12-24",
                "--upsert",
            )
            self.assertEqual(up_code, 0, msg=up_err)
            self.assertIn("Updated", up_out)
            rows_after_up = lexicon.iter_table_data_rows(personal)
            self.assertEqual(len(rows_after_up), 1)
            self.assertEqual(rows_after_up[0][2][3], "阻尼过冲 (Damping Overshoot)")
            self.assertEqual(rows_after_up[0][2][4], "已修订锚点")

            # Banned buzzword in --term rejected.
            bad_code, _bad_out, bad_err = run_cli(
                "--refs-dir",
                str(refs),
                "append",
                "--goblin",
                "要有个发力点",
                "--term",
                "核心抓手",
                "--domain",
                "product-workflow",
            )
            self.assertEqual(bad_code, 1)
            self.assertIn("抓手", bad_err)

            # Delete by goblin.
            del_code, del_out, del_err = run_cli(
                "--refs-dir",
                str(refs),
                "delete",
                "--goblin",
                "这东西 | 太晃眼",
            )
            self.assertEqual(del_code, 0, msg=del_err)
            self.assertIn("Deleted", del_out)
            self.assertEqual(len(lexicon.iter_table_data_rows(personal)), 0)

            # Delete missing entry fails.
            miss_code, _mo, miss_err = run_cli("--refs-dir", str(refs), "delete", "--line", "999")
            self.assertEqual(miss_code, 1)
            self.assertIn("no matching entry", miss_err)

            # Append and delete by line number.
            run_cli(
                "--refs-dir",
                str(refs),
                "append",
                "--goblin",
                "测试删除行",
                "--term",
                "清晰术语 (Clear Term)",
                "--domain",
                "general",
                "--date",
                "2026-12-23",
            )
            r_line = lexicon.iter_table_data_rows(personal)[0][0]
            del_l_code, _dlo, del_l_err = run_cli("--refs-dir", str(refs), "delete", "--line", str(r_line))
            self.assertEqual(del_l_code, 0, msg=del_l_err)
            self.assertEqual(len(lexicon.iter_table_data_rows(personal)), 0)

    def test_colloquial_variant_retrieval(self) -> None:
        expectations = [
            ("太拖", "video-motion-editing.md"),
            ("心里虚", "software-architecture.md"),
            ("不高级", "ui-visual-design.md"),
            ("看着别扭", "ui-visual-design.md"),
            ("看着别扭", "photography-lighting-prompt.md"),
            ("看着别扭", "communication-cognition-decision.md"),
            ("老漏步骤", "product-workflow.md"),
            ("一眼AI假", "photography-lighting-prompt.md"),
            ("总感觉哪不对劲", "writing-narrative-logic.md"),
            ("听着扎耳", "audio-sound-mix.md"),
            ("聊长了变笨", "ai-agent-engineering.md"),
            ("越改越烂", "ai-agent-engineering.md"),
            ("顺手全改了", "ai-agent-engineering.md"),
            ("老顺着夸我", "ai-agent-engineering.md"),
        ]
        for query, expected_file in expectations:
            code, out, err = run_cli("search", query)
            self.assertEqual(code, 0, msg=f"query={query} err={err}")
            self.assertIn(expected_file, out, msg=f"query={query} missing {expected_file}: {out}")

    def test_cross_domain_and_negative_precision(self) -> None:
        code, out, err = run_cli("search", "太散")
        self.assertEqual(code, 0, msg=err)
        for domain_file in (
            "ui-visual-design.md",
            "writing-narrative-logic.md",
            "photography-lighting-prompt.md",
        ):
            self.assertIn(domain_file, out, msg=f"太散 missing {domain_file}: {out}")

        for neg in ("量子力学隧穿效应", "红烧肉太咸了", "房贷等额本息"):
            ncode, nout, nerr = run_cli("search", neg)
            self.assertEqual(ncode, 0, msg=nerr)
            self.assertEqual(nout.strip(), "No matches found.", msg=f"false positive for {neg}: {nout}")

    def test_search_limit_and_json(self) -> None:
        code, out, err = run_cli("search", "别扭", "--limit", "2", "--json")
        self.assertEqual(code, 0, msg=err)
        items = json.loads(out)
        self.assertEqual(len(items), 2)
        for key in ("tier", "score", "file", "line", "domain_slug", "human_phrase", "ai_phrase"):
            self.assertIn(key, items[0])

    def test_personal_lexicon_stem_fuzzy_and_priority(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            refs = Path(tmp)
            copy_catalog(refs)
            personal = refs / lexicon.PERSONAL_LEXICON
            write_personal_file(personal)
            ui_file = refs / "ui-visual-design.md"
            lines = [
                "# UI 逆向词典",
                "",
                "| 哥布林语 / 模糊体感 | 背后可能的精准维度与术语 | 区分锚点 | 落地说法 |",
                "| --- | --- | --- | --- |",
                "| 动起来很僵 / 晃眼 | 缓动生硬（Linear Easing） | 匀速直线启停 | 给人：生硬。给 AI：改用 ease-out |",
            ]
            with ui_file.open("w", encoding="utf-8", newline="\n") as fh:
                fh.write("\n".join(lines) + "\n")

            app_code, _app_out, app_err = run_cli(
                "--refs-dir",
                str(refs),
                "append",
                "--goblin",
                "这东西太晃眼",
                "--term",
                "阻尼过冲 (Overshoot)",
                "--domain",
                "ui-visual-design",
                "--note",
                "个人常用表述",
                "--date",
                "2026-12-23",
            )
            self.assertEqual(app_code, 0, msg=app_err)

            for query in ("晃眼", "有点晃眼"):
                scode, sout, serr = run_cli("--refs-dir", str(refs), "search", query, "--json")
                self.assertEqual(scode, 0, msg=serr)
                hits = json.loads(sout)
                self.assertGreaterEqual(len(hits), 2, msg=f"query={query} hits={hits}")
                self.assertEqual(hits[0]["file"], lexicon.PERSONAL_LEXICON)
                self.assertGreater(hits[0]["score"], hits[1]["score"])

    def test_buzzword_granularity_blocked_but_film_grain_allowed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            refs = Path(tmp)
            copy_catalog(refs)
            write_personal_file(refs / lexicon.PERSONAL_LEXICON)
            bad_code, _bad_out, bad_err = run_cli(
                "--refs-dir",
                str(refs),
                "append",
                "--goblin",
                "不够细",
                "--term",
                "颗粒度对齐",
                "--domain",
                "product-workflow",
            )
            self.assertEqual(bad_code, 1)
            self.assertIn("颗粒度", bad_err)

            ok_code, _ok_out, ok_err = run_cli(
                "--refs-dir",
                str(refs),
                "append",
                "--goblin",
                "想要电影质感",
                "--term",
                "胶片颗粒 (Film Grain)",
                "--domain",
                "photography-lighting-prompt",
            )
            self.assertEqual(ok_code, 0, msg=ok_err)

    def test_check_sync_dir_detects_drift(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sync = Path(tmp)
            repo_root = lexicon.DEFAULT_REFS_DIR.parent
            shutil.copy2(repo_root / "SKILL.md", sync / "SKILL.md")
            (sync / "scripts").mkdir()
            shutil.copy2(repo_root / "scripts" / "lexicon.py", sync / "scripts" / "lexicon.py")
            (sync / "references").mkdir()
            copy_catalog(sync / "references")
            for name in lexicon.EXPECTED_DOMAINS:
                shutil.copy2(lexicon.DEFAULT_REFS_DIR / name, sync / "references" / name)
            ok_code, ok_out, ok_err = run_cli("check", "--sync-dir", str(sync))
            self.assertEqual(ok_code, 0, msg=ok_err)
            self.assertIn("sync", ok_out)

            # Mutate one file to confirm drift detection fails.
            (sync / "SKILL.md").write_text("# drifted\n", encoding="utf-8")
            bad_code, _bo, bad_err = run_cli("check", "--sync-dir", str(sync))
            self.assertEqual(bad_code, 1)
            self.assertIn("SYNC drift", bad_err)

    def test_check_fails_gracefully_on_invalid_catalog_schema_and_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            refs = Path(tmp)
            write_personal_file(refs / lexicon.PERSONAL_LEXICON)
            for filename in lexicon.EXPECTED_DOMAINS:
                write_domain_file(refs / filename, row_count=10)

            (refs / lexicon.CATALOG_FILENAME).write_text("{}", encoding="utf-8")
            code, _out, err = run_cli("--refs-dir", str(refs), "check")
            self.assertEqual(code, 1)
            self.assertIn("invalid catalog", err)

            (refs / lexicon.CATALOG_FILENAME).write_text("{broken", encoding="utf-8")
            code2, _out2, err2 = run_cli("--refs-dir", str(refs), "check")
            self.assertEqual(code2, 1)
            self.assertIn("invalid catalog", err2)

    def test_check_accepts_aligned_separator_row(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            refs = Path(tmp)
            copy_catalog(refs)
            for filename in lexicon.EXPECTED_DOMAINS:
                write_domain_file(refs / filename, row_count=10)
            personal = refs / lexicon.PERSONAL_LEXICON
            personal.write_text(
                "# 个人词典\n\n"
                "| 日期 | 领域 | 我的哥布林语 / 原话 | 精准术语 | 区分锚点 / 适用场景 |\n"
                "| :--- | :--- | :--- | :--- | :--- |\n",
                encoding="utf-8",
            )
            code, out, err = run_cli("--refs-dir", str(refs), "check")
            self.assertEqual(code, 0, msg=f"stdout={out}\nstderr={err}")

    def test_search_ambiguity_computed_before_limit(self) -> None:
        code, out, err = run_cli("search", "发闷", "--limit", "1", "--envelope")
        self.assertEqual(code, 0, msg=err)
        env = json.loads(out)
        self.assertEqual(len(env["hits"]), 1)
        self.assertEqual(env["ambiguity_hint"], "high")
        self.assertIn("ui-visual-design", env["distinct_domains"])
        self.assertIn("audio-sound-mix", env["distinct_domains"])

    def test_append_rejects_bad_date_and_inserts_inside_table_with_footer(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            refs = Path(tmp)
            copy_catalog(refs)
            personal = refs / lexicon.PERSONAL_LEXICON
            personal.write_text(
                "# 个人词典\n\n"
                "| 日期 | 领域 | 我的哥布林语 / 原话 | 精准术语 | 区分锚点 / 适用场景 |\n"
                "| --- | --- | --- | --- | --- |\n"
                "\n"
                "<!-- footer note -->\n",
                encoding="utf-8",
            )
            bad_code, _bo, bad_err = run_cli(
                "--refs-dir",
                str(refs),
                "append",
                "--goblin",
                "太乱",
                "--term",
                "视觉降噪 (Declutter)",
                "--domain",
                "ui-visual-design",
                "--date",
                "2026-01-01 | injected",
            )
            self.assertEqual(bad_code, 1)
            self.assertIn("invalid --date", bad_err)

            ok_code, _oo, ok_err = run_cli(
                "--refs-dir",
                str(refs),
                "append",
                "--goblin",
                "太乱",
                "--term",
                "视觉降噪 (Declutter)",
                "--domain",
                "ui-visual-design",
                "--date",
                "2026-12-23",
            )
            self.assertEqual(ok_code, 0, msg=ok_err)
            rows = lexicon.iter_table_data_rows(personal)
            self.assertEqual(len(rows), 1)
            self.assertIn("<!-- footer note -->", personal.read_text(encoding="utf-8"))

    def test_delete_rejects_stale_line_with_mismatched_goblin(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            refs = Path(tmp)
            copy_catalog(refs)
            personal = refs / lexicon.PERSONAL_LEXICON
            write_personal_file(personal)
            run_cli(
                "--refs-dir",
                str(refs),
                "append",
                "--goblin",
                "条目一",
                "--term",
                "术语一 (Term A)",
                "--domain",
                "general",
                "--date",
                "2026-12-23",
            )
            line_no = lexicon.iter_table_data_rows(personal)[0][0]
            code, _out, err = run_cli(
                "--refs-dir",
                str(refs),
                "delete",
                "--line",
                str(line_no),
                "--goblin",
                "别的条目",
            )
            self.assertEqual(code, 1)
            self.assertIn("stale line", err)
            self.assertEqual(len(lexicon.iter_table_data_rows(personal)), 1)

    def test_catalog_quick_modes_schema_validation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            refs = Path(tmp)
            write_personal_file(refs / lexicon.PERSONAL_LEXICON)
            for filename in lexicon.EXPECTED_DOMAINS:
                write_domain_file(refs / filename, row_count=10)
            copy_catalog(refs)

            ok_code, _ok_out, ok_err = run_cli("--refs-dir", str(refs), "check")
            self.assertEqual(ok_code, 0, msg=ok_err)

            cat_path = refs / lexicon.CATALOG_FILENAME
            cat = json.loads(cat_path.read_text(encoding="utf-8"))
            cat["quick_modes"] = []
            cat_path.write_text(json.dumps(cat, ensure_ascii=False), encoding="utf-8")
            bad_code1, _o1, bad_err1 = run_cli("--refs-dir", str(refs), "check")
            self.assertEqual(bad_code1, 1)
            self.assertIn("invalid catalog.json", bad_err1)

            cat["quick_modes"] = [{"id": "x", "label": "缺字段", "hint": "h", "pill_label": "p"}]
            cat_path.write_text(json.dumps(cat, ensure_ascii=False), encoding="utf-8")
            bad_code2, _o2, bad_err2 = run_cli("--refs-dir", str(refs), "check")
            self.assertEqual(bad_code2, 1)
            self.assertIn("invalid catalog.json", bad_err2)


if __name__ == "__main__":
    unittest.main()

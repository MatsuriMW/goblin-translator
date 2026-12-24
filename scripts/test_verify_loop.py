#!/usr/bin/env python3
"""Unit tests for scripts/verify-loop.py."""
from __future__ import annotations

import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT_PATH = Path(__file__).resolve().parent / "verify-loop.py"
SPEC = importlib.util.spec_from_file_location("verify_loop", SCRIPT_PATH)
assert SPEC and SPEC.loader
verify_loop = importlib.util.module_from_spec(SPEC)
sys.modules["verify_loop"] = verify_loop
SPEC.loader.exec_module(verify_loop)


class VerifyLoopTests(unittest.TestCase):
    def test_parse_status_porcelain(self) -> None:
        parsed = verify_loop.parse_status_porcelain(
            "\n".join([
                " M scripts/lexicon.py",
                "M  SKILL.md",
                "R  references/old.md -> references/new.md",
                "?? scripts/verify-loop.py",
            ])
        )
        self.assertTrue(parsed["has_changes"])
        self.assertTrue(parsed["has_staged"])
        self.assertEqual(parsed["untracked"], ["scripts/verify-loop.py"])
        self.assertEqual(
            parsed["changed"],
            ["SKILL.md", "references/new.md", "scripts/lexicon.py", "scripts/verify-loop.py"],
        )

    def test_diff_routing_rules(self) -> None:
        catalog_plan = verify_loop.plan_verification(changed_files=["references/catalog.json"], mode="fast")
        self.assertTrue(catalog_plan["flags"]["parity_required"])
        self.assertEqual(
            [s["id"] for s in catalog_plan["steps"]],
            ["lexicon-check", "python-tests", "retrieval-benchmark", "plugin-test"],
        )

        plugin_plan = verify_loop.plan_verification(changed_files=["plugin/src/search-engine.mjs"], mode="fast")
        self.assertEqual([s["id"] for s in plugin_plan["steps"]], ["plugin-build", "plugin-test"])

        docs_plan = verify_loop.plan_verification(changed_files=["README.md"], mode="fast")
        self.assertEqual([s["id"] for s in docs_plan["steps"]], ["docs-only"])
        self.assertIsNotNone(docs_plan["steps"][0]["skipReason"])

        fallback = verify_loop.plan_verification(changed_files=["weird.conf"], mode="fast")
        self.assertTrue(fallback["flags"]["fallback_used"])
        self.assertEqual(fallback["unmappedFiles"], ["weird.conf"])
        self.assertIn("plugin-test", [s["id"] for s in fallback["steps"]])

        full_plan = verify_loop.plan_verification(changed_files=["SKILL.md"], mode="full", has_staged=True)
        self.assertEqual(
            [s["id"] for s in full_plan["steps"]],
            [
                "lexicon-check",
                "python-tests",
                "retrieval-benchmark",
                "plugin-build",
                "plugin-test",
                "git-diff-check",
                "git-diff-cached-check",
            ],
        )

    def test_parse_retrieval_metrics(self) -> None:
        sample = "\n".join([
            "  [PASS   ] C01 太拖 -> top5=['ui-visual-design.md']",
            "Summary:",
            "  Passed cases:               35/35",
            "  positive_hit_rate:          100.0%",
            "  domain_recall_at_5:         100.0%",
            "  cross_domain_complete_rate: 100.0%",
            "  verb_hit_rate:              100.0%",
            "  negative_fp_rate:           0.0%",
        ])
        metrics = verify_loop.parse_retrieval_metrics(sample)
        self.assertIsNotNone(metrics)
        assert metrics is not None
        self.assertEqual(metrics["passed"], 35)
        self.assertEqual(metrics["total"], 35)
        self.assertEqual(metrics["positive_hit_rate"], "100.0%")
        self.assertEqual(metrics["domain_recall_at_5"], "100.0%")
        self.assertEqual(metrics["negative_fp_rate"], "0.0%")
        self.assertIsNone(verify_loop.parse_retrieval_metrics("no summary here"))

    def test_extract_top_errors_strips_ansi_and_skips_unittest_wrappers(self) -> None:
        sample = "\n".join([
            "----------------------------------------------------------------------",
            "Ran 20 tests in 0.05s",
            "FAILED (failures=1)",
            "FAIL: test_parity \x1b[31mboom\x1b[0m",
            "AssertionError: expected 35/35",
        ])
        errors = verify_loop.extract_top_errors(sample)
        self.assertEqual(len(errors), 2)
        self.assertNotIn("\x1b", errors[0])
        self.assertIn("FAIL: test_parity", errors[0])
        self.assertIn("AssertionError: expected 35/35", errors[1])

    def test_prune_old_verify_dirs_keeps_newest(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            for idx in range(5):
                d = base / f"goblin-translator-verify-run-{idx}"
                d.mkdir()
                ts = 1_700_000_000 + idx * 10
                os.utime(d, (ts, ts))
            removed = verify_loop.prune_old_verify_dirs(base, keep=2)
            self.assertEqual(removed, 3)
            self.assertEqual(
                sorted(p.name for p in base.iterdir()),
                ["goblin-translator-verify-run-3", "goblin-translator-verify-run-4"],
            )

    def test_dirty_on_default_branch_and_union_diff(self) -> None:
        dirty_main = verify_loop.plan_verification(
            changed_files=["SKILL.md"],
            mode="fast",
            branch="main",
            has_worktree_changes=True,
        )
        self.assertTrue(dirty_main["flags"]["dirty_on_default_branch"])

        dirty_feat = verify_loop.plan_verification(
            changed_files=["SKILL.md"],
            mode="fast",
            branch="feat/add-verify-loop-skill",
            has_worktree_changes=True,
        )
        self.assertFalse(dirty_feat["flags"]["dirty_on_default_branch"])

        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)

            def git(*args: str) -> None:
                res = subprocess.run(
                    ["git", *args],
                    cwd=repo,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    check=False,
                )
                self.assertEqual(res.returncode, 0, f"git {' '.join(args)} failed: {res.stderr or res.stdout}")

            git("init", "-b", "main")
            git("config", "user.email", "test@example.com")
            git("config", "user.name", "Test")
            (repo / "README.md").write_text("base\n", encoding="utf-8")
            git("add", "README.md")
            git("commit", "-m", "base")

            git("checkout", "-b", "feat/x")
            (repo / "SKILL.md").write_text("skill\n", encoding="utf-8")
            git("add", "SKILL.md")
            git("commit", "-m", "add skill")

            (repo / "README.md").write_text("dirty\n", encoding="utf-8")

            union_info = verify_loop.collect_git_changes(repo, None)
            self.assertEqual(union_info["diffBase"], "main...HEAD+worktree")
            self.assertTrue(union_info["hasWorktreeChanges"])
            self.assertEqual(union_info["changedFiles"], ["README.md", "SKILL.md"])

            wt_info = verify_loop.collect_git_changes(repo, None, worktree_only=True)
            self.assertEqual(wt_info["diffBase"], "HEAD+worktree")
            self.assertEqual(wt_info["changedFiles"], ["README.md"])

    def test_ci_workflow_delegates_to_verify_loop_full(self) -> None:
        root = Path(__file__).resolve().parent.parent
        ci_text = (root / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
        self.assertIn("fetch-depth: 0", ci_text)
        self.assertIn("python3 scripts/verify-loop.py --mode full", ci_text)


if __name__ == "__main__":
    unittest.main()

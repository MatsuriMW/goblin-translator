import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";
import { createLexiconBridge } from "../src/lexicon-bridge.mjs";

const CANONICAL_SKILL_DIR = path.resolve(
  path.dirname(fileURLToPath(import.meta.url)),
  "../.."
);
const LEXICON_SCRIPT = path.join(CANONICAL_SKILL_DIR, "scripts", "lexicon.py");
const RETRIEVAL_CASES_PATH = path.join(CANONICAL_SKILL_DIR, "evals", "retrieval_cases.json");

test("Python lexicon.py and JS search-engine produce identical results on all retrieval cases", () => {
  const cases = JSON.parse(fs.readFileSync(RETRIEVAL_CASES_PATH, "utf8"));
  const bridge = createLexiconBridge({ skillDir: CANONICAL_SKILL_DIR });

  const pythonBin = process.platform === "win32" ? "python" : "python3";
  for (const item of cases) {
    const pyOut = execFileSync(
      pythonBin,
      [LEXICON_SCRIPT, "search", item.query, "--limit", "8", "--envelope"],
      {
        encoding: "utf8",
        windowsHide: true,
        env: { ...process.env, PYTHONUTF8: "1", PYTHONIOENCODING: "utf-8" },
      }
    );
    const pyEnv = JSON.parse(pyOut);
    const jsRes = bridge.searchLexicon({ query: item.query, limit: 8 });

    const pyHits = pyEnv.hits.map((h) => ({
      file: h.file,
      line: h.line,
      tier: h.tier,
      score: h.score,
    }));
    const jsHits = jsRes.hits.map((h) => ({
      file: h.file,
      line: h.line,
      tier: h.tier,
      score: h.score,
    }));

    assert.deepEqual(jsHits, pyHits, `Hits mismatch for ${item.id} (${item.query})`);
    assert.equal(
      jsRes.ambiguityHint,
      pyEnv.ambiguity_hint,
      `ambiguityHint mismatch for ${item.id} (${item.query})`
    );
    assert.deepEqual(
      jsRes.matchedVerbs.map((v) => v.id),
      pyEnv.matched_verbs.map((v) => v.id),
      `matchedVerbs mismatch for ${item.id} (${item.query})`
    );
  }
});

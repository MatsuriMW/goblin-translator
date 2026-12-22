import { execFile } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { promisify } from "node:util";
import {
  DOMAIN_BY_FILE,
  DOMAIN_BY_SLUG,
  DOMAINS,
  PERSONAL_FILE,
  PERSONAL_SLUG,
} from "./domains.mjs";

const execFileAsync = promisify(execFile);

function hasSkillLayout(dir) {
  return (
    Boolean(dir) &&
    fs.existsSync(path.join(dir, "references")) &&
    fs.existsSync(path.join(dir, "scripts", "lexicon.py"))
  );
}

export function resolveDefaultSkillDir() {
  const envDir = process.env.GOBLIN_TRANSLATOR_SKILL_DIR?.trim();
  if (envDir) return envDir;

  const home = os.homedir();
  const repoRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../..");
  const candidates = [
    path.join(home, ".config", "skillshare", "skills", "writing", "goblin-translator"),
    path.join(home, ".gemini", "config", "skills", "goblin-translator"),
    path.join(home, ".claude", "skills", "goblin-translator"),
    repoRoot,
  ];
  for (const candidate of candidates) {
    if (hasSkillLayout(candidate)) return candidate;
  }
  return candidates[0];
}

export const DEFAULT_SKILL_DIR = resolveDefaultSkillDir();

const UNESCAPED_PIPE_RE = /(?<!\\)\|/;
const SEP_ROW_RE = /^\|[\s:\-|]+\|$/;

function unescapeCell(value) {
  return String(value ?? "").replace(/\\\|/g, "|").trim();
}

function splitMarkdownRow(line) {
  const trimmed = line.trim();
  if (!trimmed.startsWith("|") || !trimmed.endsWith("|")) return null;
  const inner = trimmed.slice(1, -1);
  return inner.split(UNESCAPED_PIPE_RE).map((cell) => unescapeCell(cell));
}

function parseTableDataRows(content) {
  const lines = content.split(/\r?\n/);
  const rows = [];
  let sawSeparator = false;
  for (let i = 0; i < lines.length; i += 1) {
    const trimmed = lines[i].trim();
    if (!trimmed.startsWith("|")) {
      sawSeparator = false;
      continue;
    }
    if (SEP_ROW_RE.test(trimmed) && trimmed.includes("-")) {
      sawSeparator = true;
      continue;
    }
    if (!sawSeparator) continue;
    const cells = splitMarkdownRow(trimmed);
    if (cells) {
      rows.push({ line: i + 1, raw: trimmed, cells });
    }
  }
  return rows;
}

function splitHumanAndAi(cellText) {
  const text = String(cellText ?? "").trim();
  const aiIdx = text.indexOf("给 AI：");
  const humanIdx = text.indexOf("给人：");
  if (humanIdx === 0 && aiIdx > humanIdx) {
    return {
      humanPhrase: text.slice(3, aiIdx).trim().replace(/[。；;]+$/, ""),
      aiPhrase: text.slice(aiIdx + 5).trim(),
    };
  }
  if (aiIdx >= 0 && humanIdx < 0) {
    return {
      humanPhrase: "",
      aiPhrase: text.slice(aiIdx + 5).trim(),
    };
  }
  if (humanIdx >= 0 && aiIdx < 0) {
    return {
      humanPhrase: text.slice(humanIdx + 3).trim(),
      aiPhrase: "",
    };
  }
  return { humanPhrase: text, aiPhrase: text };
}

function rowToHit({ file, line, raw, cells, tier, score }) {
  const isPersonal = file === PERSONAL_FILE;
  if (isPersonal) {
    const date = cells[0] || "";
    const domainRaw = cells[1] || PERSONAL_SLUG;
    const goblin = cells[2] || "";
    const terms = cells[3] || "";
    const note = cells[4] || "";
    const matchedDomain = DOMAIN_BY_SLUG.get(domainRaw);
    return {
      id: `${file}:L${line}`,
      tier: tier || "exact",
      score: score ?? 125,
      file,
      domainSlug: PERSONAL_SLUG,
      domainLabel: matchedDomain ? `个人 · ${matchedDomain.shortLabel}` : "个人词典",
      line,
      goblin,
      terms,
      anchor: note === "-" ? `已沉淀的个人表达（${date}）` : note,
      humanPhrase: `${goblin} → ${terms}`,
      aiPhrase: `按用户已确认表达理解：「${goblin}」指 ${terms}${note && note !== "-" ? `（${note}）` : ""}。`,
      isPersonal: true,
      raw,
    };
  }

  const domain = DOMAIN_BY_FILE.get(file);
  const { humanPhrase, aiPhrase } = splitHumanAndAi(cells[3] || "");
  return {
    id: `${file}:L${line}`,
    tier: tier || "browse",
    score: score ?? 50,
    file,
    domainSlug: domain?.slug || file.replace(/\.md$/, ""),
    domainLabel: domain?.shortLabel || file.replace(/\.md$/, ""),
    line,
    goblin: cells[0] || "",
    terms: cells[1] || "",
    anchor: cells[2] || "",
    humanPhrase,
    aiPhrase,
    isPersonal: false,
    raw,
  };
}

export function createLexiconBridge({ skillDir = DEFAULT_SKILL_DIR } = {}) {
  const resolvedSkillDir = path.resolve(skillDir);
  const refsDir = path.join(resolvedSkillDir, "references");
  const scriptPath = path.join(resolvedSkillDir, "scripts", "lexicon.py");

  function readFileIfExists(filename) {
    const target = path.join(refsDir, filename);
    if (!fs.existsSync(target)) return null;
    return fs.readFileSync(target, "utf8");
  }

  function listPersonal() {
    const content = readFileIfExists(PERSONAL_FILE);
    if (!content) return [];
    return parseTableDataRows(content)
      .filter((r) => r.cells.length >= 4)
      .map((r) => ({
        line: r.line,
        date: r.cells[0] || "",
        domain: r.cells[1] || "",
        goblin: r.cells[2] || "",
        term: r.cells[3] || "",
        note: r.cells[4] || "",
      }))
      .reverse();
  }

  function browseLexicon(domainSlug, limit = 24) {
    const hits = [];
    if (domainSlug === PERSONAL_SLUG) {
      const content = readFileIfExists(PERSONAL_FILE);
      if (content) {
        for (const row of parseTableDataRows(content).reverse()) {
          if (row.cells.length >= 4) {
            hits.push(rowToHit({ file: PERSONAL_FILE, ...row, tier: "personal", score: 125 }));
          }
        }
      }
      return hits.slice(0, limit);
    }

    if (domainSlug) {
      const domain = DOMAIN_BY_SLUG.get(domainSlug);
      if (!domain) return [];
      const content = readFileIfExists(domain.file);
      if (!content) return [];
      for (const row of parseTableDataRows(content)) {
        if (row.cells.length === 4) {
          hits.push(rowToHit({ file: domain.file, ...row, tier: "browse", score: 60 }));
        }
      }
      return hits.slice(0, limit);
    }

    // Default overview: all personal entries first, then 2 top rows per domain.
    const personalContent = readFileIfExists(PERSONAL_FILE);
    if (personalContent) {
      for (const row of parseTableDataRows(personalContent).reverse()) {
        if (row.cells.length >= 4) {
          hits.push(rowToHit({ file: PERSONAL_FILE, ...row, tier: "personal", score: 125 }));
        }
      }
    }
    for (const domain of DOMAINS) {
      const content = readFileIfExists(domain.file);
      if (!content) continue;
      const rows = parseTableDataRows(content).slice(0, 2);
      for (const row of rows) {
        if (row.cells.length === 4) {
          hits.push(rowToHit({ file: domain.file, ...row, tier: "browse", score: 50 }));
        }
      }
    }
    return hits.slice(0, limit);
  }

  async function searchLexicon({ query = "", domain = "", limit = 12 } = {}) {
    const cleanQuery = String(query ?? "").trim();
    const cleanDomain = String(domain ?? "").trim();
    const safeLimit = Math.max(1, Math.min(40, Number(limit) || 12));

    if (!cleanQuery) {
      return browseLexicon(cleanDomain, cleanDomain ? 24 : 20);
    }

    if (cleanDomain === PERSONAL_SLUG) {
      const personalHits = browseLexicon(PERSONAL_SLUG, 50);
      const qLower = cleanQuery.toLowerCase();
      return personalHits
        .filter((h) =>
          `${h.goblin} ${h.terms} ${h.anchor}`.toLowerCase().includes(qLower)
        )
        .slice(0, safeLimit);
    }

    const args = [scriptPath, "--refs-dir", refsDir, "search", cleanQuery, "--json", "--limit", String(safeLimit)];
    if (cleanDomain && DOMAIN_BY_SLUG.has(cleanDomain)) {
      args.push("--domain", cleanDomain);
    }

    const { stdout } = await execFileAsync("python3", args, {
      encoding: "utf8",
      timeout: 5000,
    });
    const rawItems = JSON.parse(stdout || "[]");
    return rawItems.map((item) => {
      const cells = splitMarkdownRow(item.row) || [];
      return rowToHit({
        file: item.file,
        line: item.line,
        raw: item.row,
        cells,
        tier: item.tier,
        score: item.score,
      });
    });
  }

  async function appendPersonal({ goblin, term, domain, note = "-" }) {
    const cleanGoblin = String(goblin ?? "").trim();
    const cleanTerm = String(term ?? "").trim();
    const cleanDomain = String(domain ?? "").trim() || "general";
    const cleanNote = String(note ?? "").trim() || "-";

    if (!cleanGoblin || !cleanTerm) {
      return {
        ok: false,
        message: "请填写「我的原话」和「精准术语」。",
        personalEntries: listPersonal(),
      };
    }

    const args = [
      scriptPath,
      "--refs-dir",
      refsDir,
      "append",
      "--goblin",
      cleanGoblin,
      "--term",
      cleanTerm,
      "--domain",
      cleanDomain,
      "--note",
      cleanNote,
    ];

    try {
      const { stdout } = await execFileAsync("python3", args, {
        encoding: "utf8",
        timeout: 5000,
      });
      return {
        ok: true,
        message: stdout.trim() || `已收入个人词典：${cleanGoblin} → ${cleanTerm}`,
        personalEntries: listPersonal(),
      };
    } catch (err) {
      const stderr = String(err?.stderr || err?.message || "写入失败").trim();
      const friendly = stderr.replace(/^Error:\s*/i, "");
      return {
        ok: false,
        message: friendly,
        personalEntries: listPersonal(),
      };
    }
  }

  return {
    skillDir: resolvedSkillDir,
    refsDir,
    searchLexicon,
    appendPersonal,
    listPersonal,
  };
}

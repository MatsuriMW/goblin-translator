import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";
import {
  BANNED_BUZZWORDS,
  DOMAIN_BY_FILE,
  DOMAIN_BY_SLUG,
  DOMAINS,
  PERSONAL_FILE,
  PERSONAL_SLUG,
  STEERING_VERBS,
  VALID_DOMAIN_SLUGS,
} from "./domains.mjs";
import {
  computeAmbiguityHint,
  findBannedBuzzword,
  matchSteeringVerbs,
  parseTableDataRows,
  sanitizeCell,
  scoreRow,
  splitHumanAndAi,
  stripColloquial,
} from "./search-engine.mjs";

function hasSkillLayout(dir) {
  return Boolean(dir) && fs.existsSync(path.join(dir, "references"));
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

function atomicWriteUtf8(filePath, content) {
  const dir = path.dirname(filePath);
  const tmpPath = path.join(dir, `.${path.basename(filePath)}.${process.pid}.${Date.now()}.tmp`);
  try {
    fs.writeFileSync(tmpPath, content, "utf8");
    fs.renameSync(tmpPath, filePath);
  } catch (err) {
    try {
      if (fs.existsSync(tmpPath)) fs.unlinkSync(tmpPath);
    } catch {
      // Ignore cleanup error after original write error.
    }
    throw err;
  }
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
      domainSlug: matchedDomain ? matchedDomain.slug : PERSONAL_SLUG,
      domainLabel: matchedDomain ? `个人 · ${matchedDomain.shortLabel}` : "个人词典",
      domainRaw,
      line,
      goblin,
      terms,
      anchor: note === "-" || !note ? `已沉淀的个人表达（${date}）` : note,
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

function formatLocalDate() {
  const now = new Date();
  const y = now.getFullYear();
  const m = String(now.getMonth() + 1).padStart(2, "0");
  const d = String(now.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

export function createLexiconBridge({ skillDir = DEFAULT_SKILL_DIR } = {}) {
  const resolvedSkillDir = path.resolve(skillDir);
  const refsDir = path.join(resolvedSkillDir, "references");

  function readFileIfExists(filename) {
    const target = path.join(refsDir, filename);
    if (!fs.existsSync(target)) return null;
    return fs.readFileSync(target, "utf8");
  }

  function countTotalMappings() {
    let total = 0;
    for (const domain of DOMAINS) {
      const content = readFileIfExists(domain.file);
      if (!content) continue;
      total += parseTableDataRows(content).filter((r) => r.cells.length === 4).length;
    }
    return total;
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

  function searchLexicon({ query = "", domain = "", limit = 12 } = {}) {
    const cleanQuery = String(query ?? "").trim();
    const cleanDomain = String(domain ?? "").trim();
    const safeLimit = Math.max(1, Math.min(40, Number(limit) || 12));
    const totalMappings = countTotalMappings();

    if (!cleanQuery) {
      return {
        hits: browseLexicon(cleanDomain, cleanDomain ? 24 : 20),
        totalMappings,
        ambiguityHint: "none",
        distinctDomains: [],
        matchedVerbs: [],
      };
    }

    const rawTokens = cleanQuery
      .split(/\s+/)
      .map((t) => t.toLowerCase())
      .filter(Boolean);
    const stems = rawTokens.map(stripColloquial);

    let files = [];
    if (cleanDomain === PERSONAL_SLUG) {
      files = [PERSONAL_FILE];
    } else if (cleanDomain && DOMAIN_BY_SLUG.has(cleanDomain)) {
      files = [DOMAIN_BY_SLUG.get(cleanDomain).file, PERSONAL_FILE];
    } else {
      files = fs.existsSync(refsDir)
        ? fs.readdirSync(refsDir).filter((f) => f.endsWith(".md")).sort()
        : [];
    }

    const matches = [];
    for (const filename of files) {
      const content = readFileIfExists(filename);
      if (!content) continue;
      const isPersonal = filename === PERSONAL_FILE;
      for (const row of parseTableDataRows(content)) {
        const res = scoreRow(rawTokens, stems, row.raw, row.rawCells, isPersonal);
        if (!res) continue;
        matches.push(
          rowToHit({
            file: filename,
            line: row.line,
            raw: row.raw,
            cells: row.cells,
            tier: res.tier,
            score: res.score,
          })
        );
      }
    }

    matches.sort((a, b) => {
      if (b.score !== a.score) return b.score - a.score;
      if (a.file < b.file) return -1;
      if (a.file > b.file) return 1;
      return a.line - b.line;
    });

    const limited = matches.slice(0, safeLimit);
    const { ambiguityHint, distinctDomains } = computeAmbiguityHint(limited);
    const matchedVerbs = matchSteeringVerbs(cleanQuery, STEERING_VERBS);

    return {
      hits: limited,
      totalMappings,
      ambiguityHint,
      distinctDomains,
      matchedVerbs,
    };
  }

  function appendPersonal({ goblin, term, domain, note = "-", upsert = false }) {
    const cleanGoblin = sanitizeCell(goblin);
    const cleanTerm = sanitizeCell(term);
    const cleanDomain = sanitizeCell(domain) || "general";
    const cleanNote = sanitizeCell(note) || "-";

    if (!cleanGoblin || !cleanTerm) {
      return {
        ok: false,
        message: "请填写「我的原话」和「精准术语」。",
        personalEntries: listPersonal(),
      };
    }

    const allowed = new Set([...VALID_DOMAIN_SLUGS, "general"]);
    if (!allowed.has(cleanDomain)) {
      return {
        ok: false,
        message: `无效领域 '${cleanDomain}'。可选：${[...allowed].sort().join(", ")}。`,
        personalEntries: listPersonal(),
      };
    }

    for (const [label, value] of [
      ["精准术语", cleanTerm],
      ["区分锚点", cleanNote],
    ]) {
      const banned = findBannedBuzzword(value, BANNED_BUZZWORDS);
      if (banned) {
        return {
          ok: false,
          message: `${label}包含禁用黑话「${banned}」，请替换为精准概念。`,
          personalEntries: listPersonal(),
        };
      }
    }

    const personalPath = path.join(refsDir, PERSONAL_FILE);
    if (!fs.existsSync(personalPath)) {
      return {
        ok: false,
        message: `缺少 ${PERSONAL_FILE}`,
        personalEntries: [],
      };
    }

    const existingContent = fs.readFileSync(personalPath, "utf8");
    const existingRows = parseTableDataRows(existingContent);
    const entryDate = formatLocalDate();
    const newRow = `| ${entryDate} | ${cleanDomain} | ${cleanGoblin} | ${cleanTerm} | ${cleanNote} |`;
    const gKey = cleanGoblin.toLowerCase();
    const pairKey = `${gKey}\u0000${cleanTerm.toLowerCase()}`;

    if (upsert) {
      const lines = existingContent.split(/\r?\n/);
      let updatedLine = null;
      for (const row of existingRows) {
        if (row.rawCells.length >= 4 && row.rawCells[2].toLowerCase() === gKey) {
          lines[row.line - 1] = newRow;
          updatedLine = row.line;
          break;
        }
      }
      if (updatedLine !== null) {
        const nextText = lines.join("\n").replace(/\n*$/, "\n");
        atomicWriteUtf8(personalPath, nextText);
        return {
          ok: true,
          updated: true,
          message: `已更新个人词典：${goblin.trim()} → ${term.trim()}`,
          personalEntries: listPersonal(),
        };
      }
    } else {
      for (const row of existingRows) {
        if (row.rawCells.length >= 4) {
          const existingKey = `${row.rawCells[2].toLowerCase()}\u0000${row.rawCells[3].toLowerCase()}`;
          if (existingKey === pairKey) {
            return {
              ok: false,
              message: `个人词典已存在相同映射：「${goblin.trim()}」→「${term.trim()}」。`,
              personalEntries: listPersonal(),
            };
          }
        }
      }
    }

    const prefix = existingContent.endsWith("\n") ? "" : "\n";
    atomicWriteUtf8(personalPath, `${existingContent}${prefix}${newRow}\n`);
    return {
      ok: true,
      updated: false,
      message: `已收入个人词典：${goblin.trim()} → ${term.trim()}`,
      personalEntries: listPersonal(),
    };
  }

  function deletePersonal({ line, goblin, term } = {}) {
    const personalPath = path.join(refsDir, PERSONAL_FILE);
    if (!fs.existsSync(personalPath)) {
      return {
        ok: false,
        message: `缺少 ${PERSONAL_FILE}`,
        personalEntries: [],
      };
    }

    const hasLine = Number.isInteger(line) && line > 0;
    const cleanGoblin = goblin ? sanitizeCell(goblin).toLowerCase() : "";
    const cleanTerm = term ? sanitizeCell(term).toLowerCase() : "";
    if (!hasLine && !cleanGoblin) {
      return {
        ok: false,
        message: "请指定要删除的行号或原话。",
        personalEntries: listPersonal(),
      };
    }

    const content = fs.readFileSync(personalPath, "utf8");
    const rows = parseTableDataRows(content);
    let targetRow = null;
    for (const row of rows) {
      if (hasLine) {
        if (row.line === line) {
          targetRow = row;
          break;
        }
      } else if (row.rawCells.length >= 4) {
        const gMatch = row.rawCells[2].toLowerCase() === cleanGoblin;
        const tMatch = !cleanTerm || row.rawCells[3].toLowerCase() === cleanTerm;
        if (gMatch && tMatch) {
          targetRow = row;
          break;
        }
      }
    }

    if (!targetRow) {
      return {
        ok: false,
        message: "未找到匹配的个人词典条目。",
        personalEntries: listPersonal(),
      };
    }

    const lines = content.split(/\r?\n/);
    lines.splice(targetRow.line - 1, 1);
    atomicWriteUtf8(personalPath, lines.join("\n").replace(/\n*$/, "\n"));
    return {
      ok: true,
      message: `已删除个人词典：${targetRow.cells[2] || `L${targetRow.line}`}`,
      personalEntries: listPersonal(),
    };
  }

  return {
    skillDir: resolvedSkillDir,
    refsDir,
    countTotalMappings,
    searchLexicon,
    appendPersonal,
    deletePersonal,
    listPersonal,
  };
}

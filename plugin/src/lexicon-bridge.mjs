import crypto from "node:crypto";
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
  QUICK_MODES,
  SOFT_FLUFF_PHRASES,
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
  SEP_ROW_RE,
  splitHumanAndAi,
  splitMarkdownRowRaw,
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

const FALLBACK_CATALOG = {
  personalFile: PERSONAL_FILE,
  personalSlug: PERSONAL_SLUG,
  domains: DOMAINS,
  domainByFile: DOMAIN_BY_FILE,
  domainBySlug: DOMAIN_BY_SLUG,
  validDomainSlugs: VALID_DOMAIN_SLUGS,
  steeringVerbs: STEERING_VERBS,
  quickModes: QUICK_MODES,
  bannedBuzzwords: BANNED_BUZZWORDS,
  softFluffPhrases: SOFT_FLUFF_PHRASES,
};

function isNonEmptyString(value) {
  return typeof value === "string" && value.trim().length > 0;
}

function loadCatalogFromRefs(refsDir) {
  const catalogPath = path.join(refsDir, "catalog.json");
  if (!fs.existsSync(catalogPath)) return FALLBACK_CATALOG;
  try {
    const raw = JSON.parse(fs.readFileSync(catalogPath, "utf8"));
    if (
      !raw ||
      typeof raw !== "object" ||
      !isNonEmptyString(raw.personal_file) ||
      !isNonEmptyString(raw.personal_slug) ||
      !Array.isArray(raw.domains) ||
      raw.domains.length === 0 ||
      !Array.isArray(raw.steering_verbs) ||
      !Array.isArray(raw.banned_buzzwords)
    ) {
      return FALLBACK_CATALOG;
    }
    const domains = raw.domains;
    return {
      personalFile: raw.personal_file,
      personalSlug: raw.personal_slug,
      domains,
      domainByFile: new Map(domains.map((d) => [d.file, d])),
      domainBySlug: new Map(domains.map((d) => [d.slug, d])),
      validDomainSlugs: new Set(domains.map((d) => d.slug)),
      steeringVerbs: raw.steering_verbs,
      quickModes: Array.isArray(raw.quick_modes) ? raw.quick_modes : QUICK_MODES,
      bannedBuzzwords: raw.banned_buzzwords,
      softFluffPhrases: Array.isArray(raw.soft_fluff_phrases)
        ? raw.soft_fluff_phrases
        : SOFT_FLUFF_PHRASES,
    };
  } catch {
    return FALLBACK_CATALOG;
  }
}

function atomicWriteUtf8(filePath, content) {
  const dir = path.dirname(filePath);
  const nonce = crypto.randomBytes(4).toString("hex");
  const tmpPath = path.join(
    dir,
    `.${path.basename(filePath)}.${process.pid}.${Date.now()}.${nonce}.tmp`
  );
  try {
    fs.writeFileSync(tmpPath, content, "utf8");
    const maxAttempts = process.platform === "win32" ? 3 : 1;
    let lastErr = null;
    for (let attempt = 0; attempt < maxAttempts; attempt += 1) {
      try {
        fs.renameSync(tmpPath, filePath);
        lastErr = null;
        break;
      } catch (err) {
        lastErr = err;
        const retryable = err?.code === "EPERM" || err?.code === "EACCES";
        if (!retryable || attempt === maxAttempts - 1) throw err;
      }
    }
    if (lastErr) throw lastErr;
  } catch (err) {
    try {
      if (fs.existsSync(tmpPath)) fs.unlinkSync(tmpPath);
    } catch {
      // Ignore cleanup error after original write error.
    }
    throw err;
  }
}

function insertTableRow(content, newRow) {
  const lines = String(content ?? "").split(/\r?\n/);
  let lastTableIdx = -1;
  for (let i = 0; i < lines.length; i += 1) {
    const trimmed = lines[i].trim();
    if (
      trimmed.startsWith("|") &&
      ((SEP_ROW_RE.test(trimmed) && trimmed.includes("-")) || splitMarkdownRowRaw(trimmed) !== null)
    ) {
      lastTableIdx = i;
    }
  }
  if (lastTableIdx >= 0) {
    lines.splice(lastTableIdx + 1, 0, newRow);
    return `${lines.join("\n").replace(/\n*$/, "")}\n`;
  }
  const base = String(content ?? "");
  const prefix = !base || base.endsWith("\n") ? "" : "\n";
  return `${base}${prefix}${newRow}\n`;
}

function makePersonalId(domainRaw, goblin, terms) {
  return `personal:${encodeURIComponent(domainRaw)}:${encodeURIComponent(goblin)}:${encodeURIComponent(terms)}`;
}

function rowToHit({ file, line, raw, cells, tier, score }, catalog = FALLBACK_CATALOG) {
  const isPersonal = file === catalog.personalFile;
  if (isPersonal) {
    const date = cells[0] || "";
    const domainRaw = cells[1] || catalog.personalSlug;
    const goblin = cells[2] || "";
    const terms = cells[3] || "";
    const note = cells[4] || "";
    const matchedDomain = catalog.domainBySlug.get(domainRaw);
    return {
      id: makePersonalId(domainRaw, goblin, terms),
      tier: tier || "exact",
      score: score ?? 125,
      file,
      domainSlug: matchedDomain ? matchedDomain.slug : catalog.personalSlug,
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

  const domain = catalog.domainByFile.get(file);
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

  function getCatalog() {
    return loadCatalogFromRefs(refsDir);
  }

  function countTotalMappings(catalog = getCatalog()) {
    let total = 0;
    for (const domain of catalog.domains) {
      const content = readFileIfExists(domain.file);
      if (!content) continue;
      total += parseTableDataRows(content).filter((r) => r.cells.length === 4).length;
    }
    return total;
  }

  function listPersonal(catalog = getCatalog()) {
    const content = readFileIfExists(catalog.personalFile);
    if (!content) return [];
    return parseTableDataRows(content)
      .filter((r) => r.cells.length >= 4)
      .map((r) => ({
        id: makePersonalId(r.cells[1] || catalog.personalSlug, r.cells[2] || "", r.cells[3] || ""),
        line: r.line,
        date: r.cells[0] || "",
        domain: r.cells[1] || "",
        goblin: r.cells[2] || "",
        term: r.cells[3] || "",
        note: r.cells[4] || "",
      }))
      .reverse();
  }

  function browseLexicon(domainSlug, limit = 24, catalog = getCatalog()) {
    const hits = [];
    if (domainSlug === catalog.personalSlug) {
      const content = readFileIfExists(catalog.personalFile);
      if (content) {
        for (const row of parseTableDataRows(content).reverse()) {
          if (row.cells.length >= 4) {
            hits.push(rowToHit({ file: catalog.personalFile, ...row, tier: "personal", score: 125 }, catalog));
          }
        }
      }
      return hits.slice(0, limit);
    }

    if (domainSlug) {
      const domain = catalog.domainBySlug.get(domainSlug);
      if (!domain) return [];
      const content = readFileIfExists(domain.file);
      if (!content) return [];
      for (const row of parseTableDataRows(content)) {
        if (row.cells.length === 4) {
          hits.push(rowToHit({ file: domain.file, ...row, tier: "browse", score: 60 }, catalog));
        }
      }
      return hits.slice(0, limit);
    }

    // Default overview: all personal entries first, then 2 top rows per domain.
    const personalContent = readFileIfExists(catalog.personalFile);
    if (personalContent) {
      for (const row of parseTableDataRows(personalContent).reverse()) {
        if (row.cells.length >= 4) {
          hits.push(rowToHit({ file: catalog.personalFile, ...row, tier: "personal", score: 125 }, catalog));
        }
      }
    }
    for (const domain of catalog.domains) {
      const content = readFileIfExists(domain.file);
      if (!content) continue;
      const rows = parseTableDataRows(content).slice(0, 2);
      for (const row of rows) {
        if (row.cells.length === 4) {
          hits.push(rowToHit({ file: domain.file, ...row, tier: "browse", score: 50 }, catalog));
        }
      }
    }
    return hits.slice(0, limit);
  }

  function searchLexicon({ query = "", domain = "", limit = 12 } = {}) {
    const catalog = getCatalog();
    const cleanQuery = String(query ?? "").trim();
    const cleanDomain = String(domain ?? "").trim();
    const safeLimit = Math.max(1, Math.min(40, Number(limit) || 12));
    const totalMappings = countTotalMappings(catalog);

    if (!cleanQuery) {
      return {
        hits: browseLexicon(cleanDomain, cleanDomain ? 24 : 20, catalog),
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
    if (cleanDomain === catalog.personalSlug) {
      files = [catalog.personalFile];
    } else if (cleanDomain && catalog.domainBySlug.has(cleanDomain)) {
      files = [catalog.domainBySlug.get(cleanDomain).file, catalog.personalFile];
    } else if (cleanDomain) {
      return {
        hits: [],
        totalMappings,
        ambiguityHint: "none",
        distinctDomains: [],
        matchedVerbs: [],
      };
    } else {
      files = fs.existsSync(refsDir)
        ? fs.readdirSync(refsDir).filter((f) => f.endsWith(".md")).sort()
        : [];
    }

    const matches = [];
    for (const filename of files) {
      const content = readFileIfExists(filename);
      if (!content) continue;
      const isPersonal = filename === catalog.personalFile;
      for (const row of parseTableDataRows(content)) {
        const res = scoreRow(rawTokens, stems, row.raw, row.rawCells, isPersonal);
        if (!res) continue;
        matches.push(
          rowToHit(
            {
              file: filename,
              line: row.line,
              raw: row.raw,
              cells: row.cells,
              tier: res.tier,
              score: res.score,
            },
            catalog
          )
        );
      }
    }

    matches.sort((a, b) => {
      if (b.score !== a.score) return b.score - a.score;
      if (a.file < b.file) return -1;
      if (a.file > b.file) return 1;
      return a.line - b.line;
    });

    const { ambiguityHint, distinctDomains } = computeAmbiguityHint(matches);
    const limited = matches.slice(0, safeLimit);
    const matchedVerbs = matchSteeringVerbs(cleanQuery, catalog.steeringVerbs);

    return {
      hits: limited,
      totalMappings,
      ambiguityHint,
      distinctDomains,
      matchedVerbs,
    };
  }

  function appendPersonal({
    goblin,
    term,
    domain,
    note = "-",
    upsert = false,
    originalLine,
    originalGoblin,
    originalTerm,
  }) {
    const catalog = getCatalog();
    const cleanGoblin = sanitizeCell(goblin);
    const cleanTerm = sanitizeCell(term);
    const cleanDomain = sanitizeCell(domain) || "general";
    const cleanNote = sanitizeCell(note) || "-";

    if (!cleanGoblin || !cleanTerm) {
      return {
        ok: false,
        message: "请填写「我的原话」和「精准术语」。",
        personalEntries: listPersonal(catalog),
      };
    }

    const allowed = new Set([...catalog.validDomainSlugs, "general"]);
    if (!allowed.has(cleanDomain)) {
      return {
        ok: false,
        message: `无效领域 '${cleanDomain}'。可选：${[...allowed].sort().join(", ")}。`,
        personalEntries: listPersonal(catalog),
      };
    }

    for (const [label, value] of [
      ["精准术语", cleanTerm],
      ["区分锚点", cleanNote],
    ]) {
      const banned = findBannedBuzzword(value, catalog.bannedBuzzwords);
      if (banned) {
        return {
          ok: false,
          message: `${label}包含禁用黑话「${banned}」，请替换为精准概念。`,
          personalEntries: listPersonal(catalog),
        };
      }
    }

    const personalPath = path.join(refsDir, catalog.personalFile);
    if (!fs.existsSync(personalPath)) {
      return {
        ok: false,
        message: `缺少 ${catalog.personalFile}`,
        personalEntries: [],
      };
    }

    const existingContent = fs.readFileSync(personalPath, "utf8");
    const existingRows = parseTableDataRows(existingContent);
    const entryDate = formatLocalDate();
    const newRow = `| ${entryDate} | ${cleanDomain} | ${cleanGoblin} | ${cleanTerm} | ${cleanNote} |`;
    const gKey = cleanGoblin.toLowerCase();
    const pairKey = `${gKey}\u0000${cleanTerm.toLowerCase()}`;
    const hasOriginalIdentity =
      typeof originalGoblin === "string" && sanitizeCell(originalGoblin).length > 0;

    if (upsert && hasOriginalIdentity) {
      const origGKey = sanitizeCell(originalGoblin).toLowerCase();
      const origTKey =
        typeof originalTerm === "string" && sanitizeCell(originalTerm).length > 0
          ? sanitizeCell(originalTerm).toLowerCase()
          : null;
      const hasOrigLine = Number.isInteger(originalLine) && originalLine > 0;

      let targetRow = null;
      if (hasOrigLine) {
        const byLine = existingRows.find((r) => r.line === originalLine);
        if (
          byLine &&
          byLine.rawCells.length >= 4 &&
          byLine.rawCells[2].toLowerCase() === origGKey &&
          (origTKey === null || byLine.rawCells[3].toLowerCase() === origTKey)
        ) {
          targetRow = byLine;
        }
      }
      if (!targetRow) {
        const candidates = existingRows.filter(
          (r) =>
            r.rawCells.length >= 4 &&
            r.rawCells[2].toLowerCase() === origGKey &&
            (origTKey === null || r.rawCells[3].toLowerCase() === origTKey)
        );
        if (candidates.length === 1) {
          targetRow = candidates[0];
        }
      }
      if (!targetRow) {
        return {
          ok: false,
          message: "原词条已变化或不存在，请刷新后重试。",
          personalEntries: listPersonal(catalog),
        };
      }

      const collision = existingRows.find(
        (r) =>
          r.line !== targetRow.line &&
          r.rawCells.length >= 4 &&
          `${r.rawCells[2].toLowerCase()}\u0000${r.rawCells[3].toLowerCase()}` === pairKey
      );
      if (collision) {
        return {
          ok: false,
          message: `个人词典已存在相同映射：「${goblin.trim()}」→「${term.trim()}」。`,
          personalEntries: listPersonal(catalog),
        };
      }

      const lines = existingContent.split(/\r?\n/);
      lines[targetRow.line - 1] = newRow;
      atomicWriteUtf8(personalPath, `${lines.join("\n").replace(/\n*$/, "")}\n`);
      const entry = rowToHit(
        {
          file: catalog.personalFile,
          line: targetRow.line,
          raw: newRow,
          cells: [entryDate, cleanDomain, goblin.trim(), term.trim(), note.trim() || "-"],
          tier: "personal",
          score: 125,
        },
        catalog
      );
      return {
        ok: true,
        updated: true,
        entry,
        message: `已更新个人词典：${goblin.trim()} → ${term.trim()}`,
        personalEntries: listPersonal(catalog),
      };
    }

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
        atomicWriteUtf8(personalPath, `${lines.join("\n").replace(/\n*$/, "")}\n`);
        const entry = rowToHit(
          {
            file: catalog.personalFile,
            line: updatedLine,
            raw: newRow,
            cells: [entryDate, cleanDomain, goblin.trim(), term.trim(), note.trim() || "-"],
            tier: "personal",
            score: 125,
          },
          catalog
        );
        return {
          ok: true,
          updated: true,
          entry,
          message: `已更新个人词典：${goblin.trim()} → ${term.trim()}`,
          personalEntries: listPersonal(catalog),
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
              personalEntries: listPersonal(catalog),
            };
          }
        }
      }
    }

    atomicWriteUtf8(personalPath, insertTableRow(existingContent, newRow));
    const refreshed = listPersonal(catalog);
    const createdLine = refreshed.find(
      (e) =>
        e.goblin === goblin.trim() &&
        e.term === term.trim() &&
        e.domain === cleanDomain
    )?.line;
    const entry = rowToHit(
      {
        file: catalog.personalFile,
        line: createdLine || 0,
        raw: newRow,
        cells: [entryDate, cleanDomain, goblin.trim(), term.trim(), note.trim() || "-"],
        tier: "personal",
        score: 125,
      },
      catalog
    );
    return {
      ok: true,
      updated: false,
      entry,
      message: `已收入个人词典：${goblin.trim()} → ${term.trim()}`,
      personalEntries: refreshed,
    };
  }

  function deletePersonal({ line, goblin, term } = {}) {
    const catalog = getCatalog();
    const personalPath = path.join(refsDir, catalog.personalFile);
    if (!fs.existsSync(personalPath)) {
      return {
        ok: false,
        message: `缺少 ${catalog.personalFile}`,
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
        personalEntries: listPersonal(catalog),
      };
    }

    const content = fs.readFileSync(personalPath, "utf8");
    const rows = parseTableDataRows(content);
    let targetRow = null;
    for (const row of rows) {
      if (hasLine) {
        if (row.line === line) {
          if (cleanGoblin) {
            const gMatch = row.rawCells.length >= 3 && row.rawCells[2].toLowerCase() === cleanGoblin;
            const tMatch = !cleanTerm || (row.rawCells.length >= 4 && row.rawCells[3].toLowerCase() === cleanTerm);
            if (!gMatch || !tMatch) {
              return {
                ok: false,
                message: "词条列表已变化，请刷新后再试。",
                personalEntries: listPersonal(catalog),
              };
            }
          }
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
        personalEntries: listPersonal(catalog),
      };
    }

    const lines = content.split(/\r?\n/);
    lines.splice(targetRow.line - 1, 1);
    atomicWriteUtf8(personalPath, `${lines.join("\n").replace(/\n*$/, "")}\n`);
    return {
      ok: true,
      message: `已删除个人词典：${targetRow.cells[2] || `L${targetRow.line}`}`,
      personalEntries: listPersonal(catalog),
    };
  }

  return {
    skillDir: resolvedSkillDir,
    refsDir,
    getCatalog,
    countTotalMappings,
    searchLexicon,
    appendPersonal,
    deletePersonal,
    listPersonal,
  };
}

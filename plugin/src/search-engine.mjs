// Zero-dependency 1:1 port of scripts/lexicon.py search, parsing, and validation helpers.

export const SEP_ROW_RE = /^\|[\s:\-|]+\|$/;
export const UNESCAPED_PIPE_RE = /(?<!\\)\|/;
export const PUNCT_RE = /[\s/、，。！？,.\-—~·()（）:：]+/g;

export const COLLOQUIAL_PREFIXES = [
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
];

export const COLLOQUIAL_SUFFIXES = ["了", "的", "啊", "呀", "呢", "感"];
export const SINGLE_CHAR_STOP = new Set("感性度人事做说看听写好坏大小多少高低新旧来去有没很太不老总这那");
export const STOP_BIGRAMS = new Set([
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
]);

function escapeRegExp(text) {
  return text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

export function sanitizeCell(value) {
  return String(value ?? "")
    .replace(/\s+/g, " ")
    .trim()
    .replace(/\|/g, "\\|");
}

export function unescapeCell(value) {
  return String(value ?? "")
    .replace(/\\\|/g, "|")
    .trim();
}

export function compactText(text) {
  return String(text ?? "")
    .replace(PUNCT_RE, "")
    .toLowerCase();
}

export function findBannedBuzzword(text, buzzwords = []) {
  const s = String(text ?? "");
  for (const word of buzzwords) {
    if (s.includes(word)) return word;
  }
  return null;
}

export function splitMarkdownRowRaw(line) {
  const trimmed = line.trim();
  if (!trimmed.startsWith("|") || !trimmed.endsWith("|")) return null;
  const inner = trimmed.slice(1, -1);
  return inner.split(UNESCAPED_PIPE_RE).map((cell) => cell.trim());
}

export function parseTableDataRows(content) {
  const lines = String(content ?? "").split(/\r?\n/);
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
    const rawCells = splitMarkdownRowRaw(trimmed);
    if (rawCells) {
      rows.push({
        line: i + 1,
        raw: trimmed,
        rawCells,
        cells: rawCells.map(unescapeCell),
      });
    }
  }
  return rows;
}

export function splitHumanAndAi(cellText) {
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

export function stripColloquial(token) {
  let cur = String(token ?? "").trim();
  let changed = true;
  while (changed && cur) {
    changed = false;
    for (const prefix of COLLOQUIAL_PREFIXES) {
      if (cur.startsWith(prefix) && cur.length > prefix.length) {
        cur = cur.slice(prefix.length);
        changed = true;
        break;
      }
    }
    for (const suffix of COLLOQUIAL_SUFFIXES) {
      if (cur.endsWith(suffix) && cur.length > suffix.length) {
        cur = cur.slice(0, -suffix.length);
        changed = true;
        break;
      }
    }
  }
  return cur || String(token ?? "").trim();
}

export function tightSubsequenceMatch(needle, haystack, maxSlack = 3) {
  if (!needle || !haystack) return false;
  const maxSpan = needle.length + maxSlack;
  for (let start = 0; start < haystack.length; start += 1) {
    if (haystack[start] !== needle[0]) continue;
    let pos = start;
    let ok = true;
    for (let i = 1; i < needle.length; i += 1) {
      const found = haystack.indexOf(needle[i], pos + 1);
      if (found === -1 || found - start + 1 > maxSpan) {
        ok = false;
        break;
      }
      pos = found;
    }
    if (ok) return true;
  }
  return false;
}

export function bigramOverlapMatch(needle, haystack) {
  if (needle.length < 3 || haystack.length < 2) return false;
  let hasBigram = false;
  for (let i = 0; i < needle.length - 1; i += 1) {
    const bg = needle.slice(i, i + 2);
    if (STOP_BIGRAMS.has(bg)) continue;
    if (haystack.includes(bg)) {
      hasBigram = true;
      break;
    }
  }
  if (!hasBigram) return false;
  const nChars = new Set(needle);
  const hChars = new Set(haystack);
  let overlap = 0;
  for (const ch of nChars) {
    if (hChars.has(ch)) overlap += 1;
  }
  return overlap / nChars.size >= 0.55;
}

function sameStringArray(a, b) {
  if (a.length !== b.length) return false;
  for (let i = 0; i < a.length; i += 1) {
    if (a[i] !== b[i]) return false;
  }
  return true;
}

export function scoreRow(rawTokens, stems, rawRow, rawCells, isPersonal = false) {
  const rawLower = rawRow.toLowerCase();
  let col1Lower = "";
  let col2Lower = "";
  if (isPersonal && rawCells.length >= 4) {
    col1Lower = rawCells[2].toLowerCase();
    col2Lower = rawCells[3].toLowerCase();
  } else {
    col1Lower = rawCells.length > 0 ? rawCells[0].toLowerCase() : "";
    col2Lower = rawCells.length > 1 ? rawCells[1].toLowerCase() : "";
  }
  const personalBoost = isPersonal ? 15 : 0;

  // Tier 3: exact match across the whole row (boost if in goblin column).
  if (rawTokens.every((tok) => rawLower.includes(tok))) {
    const inCol1 = rawTokens.every((tok) => col1Lower.includes(tok));
    return { tier: "exact", score: (inCol1 ? 110 : 100) + personalBoost };
  }

  // Tier 2: stemmed match (goblin col for 1-char stems; goblin/term col for >=2-char stems).
  if (!sameStringArray(stems, rawTokens) && stems.every(Boolean)) {
    let allOk = true;
    let bestTierScore = 85;
    for (const st of stems) {
      if (st.length === 1) {
        if (SINGLE_CHAR_STOP.has(st) || !col1Lower.includes(st)) {
          allOk = false;
          break;
        }
        bestTierScore = Math.min(bestTierScore, 75);
      } else {
        if (col1Lower.includes(st)) continue;
        if (col2Lower.includes(st)) {
          bestTierScore = Math.min(bestTierScore, 75);
          continue;
        }
        allOk = false;
        break;
      }
    }
    if (allOk) {
      return { tier: "stem", score: bestTierScore + personalBoost };
    }
  }

  // Tier 1: fuzzy match strictly against goblin phrasing column.
  const qComp = compactText(stems.join(""));
  const c1Comp = compactText(col1Lower);
  if (qComp.length >= 2 && c1Comp) {
    if (tightSubsequenceMatch(qComp, c1Comp, 3)) {
      return { tier: "fuzzy", score: 65 + personalBoost };
    }
    if (bigramOverlapMatch(qComp, c1Comp)) {
      return { tier: "fuzzy", score: 52 + personalBoost };
    }
  }
  return null;
}

export function matchSteeringVerbs(query, verbs = []) {
  const qLower = String(query ?? "").trim().toLowerCase();
  const qComp = compactText(query);
  if (!qComp) return [];
  const matched = [];
  for (const item of verbs) {
    const verbComp = compactText(item.verb);
    const vid = item.id.toLowerCase();
    const verbHit = Boolean(verbComp) && qComp.includes(verbComp);
    const idRe = new RegExp(`(?<![a-z0-9])${escapeRegExp(vid)}(?![a-z0-9])`);
    const idHit = idRe.test(qLower);
    if (verbHit || idHit) {
      matched.push(item);
    }
  }
  return matched;
}

export function computeAmbiguityHint(matches) {
  if (!matches.length) {
    return { ambiguityHint: "none", distinctDomains: [] };
  }
  const domainScores = new Map();
  for (const item of matches.slice(0, 5)) {
    const dslug = item.domainSlug;
    if (!domainScores.has(dslug) || item.score > domainScores.get(dslug)) {
      domainScores.set(dslug, item.score);
    }
  }
  const distinctDomains = [...domainScores.keys()];
  if (distinctDomains.length >= 2) {
    const topTwo = [...domainScores.values()].sort((a, b) => b - a).slice(0, 2);
    return {
      ambiguityHint: topTwo[0] - topTwo[1] <= 25 ? "high" : "medium",
      distinctDomains,
    };
  }
  return { ambiguityHint: "low", distinctDomains };
}

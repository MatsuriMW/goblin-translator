import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

const PLUGIN_ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const DIST_DIR = path.join(PLUGIN_ROOT, "dist");
const SERVER_BIN = process.env.GOBLIN_TRANSLATOR_SERVER_BIN || path.join(DIST_DIR, "bin", "server.mjs");
const UI_HTML = process.env.GOBLIN_TRANSLATOR_UI_HTML || path.join(DIST_DIR, "ui", "app.html");
const CANONICAL_SKILL_DIR = path.resolve(PLUGIN_ROOT, "..");

function createTempSkillCopy() {
  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), "goblin-translator-test-"));
  fs.cpSync(path.join(CANONICAL_SKILL_DIR, "references"), path.join(tmpDir, "references"), {
    recursive: true,
  });
  return tmpDir;
}

class StdioJsonRpcClient {
  constructor(proc) {
    this.proc = proc;
    this.nextId = 1;
    this.pending = new Map();
    this.buffer = "";
    this.stderr = "";

    proc.stdout.setEncoding("utf8");
    proc.stderr.setEncoding("utf8");
    proc.stderr.on("data", (chunk) => {
      this.stderr += chunk;
    });
    proc.stdout.on("data", (chunk) => {
      this.buffer += chunk;
      let nlIdx;
      while ((nlIdx = this.buffer.indexOf("\n")) !== -1) {
        const line = this.buffer.slice(0, nlIdx).trim();
        this.buffer = this.buffer.slice(nlIdx + 1);
        if (!line) continue;
        const msg = JSON.parse(line);
        if (msg.id && this.pending.has(msg.id)) {
          const { resolve, reject } = this.pending.get(msg.id);
          this.pending.delete(msg.id);
          if (msg.error) reject(new Error(JSON.stringify(msg.error)));
          else resolve(msg.result);
        }
      }
    });
  }

  request(method, params = {}) {
    const id = this.nextId++;
    const payload = JSON.stringify({ jsonrpc: "2.0", id, method, params }) + "\n";
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => {
        this.pending.delete(id);
        reject(new Error(`Timeout waiting for ${method}. stderr=${this.stderr}`));
      }, 8000);
      this.pending.set(id, {
        resolve: (val) => {
          clearTimeout(timer);
          resolve(val);
        },
        reject: (err) => {
          clearTimeout(timer);
          reject(err);
        },
      });
      this.proc.stdin.write(payload);
    });
  }

  notify(method, params = {}) {
    this.proc.stdin.write(JSON.stringify({ jsonrpc: "2.0", method, params }) + "\n");
  }

  async close() {
    this.proc.stdin.end();
    await new Promise((resolve) => this.proc.once("exit", resolve));
  }
}

test("goblin-translator MCP App end-to-end protocol, CSP, in-memory search and personal CRUD", async () => {
  const tmpSkillDir = createTempSkillCopy();
  const proc = spawn(process.execPath, [SERVER_BIN, `--ui-html=${UI_HTML}`, `--skill-dir=${tmpSkillDir}`], {
    stdio: ["pipe", "pipe", "pipe"],
    windowsHide: true,
  });
  const client = new StdioJsonRpcClient(proc);

  try {
    // 1. Initialize handshake
    const init = await client.request("initialize", {
      protocolVersion: "2025-03-26",
      capabilities: {},
      clientInfo: { name: "test-host", version: "1.0.0" },
    });
    assert.equal(init.serverInfo.name, "goblin-translator");
    client.notify("notifications/initialized");

    // 2. Tools list & MCP App metadata
    const listed = await client.request("tools/list");
    const toolMap = new Map(listed.tools.map((t) => [t.name, t]));
    assert.equal(listed.tools.length, 5);

    const openTool = toolMap.get("goblin_translator_open");
    assert.ok(openTool);
    assert.equal(openTool._meta?.ui?.resourceUri, "ui://goblin-translator/app.html");
    const eps = openTool._meta?.["com.google.antigravity/ui"]?.entrypoints || [];
    assert.ok(eps.some((e) => e.type === "aux_pane" && e.title === "哥布林语翻译器"));
    assert.ok(eps.some((e) => e.type === "global" && e.title === "哥布林语翻译器"));

    for (const appOnly of [
      "goblin_translator_search",
      "goblin_translator_append_personal",
      "goblin_translator_delete_personal",
      "goblin_translator_list_personal",
    ]) {
      assert.deepEqual(toolMap.get(appOnly)?._meta?.ui?.visibility, ["app"]);
    }

    // 3. UI Resource & strict self-contained CSP check
    const resRead = await client.request("resources/read", {
      uri: "ui://goblin-translator/app.html",
    });
    const item = resRead.contents[0];
    assert.equal(item.mimeType, "text/html;profile=mcp-app");
    assert.ok(item.text.includes("哥布林语翻译器"));
    assert.ok(item.text.includes("updateModelContext"));
    assert.ok(item.text.includes("quick-modes-grid"));
    assert.ok(item.text.includes("快捷模式"));
    assert.ok(item.text.includes("restate_first"));
    assert.ok(Buffer.byteLength(item.text, "utf8") < 500 * 1024);
    assert.equal(/<(?:script|link)\b[^>]+(?:src|href)=["']https?:\/\//i.test(item.text), false);

    // 4. Open with empty args {}
    const opened = await client.request("tools/call", {
      name: "goblin_translator_open",
      arguments: {},
    });
    assert.equal(opened.structuredContent.domains.length, 10); // personal + 9 domains
    assert.equal(opened.structuredContent.verbs.length, 12);
    assert.equal(opened.structuredContent.quickModes.length, 3);
    assert.deepEqual(
      opened.structuredContent.quickModes.map((q) => q.label),
      ["先复述", "做深", "反向说人话"]
    );
    assert.ok(opened.structuredContent.totalMappings >= 110);
    assert.ok(opened.structuredContent.hits.length >= 10);

    // 5. Search checks (cross-domain ambiguity, verb matching, AI domain, negative precision)
    const s1 = await client.request("tools/call", {
      name: "goblin_translator_search",
      arguments: { query: "发闷" },
    });
    const f1 = new Set(s1.structuredContent.hits.map((h) => h.file));
    assert.ok(f1.has("ui-visual-design.md"));
    assert.ok(f1.has("audio-sound-mix.md"));
    assert.equal(s1.structuredContent.ambiguityHint, "high");

    // Ambiguity must be computed before limit slicing.
    const s1Limited = await client.request("tools/call", {
      name: "goblin_translator_search",
      arguments: { query: "发闷", limit: 1 },
    });
    assert.equal(s1Limited.structuredContent.hits.length, 1);
    assert.equal(s1Limited.structuredContent.ambiguityHint, "high");

    // Unknown domain must return empty instead of falling back to full-library scan.
    const sUnknown = await client.request("tools/call", {
      name: "goblin_translator_search",
      arguments: { query: "发闷", domain: "non-existent-domain" },
    });
    assert.equal(sUnknown.structuredContent.hits.length, 0);

    const sv = await client.request("tools/call", {
      name: "goblin_translator_search",
      arguments: { query: "左移校验" },
    });
    assert.equal(sv.structuredContent.matchedVerbs[0].verb, "左移校验");

    const s2 = await client.request("tools/call", {
      name: "goblin_translator_search",
      arguments: { query: "聊长了变笨" },
    });
    assert.equal(s2.structuredContent.hits[0].file, "ai-agent-engineering.md");

    const s3 = await client.request("tools/call", {
      name: "goblin_translator_search",
      arguments: { query: "红烧肉太咸了" },
    });
    assert.equal(s3.structuredContent.hits.length, 0);

    // 6. Personal lexicon validation guards (buzzword in term/note, invalid domain)
    const badTerm = await client.request("tools/call", {
      name: "goblin_translator_append_personal",
      arguments: {
        goblin: "需要发力点",
        term: "核心抓手",
        domain: "product-workflow",
      },
    });
    assert.equal(badTerm.structuredContent.ok, false);
    assert.ok(badTerm.structuredContent.message.includes("抓手"));

    const badNote = await client.request("tools/call", {
      name: "goblin_translator_append_personal",
      arguments: {
        goblin: "要更顺",
        term: "降低操作摩擦 (Low Friction)",
        domain: "product-workflow",
        note: "形成闭环",
      },
    });
    assert.equal(badNote.structuredContent.ok, false);
    assert.ok(badNote.structuredContent.message.includes("闭环"));

    const badDomain = await client.request("tools/call", {
      name: "goblin_translator_append_personal",
      arguments: {
        goblin: "太乱",
        term: "视觉降噪 (Declutter)",
        domain: "ui-typo",
      },
    });
    assert.equal(badDomain.structuredContent.ok, false);
    assert.ok(badDomain.structuredContent.message.includes("无效领域"));

    // 7. Append, personal 3-tier colloquial search, priority #1, upsert, and delete
    const good = await client.request("tools/call", {
      name: "goblin_translator_append_personal",
      arguments: {
        goblin: "这东西太晃眼",
        term: "阻尼过冲 (Overshoot)",
        domain: "ui-visual-design",
        note: "个人测试词条",
      },
    });
    assert.equal(good.structuredContent.ok, true);
    assert.equal(good.structuredContent.personalEntries.length, 1);

    // Colloquial stem search strictly within personal-lexicon uses 3-tier search now.
    const personalSearch = await client.request("tools/call", {
      name: "goblin_translator_search",
      arguments: { query: "有点晃眼", domain: "personal-lexicon" },
    });
    assert.equal(personalSearch.structuredContent.hits.length, 1);
    assert.equal(personalSearch.structuredContent.hits[0].file, "personal-lexicon.md");

    const ranked = await client.request("tools/call", {
      name: "goblin_translator_search",
      arguments: { query: "有点晃眼" },
    });
    assert.ok(ranked.structuredContent.hits.length >= 2);
    assert.equal(ranked.structuredContent.hits[0].file, "personal-lexicon.md");
    assert.equal(ranked.structuredContent.hits[0].isPersonal, true);

    const updated = await client.request("tools/call", {
      name: "goblin_translator_append_personal",
      arguments: {
        goblin: "这东西太晃眼",
        term: "阻尼过冲 (Damping Overshoot)",
        domain: "ui-visual-design",
        note: "更新后锚点",
        upsert: true,
      },
    });
    assert.equal(updated.structuredContent.ok, true);
    assert.equal(updated.structuredContent.updated, true);
    assert.equal(updated.structuredContent.personalEntries.length, 1);
    assert.equal(updated.structuredContent.personalEntries[0].term, "阻尼过冲 (Damping Overshoot)");

    const deleted = await client.request("tools/call", {
      name: "goblin_translator_delete_personal",
      arguments: {
        line: updated.structuredContent.personalEntries[0].line,
        goblin: "这东西太晃眼",
      },
    });
    assert.equal(deleted.structuredContent.ok, true);
    assert.equal(deleted.structuredContent.personalEntries.length, 0);

    // 8. Identity-safe edit (rename/collision/general) & stale-line delete guard
    const aRes = await client.request("tools/call", {
      name: "goblin_translator_append_personal",
      arguments: { goblin: "条目甲", term: "术语甲 (Term A)", domain: "general", note: "A" },
    });
    const bRes = await client.request("tools/call", {
      name: "goblin_translator_append_personal",
      arguments: { goblin: "条目乙", term: "术语乙 (Term B)", domain: "ui-visual-design", note: "B" },
    });
    const cRes = await client.request("tools/call", {
      name: "goblin_translator_append_personal",
      arguments: { goblin: "条目丙", term: "术语丙 (Term C)", domain: "software-architecture", note: "C" },
    });
    assert.equal(aRes.structuredContent.ok, true);
    assert.equal(bRes.structuredContent.ok, true);
    assert.equal(cRes.structuredContent.ok, true);
    const entryA = aRes.structuredContent.personalEntries.find((e) => e.goblin === "条目甲");
    const entryB = bRes.structuredContent.personalEntries.find((e) => e.goblin === "条目乙");
    const staleBLine = bRes.structuredContent.personalEntries.find((e) => e.goblin === "条目甲").line + 1;

    // Renaming A to collide exactly with B must be rejected without overwriting B.
    const collide = await client.request("tools/call", {
      name: "goblin_translator_append_personal",
      arguments: {
        goblin: "条目乙",
        term: "术语乙 (Term B)",
        domain: "general",
        note: "clash",
        upsert: true,
        originalLine: entryA.line,
        originalGoblin: entryA.goblin,
        originalTerm: entryA.term,
      },
    });
    assert.equal(collide.structuredContent.ok, false);
    assert.equal(collide.structuredContent.personalEntries.length, 3);

    // Renaming A to a fresh goblin updates A in place and preserves B & general domain.
    const renameOk = await client.request("tools/call", {
      name: "goblin_translator_append_personal",
      arguments: {
        goblin: "条目甲改",
        term: "术语甲改 (Term A2)",
        domain: "general",
        note: "A2",
        upsert: true,
        originalLine: entryA.line,
        originalGoblin: entryA.goblin,
        originalTerm: entryA.term,
      },
    });
    assert.equal(renameOk.structuredContent.ok, true);
    assert.equal(renameOk.structuredContent.updated, true);
    assert.equal(renameOk.structuredContent.personalEntries.length, 3);
    const renamedA = renameOk.structuredContent.personalEntries.find((e) => e.goblin === "条目甲改");
    assert.ok(renamedA);
    assert.equal(renamedA.domain, "general");
    assert.ok(renameOk.structuredContent.personalEntries.some((e) => e.goblin === "条目乙" && e.term === "术语乙 (Term B)"));

    // Delete A, then try deleting B using stale line number (now pointing to C) -> must be rejected.
    const delA = await client.request("tools/call", {
      name: "goblin_translator_delete_personal",
      arguments: { line: renamedA.line, goblin: renamedA.goblin, term: renamedA.term },
    });
    assert.equal(delA.structuredContent.ok, true);

    const staleDel = await client.request("tools/call", {
      name: "goblin_translator_delete_personal",
      arguments: { line: staleBLine, goblin: entryB.goblin, term: entryB.term },
    });
    assert.equal(staleDel.structuredContent.ok, false);
    assert.equal(staleDel.structuredContent.personalEntries.length, 2);
    assert.ok(staleDel.structuredContent.personalEntries.some((e) => e.goblin === "条目丙"));
  } finally {
    await client.close();
    fs.rmSync(tmpSkillDir, { recursive: true, force: true });
  }
});

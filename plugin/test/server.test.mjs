import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

const PLUGIN_DIR = path.join(os.homedir(), ".gemini", "config", "plugins", "goblin-translator");
const SERVER_BIN = path.join(PLUGIN_DIR, "bin", "server.mjs");
const UI_HTML = path.join(PLUGIN_DIR, "ui", "app.html");
const CANONICAL_SKILL_DIR = path.resolve(
  path.dirname(fileURLToPath(import.meta.url)),
  "../.."
);

function createTempSkillCopy() {
  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), "goblin-translator-test-"));
  fs.cpSync(path.join(CANONICAL_SKILL_DIR, "references"), path.join(tmpDir, "references"), {
    recursive: true,
  });
  fs.cpSync(path.join(CANONICAL_SKILL_DIR, "scripts"), path.join(tmpDir, "scripts"), {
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

test("goblin-translator MCP App end-to-end protocol, CSP, search and personal flywheel", async () => {
  const tmpSkillDir = createTempSkillCopy();
  const proc = spawn("node", [SERVER_BIN, `--ui-html=${UI_HTML}`, `--skill-dir=${tmpSkillDir}`], {
    stdio: ["pipe", "pipe", "pipe"],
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
    assert.equal(listed.tools.length, 4);

    const openTool = toolMap.get("goblin_translator_open");
    assert.ok(openTool);
    assert.equal(openTool._meta?.ui?.resourceUri, "ui://goblin-translator/app.html");
    const eps = openTool._meta?.["com.google.antigravity/ui"]?.entrypoints || [];
    assert.ok(eps.some((e) => e.type === "aux_pane" && e.title === "哥布林语翻译器"));
    assert.ok(eps.some((e) => e.type === "global" && e.title === "哥布林语翻译器"));

    for (const appOnly of [
      "goblin_translator_search",
      "goblin_translator_append_personal",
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
    assert.ok(Buffer.byteLength(item.text, "utf8") < 500 * 1024);
    assert.equal(/<(?:script|link)\b[^>]+(?:src|href)=["']https?:\/\//i.test(item.text), false);

    // 4. Open with empty args {}
    const opened = await client.request("tools/call", {
      name: "goblin_translator_open",
      arguments: {},
    });
    assert.equal(opened.structuredContent.domains.length, 10); // personal + 9 domains
    assert.equal(opened.structuredContent.verbs.length, 12);
    assert.ok(opened.structuredContent.hits.length >= 10);

    // 5. Search checks (cross-domain, AI domain, negative precision)
    const s1 = await client.request("tools/call", {
      name: "goblin_translator_search",
      arguments: { query: "发闷" },
    });
    const f1 = new Set(s1.structuredContent.hits.map((h) => h.file));
    assert.ok(f1.has("ui-visual-design.md"));
    assert.ok(f1.has("audio-sound-mix.md"));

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

    // 6. Personal lexicon buzzword block, append, and priority #1 ranking
    const bad = await client.request("tools/call", {
      name: "goblin_translator_append_personal",
      arguments: {
        goblin: "需要发力点",
        term: "核心抓手",
        domain: "product-workflow",
      },
    });
    assert.equal(bad.structuredContent.ok, false);
    assert.ok(bad.structuredContent.message.includes("抓手"));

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

    const ranked = await client.request("tools/call", {
      name: "goblin_translator_search",
      arguments: { query: "有点晃眼" },
    });
    assert.ok(ranked.structuredContent.hits.length >= 2);
    assert.equal(ranked.structuredContent.hits[0].file, "personal-lexicon.md");
    assert.equal(ranked.structuredContent.hits[0].isPersonal, true);
  } finally {
    await client.close();
    fs.rmSync(tmpSkillDir, { recursive: true, force: true });
  }
});

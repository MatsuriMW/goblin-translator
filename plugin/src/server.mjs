import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import { z } from "zod";
import { createLexiconBridge, DEFAULT_SKILL_DIR } from "./lexicon-bridge.mjs";

const APP_URI = "ui://goblin-translator/app.html";
const APP_MIME = "text/html;profile=mcp-app";
const APP_TITLE = "哥布林语翻译器";

function parseCliArgs(argv) {
  const dirname = path.dirname(fileURLToPath(import.meta.url));
  let uiHtmlPath = process.env.GOBLIN_TRANSLATOR_UI_HTML || path.resolve(dirname, "../ui/app.html");
  let skillDir = process.env.GOBLIN_TRANSLATOR_SKILL_DIR || DEFAULT_SKILL_DIR;

  for (let i = 0; i < argv.length; i += 1) {
    const arg = argv[i];
    if (arg.startsWith("--ui-html=")) {
      uiHtmlPath = arg.slice("--ui-html=".length);
    } else if (arg === "--ui-html" && argv[i + 1]) {
      uiHtmlPath = argv[++i];
    } else if (arg.startsWith("--skill-dir=")) {
      skillDir = arg.slice("--skill-dir=".length);
    } else if (arg === "--skill-dir" && argv[i + 1]) {
      skillDir = argv[++i];
    }
  }
  return { uiHtmlPath, skillDir };
}

function createServer({ uiHtmlPath, skillDir }) {
  const bridge = createLexiconBridge({ skillDir });
  const server = new McpServer({
    name: "goblin-translator",
    version: "1.1.0",
  });

  // Read fresh from disk on every view open so UI rebuilds take effect immediately.
  server.registerResource(
    "goblin-translator-app",
    APP_URI,
    {
      title: APP_TITLE,
      description: "Interactive side-pane UI for translating vague feelings into precise specs and context pills.",
      mimeType: APP_MIME,
      _meta: { ui: { prefersBorder: false } },
    },
    async () => ({
      contents: [
        {
          uri: APP_URI,
          mimeType: APP_MIME,
          text: fs.readFileSync(uiHtmlPath, "utf8"),
        },
      ],
    })
  );

  server.registerTool(
    "goblin_translator_open",
    {
      title: APP_TITLE,
      description:
        "打开哥布林语翻译器侧边栏：搜索跨领域逆向体感词典、选择 3 种快捷模式（先复述 / 做深 / 反向说人话）、勾选 12 个微调短动词，一键把精准约束挂成上下文胶囊到下一条消息、复制发人或管理个人词典。参数均可省略（空对象 {} 即可打开）。",
      inputSchema: {
        query: z.string().optional().describe("可选：初始搜索词（如：发闷、太僵、心里虚）"),
        domain: z.string().optional().describe("可选：初始领域 slug（如 ui-visual-design、personal-lexicon）"),
      },
      _meta: {
        ui: { resourceUri: APP_URI },
        "com.google.antigravity/ui": {
          entrypoints: [
            { type: "aux_pane", title: APP_TITLE },
            { type: "global", title: APP_TITLE },
          ],
        },
      },
    },
    async (args = {}) => {
      const initialQuery = typeof args.query === "string" ? args.query.trim() : "";
      const initialDomain = typeof args.domain === "string" ? args.domain.trim() : "";
      const catalog = bridge.getCatalog();
      const searchRes = bridge.searchLexicon({
        query: initialQuery,
        domain: initialDomain,
        limit: initialQuery ? 12 : 20,
      });
      const personalEntries = bridge.listPersonal();
      const summary = initialQuery
        ? `已打开哥布林语翻译器，检索「${initialQuery}」命中 ${searchRes.hits.length} 条映射。`
        : `已打开哥布林语翻译器（${catalog.domains.length} 个领域、${searchRes.totalMappings} 条映射、${catalog.steeringVerbs.length} 个短动词、${personalEntries.length} 条个人词典）。`;

      return {
        content: [{ type: "text", text: summary }],
        structuredContent: {
          initialQuery,
          initialDomain,
          skillDir: bridge.skillDir,
          totalMappings: searchRes.totalMappings,
          ambiguityHint: searchRes.ambiguityHint,
          matchedVerbs: searchRes.matchedVerbs,
          bannedBuzzwords: catalog.bannedBuzzwords,
          domains: [
            { slug: catalog.personalSlug, file: catalog.personalFile, label: "个人词典", shortLabel: "个人词典" },
            ...catalog.domains,
          ],
          verbs: catalog.steeringVerbs,
          quickModes: catalog.quickModes,
          personalEntries,
          hits: searchRes.hits,
        },
      };
    }
  );

  server.registerTool(
    "goblin_translator_search",
    {
      title: "Search Lexicon",
      description: "App-only in-memory lexicon search across canonical goblin-translator markdown references.",
      inputSchema: {
        query: z.string().optional(),
        domain: z.string().optional(),
        limit: z.number().int().min(1).max(40).optional(),
      },
      _meta: { ui: { visibility: ["app"] } },
    },
    async (args = {}) => {
      const searchRes = bridge.searchLexicon({
        query: args.query ?? "",
        domain: args.domain ?? "",
        limit: args.limit ?? 12,
      });
      return {
        content: [{ type: "text", text: `命中 ${searchRes.hits.length} 条` }],
        structuredContent: {
          hits: searchRes.hits,
          totalMappings: searchRes.totalMappings,
          ambiguityHint: searchRes.ambiguityHint,
          distinctDomains: searchRes.distinctDomains,
          matchedVerbs: searchRes.matchedVerbs,
        },
      };
    }
  );

  server.registerTool(
    "goblin_translator_append_personal",
    {
      title: "Append Personal Entry",
      description: "App-only tool to append or upsert a confirmed mapping into references/personal-lexicon.md.",
      inputSchema: {
        goblin: z.string(),
        term: z.string(),
        domain: z.string(),
        note: z.string().optional(),
        upsert: z.boolean().optional(),
        originalLine: z.number().int().optional(),
        originalGoblin: z.string().optional(),
        originalTerm: z.string().optional(),
      },
      _meta: { ui: { visibility: ["app"] } },
    },
    async (args) => {
      const result = bridge.appendPersonal(args);
      return {
        content: [{ type: "text", text: result.message }],
        structuredContent: result,
      };
    }
  );

  server.registerTool(
    "goblin_translator_delete_personal",
    {
      title: "Delete Personal Entry",
      description: "App-only tool to delete a mapping from references/personal-lexicon.md.",
      inputSchema: {
        line: z.number().int().optional(),
        goblin: z.string().optional(),
        term: z.string().optional(),
      },
      _meta: { ui: { visibility: ["app"] } },
    },
    async (args) => {
      const result = bridge.deletePersonal(args);
      return {
        content: [{ type: "text", text: result.message }],
        structuredContent: result,
      };
    }
  );

  server.registerTool(
    "goblin_translator_list_personal",
    {
      title: "List Personal Entries",
      description: "App-only tool to list personal-lexicon.md entries.",
      inputSchema: {},
      _meta: { ui: { visibility: ["app"] } },
    },
    async () => {
      const personalEntries = bridge.listPersonal();
      return {
        content: [{ type: "text", text: `个人词典共 ${personalEntries.length} 条` }],
        structuredContent: { personalEntries },
      };
    }
  );

  return server;
}

async function main() {
  const opts = parseCliArgs(process.argv.slice(2));
  const server = createServer(opts);
  const transport = new StdioServerTransport();
  await server.connect(transport);

  let closing = false;
  const shutdown = async () => {
    if (closing) return;
    closing = true;
    await server.close().catch(() => {});
    process.exit(0);
  };
  transport.onclose = () => void shutdown();
  process.stdin.on("end", () => void shutdown());
  process.stdin.on("close", () => void shutdown());
  process.on("SIGINT", () => void shutdown());
  process.on("SIGTERM", () => void shutdown());
}

main().catch((err) => {
  process.stderr.write(`[goblin-translator] fatal: ${String(err)}\n`);
  process.exit(1);
});

import fs from "node:fs";
import path from "node:path";
import os from "node:os";
import { fileURLToPath } from "node:url";
import * as esbuild from "esbuild";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const rootDir = path.resolve(__dirname, "..");
const distDir = path.join(rootDir, "dist");
const pluginInstallDir = path.join(os.homedir(), ".gemini", "config", "plugins", "goblin-translator");

fs.mkdirSync(path.join(distDir, "bin"), { recursive: true });
fs.mkdirSync(path.join(distDir, "ui"), { recursive: true });

// 1. Bundle MCP stdio server -> dist/bin/server.mjs
await esbuild.build({
  entryPoints: [path.join(rootDir, "src/server.mjs")],
  outfile: path.join(distDir, "bin/server.mjs"),
  bundle: true,
  platform: "node",
  format: "esm",
  target: "node22",
  banner: {
    js: "#!/usr/bin/env node\nimport { createRequire as __gtCreateRequire } from 'node:module'; const require = __gtCreateRequire(import.meta.url);",
  },
});
fs.chmodSync(path.join(distDir, "bin/server.mjs"), 0o755);

// 2. Bundle browser UI -> single self-contained HTML
const uiResult = await esbuild.build({
  entryPoints: [path.join(rootDir, "src/ui/app.js")],
  bundle: true,
  platform: "browser",
  format: "esm",
  target: "es2022",
  minify: true,
  write: false,
});
const uiJs = uiResult.outputFiles[0].text;
const uiCss = fs.readFileSync(path.join(rootDir, "src/ui/styles.css"), "utf8");
const template = fs.readFileSync(path.join(rootDir, "src/ui/index.template.html"), "utf8");

// Use replacer callbacks so `$` sequences inside bundled JS are preserved literally.
const finalHtml = template
  .replace("/*__INLINE_CSS__*/", () => uiCss)
  .replace("/*__INLINE_JS__*/", () => uiJs);

const outHtmlPath = path.join(distDir, "ui/app.html");
fs.writeFileSync(outHtmlPath, finalHtml, "utf8");

const serverSize = (fs.statSync(path.join(distDir, "bin/server.mjs")).size / 1024).toFixed(1);
const htmlSize = (fs.statSync(outHtmlPath).size / 1024).toFixed(1);
const shouldInstall = process.argv.includes("--install");

if (shouldInstall) {
  // 3. Install bundle into ~/.gemini/config/plugins/goblin-translator/
  fs.mkdirSync(path.join(pluginInstallDir, "bin"), { recursive: true });
  fs.mkdirSync(path.join(pluginInstallDir, "ui"), { recursive: true });
  fs.mkdirSync(path.join(pluginInstallDir, "assets"), { recursive: true });

  fs.copyFileSync(path.join(rootDir, "plugin-meta/plugin.json"), path.join(pluginInstallDir, "plugin.json"));
  fs.copyFileSync(path.join(rootDir, "plugin-meta/mcp_config.json"), path.join(pluginInstallDir, "mcp_config.json"));
  fs.copyFileSync(path.join(rootDir, "plugin-meta/README.md"), path.join(pluginInstallDir, "README.md"));
  fs.copyFileSync(path.join(rootDir, "assets/logo.svg"), path.join(pluginInstallDir, "assets/logo.svg"));
  fs.copyFileSync(path.join(distDir, "bin/server.mjs"), path.join(pluginInstallDir, "bin/server.mjs"));
  fs.chmodSync(path.join(pluginInstallDir, "bin/server.mjs"), 0o755);
  fs.copyFileSync(outHtmlPath, path.join(pluginInstallDir, "ui/app.html"));
  console.log(`Built & installed goblin-translator -> ${pluginInstallDir}`);
} else {
  console.log(`Built goblin-translator -> ${distDir}`);
}
console.log(`  bin/server.mjs: ${serverSize} KB`);
console.log(`  ui/app.html:    ${htmlSize} KB`);

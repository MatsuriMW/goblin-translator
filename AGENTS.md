# 哥布林语翻译器（Goblin Translator）· Workspace Rules

> 公开仓库：`MatsuriMW/goblin-translator`。根目录为通用 Agent Skill，配套 `plugin/` 为 Antigravity MCP App 侧边栏插件源码。

## Goals（项目目标）

- **根目录 Skill**：基于 `SKILL.md` + 单一事实来源 `references/catalog.json` + 9 领域逆向体感词典（126 条映射）+ `scripts/lexicon.py`（三级口语检索、校验、CRUD），把模糊口语表达拆解成高分辨率专业概念、清晰人话或给 AI 的可执行约束（含显式 `Avoid` 与验收信号）。
- **Antigravity MCP App 插件（`plugin/`）**：零 Python 运行时依赖，纯内存 JS 三级检索、3 种快捷模式（`先复述 / 做深 / 反向说人话`）、12 个微调短动词快选、通过官方 `updateModelContext()` 挂上下文胶囊与个人词典 CRUD。
- **离线评测基准（`evals/` + `scripts/benchmark.py`）**：维护检索 35 题（含口语、跨领域、负样本、短动词）与端到端 16 题基准及硬化评分器。

## Non-Goals（非目标）

- 插件运行时不引入 `python3` 子进程或外部 CDN 依赖；`plugin/dist/ui/app.html` 必须保持单文件自包含、零外链。
- 不做黑盒改写或静默覆盖用户意图；高歧义表达先列 2–4 个方向与区分信号供认领，最多追问 2 轮止损。
- 不将个人词典实录提交到公开仓库；`references/personal-lexicon.md` 在公开仓只保留空模板，写入前必须经用户显式确认。
- 构建（`plugin/dist/`）与本机宿主全局安装严格分离，测试绝不污染宿主插件目录。

## 硬红线与单源契约

- `references/catalog.json` 是领域、12 短动词、3 种快捷模式、禁用黑话与软空话的唯一正本；修改后须保证 `SKILL.md` 与 `lexicon.py check` 全量对齐。
- 修改检索逻辑必须保持 Python（`scripts/lexicon.py`）与 JS（`plugin/src/search-engine.mjs`）在全部 35 条检索用例上 100% 一致（`plugin/test/parity.test.mjs`）。
- 公开文件严禁硬编码个人本机路径、私人库名或凭证。

## 本地验证门禁

```sh
python3 scripts/lexicon.py check
python3 -m unittest discover -s scripts -p 'test_*.py' -v
python3 scripts/benchmark.py retrieval
(cd plugin && npm run build && npm test)
```

## PR 规范

- 使用英文小写 `kebab-case` 语义化分支提单一主题 PR；本地验证全绿前一律 `gh pr create --draft`，全绿后再 `gh pr ready`。
- 涉及词库、规则或评分器变更时，同步核对 `README.md` 与 `evals/` 基准快照；未经用户明确确认，禁止直推 `main`、自合并或执行 `git push`。

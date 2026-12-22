# 哥布林语翻译器（Goblin Translator）

把模糊感受、口语吐槽（「哥布林语」）和卡在嘴边的想法，拆解为高分辨率的专业概念、清晰人话或给 AI 的可执行约束。

本仓库是一体化结构：
- **根目录**即符合 Agent Skills 规范的通用 Skill（可直接用 `skillshare` / `npx skills` 或手动复制安装）。
- **`plugin/`** 是配套的 Antigravity 官方 MCP App 侧边栏插件源码，与 Skill 共用同一份词库正本。

## 设计原则

1. **逆向拆轴，不背百科**：从模糊体感出发定位正交专业维度，不罗列教科书释义。
2. **认领优先，两轮止损**：高度歧义的词先列 2–4 个方向供用户认领，避免盲猜；最多追问 2 轮，超过即给出候选终稿。
3. **提升分辨率，严禁黑话**：只在比大白话更精确或能直接控制参数时使用术语；禁用「赋能、抓手、闭环、颗粒度、生态化反、组合拳、链路拉通」等空洞职场包装词。
4. **双模输出 + Avoid 禁用项**：同时提供「给人看的自然精准版」与「给 AI 的可执行约束（含显式禁用项/反模式）」。
5. **个人词典飞轮**：仅在用户确认后将「我的原话 ↔ 精准术语」写入 `references/personal-lexicon.md`，检索时个人词条优先置顶。

## 仓库结构

```text
goblin-translator/
├── SKILL.md                  # 主控协议（触发路由、工作流、篇幅预算、自检门禁）
├── references/               # 9 个领域逆向体感词典（118 条映射）+ personal-lexicon.md
├── scripts/
│   ├── lexicon.py            # 三级中文口语检索（exact/stem/fuzzy）、追加、校验（纯标准库）
│   ├── test_lexicon.py       # 单元测试（10 条用例）
│   └── benchmark.py          # 检索层与端到端 Benchmark 评分器
├── evals/
│   ├── retrieval_cases.json  # 28 条确定性检索用例（16 口语 + 6 跨领域 + 6 无关负样本）
│   ├── e2e_cases.json        # 9 条端到端评测用例（E1–E9）
│   ├── cases.md              # 评测维度与说明
│   └── runs/                 # v1 / v2 / v3 与无 Skill 对照组的实测快照
└── plugin/                   # Antigravity MCP App 侧边栏插件源码
    ├── src/                  # MCP server、词库桥接、侧边栏 UI
    ├── plugin-meta/          # plugin.json / mcp_config.json / README.md
    ├── assets/logo.svg       # 插件图标
    ├── scripts/build.mjs     # esbuild 打包并部署到 ~/.gemini/config/plugins/goblin-translator/
    └── test/server.test.mjs  # 端到端 stdio JSON-RPC 集成测试
```

## 安装与使用

### 1. 作为通用 Skill 安装

```bash
# 使用 skillshare
skillshare install MatsuriMW/goblin-translator --into writing

# 或使用 npx skills
npx skills add MatsuriMW/goblin-translator
```

也可直接克隆到任意客户端的 Skills 目录（例如 `~/.gemini/config/skills/goblin-translator` 或 `~/.claude/skills/goblin-translator`）。

触发示例：
- 「这个界面看着有点发闷，动起来又发飘，帮我翻译成精准说法」
- 「这段代码能跑但我心里很虚，改一处动三处，出错不知哪炸了」
- 「按 `降噪` 和 `去吞错` 重构一下这个组件」

### 2. 安装 Antigravity 侧边栏插件（可选）

需要 Node.js 22+ 与 Python 3.9+。插件提供实时搜索、12 个微调短动词快选、一键 `updateModelContext()` 挂胶囊到下一条消息、一键复制以及收入个人词典：

```bash
cd plugin
npm install
npm run build
npm test
```

构建脚本会自动将自包含产物部署到 `~/.gemini/config/plugins/goblin-translator/`，之后可在 Antigravity 右侧边栏 **`+` 菜单** 选择 **「哥布林语翻译器」** 打开。

## 覆盖领域（9 领域 / 118 条映射）

| 领域文件 | 条目数 | 典型模糊体感 |
| --- | ---: | --- |
| `software-architecture.md` | 14 | 改一处崩三处、两边数据对不上、卡一下、并发出鬼、心里虚 |
| `ui-visual-design.md` | 14 | 看着挤/发闷、看着平没重点、廉价像模板、颜色脏、动起来僵 |
| `video-motion-editing.md` | 13 | 节奏拖、切太碎、镜头像监控、转场土、画面和声音两张皮 |
| `audio-sound-mix.md` | 13 | 声音发闷、刺耳扎耳、单薄发飘、忽大忽小、音效塑料感 |
| `writing-narrative-logic.md` | 13 | 写得散、像 AI 端着、进太慢、总觉哪不对劲、没讲透 |
| `product-workflow.md` | 13 | 步骤太多、越加越难用、看着酷没人用、老卡中间、不敢放手自动跑 |
| `photography-lighting-prompt.md` | 13 | AI 塑料感、光平贴背景、影子丑、构图别扭、贴脸变形 |
| `communication-cognition-decision.md` | 13 | 心里膈应、鸡同鸭讲、一团浆糊、想拒绝怕伤人、表面答应不动 |
| `ai-agent-engineering.md` | 12 | 聊长了变笨、顺手全改了、越改越烂、嘴上说测过其实没跑 |

## 12 个高频微调短动词

| 领域 | 短动词 |
| --- | --- |
| 视觉 / UI | `降噪` · `拉层级` · `加呼吸感` |
| 代码 / 架构 | `收单源` · `入口解析` · `去吞错` |
| 产品 / AI | `降摩擦` · `左移校验` · `加闸口` |
| 写作 / 沟通 | `钢人反驳` · `拆事实` · `钉边界` |

## 实测 Benchmark

**检索层（28 条用例：16 口语变体 + 6 跨领域歧义 + 6 无关负样本）**

| 指标 | v1（字面子串） | v2（三级口语检索） | v3（+AI 领域与个人词典优先） |
| --- | ---: | ---: | ---: |
| `positive_hit_rate` | 50.0% | 100.0% | **100.0%** |
| `domain_recall_at_5` | 44.4% | 100.0% | **100.0%** |
| `cross_domain_complete_rate` | 42.9% | 100.0% | **100.0%** |
| `negative_fp_rate` | 0.0% | 0.0% | **0.0%** |
| 通过用例 | 12/24 | 24/24 | **28/28** |

**端到端盲测（同模型独立上下文，`Core /90` 不含按需加载，保证对照组公平）**

| 组别 | 样本 N | Avg Core /90 | Avg Full /100 | 平均字数 | 零黑话率 | 模式合规率 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| No-Skill Baseline | 7 | 50.4 | N/A | 1819.0 | 71.4% | 57.1% |
| v1 | 4 | 81.5 | 91.5 | 1278.5 | 100.0% | 100.0% |
| v2 | 6 | 89.7 | 99.7 | 683.8 | 100.0% | 100.0% |
| v3 | 4 | **88.5** | **98.5** | **611.5** | **100.0%** | **100.0%** |

## 本地校验与复现

```bash
python3 scripts/lexicon.py check
python3 -m unittest discover -s scripts -p 'test_*.py' -v
python3 scripts/benchmark.py retrieval
```

## License

[MIT](./LICENSE)

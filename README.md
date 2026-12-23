# 哥布林语翻译器（Goblin Translator）

把模糊感受、口语吐槽（「哥布林语」）和卡在嘴边的想法，拆解为高分辨率的专业概念、清晰人话或给 AI 的可执行约束。

本仓库是一体化结构：
- **根目录**即符合 Agent Skills 规范的通用 Skill（可直接用 `skillshare` / `npx skills` 或手动复制安装）。
- **`plugin/`** 是配套的 Antigravity 官方 MCP App 侧边栏插件源码，与 Skill 共用同一份 `references/catalog.json` 与领域词库正本。

## 设计原则

1. **逆向拆轴，有实物先看实物**：从模糊体感出发定位正交专业维度；手头有代码/文案/截图时先读一手对象，原话夹带预设实现手段时先剥出真实问题。
2. **认领优先，两轮止损**：高度歧义的词先列 2–4 个方向与可观测区分信号供用户认领；最多追问 2 轮，超过即给出候选终稿。
3. **提升分辨率，严禁黑话与万能废话**：术语按改变最终产出的幅度排序；禁用 `references/catalog.json` 中的空洞职场词与放进无关项目仍成立的空话。
4. **三块分工零复读 + Avoid + 验收口径**：概念拆解、给人自然精准版、给 AI 的可执行约束（含显式 `Avoid` 与客观验收信号）。
5. **个人词典飞轮（完整 CRUD）**：仅在用户确认后通过 `append`（含 `--upsert`）/ `delete` 维护 `references/personal-lexicon.md`，检索时个人词条优先置顶。

## 仓库结构

```text
goblin-translator/
├── SKILL.md                  # 主控协议（89 行：三种快捷模式、稳定编号门禁 R1–R5、四步流程）
├── references/
│   ├── catalog.json          # 单一事实来源（9 领域、12 短动词、3 种快捷模式、硬黑话与软空话清单）
│   ├── *.md                  # 9 个领域逆向体感词典（126 条映射）
│   └── personal-lexicon.md   # 个人表达盲区词典
├── scripts/
│   ├── lexicon.py            # 三级口语检索（--envelope）、校验（--sync-dir）、upsert、delete
│   ├── test_lexicon.py       # 单元测试（20 条用例）
│   └── benchmark.py          # 检索层与端到端 Benchmark 评分器（含 Avoid 硬扣分与软空话检测）
├── evals/
│   ├── retrieval_cases.json  # 35 条确定性检索用例（20 口语 + 6 跨领域 + 6 负样本 + 3 短动词）
│   ├── e2e_cases.json        # 16 条端到端评测用例（E1–E16，含三种快捷模式/拒接/空话陷阱/手段拆穿/跨界借词）
│   ├── cases.md              # 评测维度与说明
│   └── runs/                 # v1 / v2 / v3 / v4 / v5 与无 Skill 对照组的实测快照
└── plugin/                   # Antigravity MCP App 侧边栏插件源码
    ├── src/                  # 纯内存 JS 三级检索（零 python3 子进程）、MCP server、侧边栏 UI
    ├── plugin-meta/          # plugin.json / mcp_config.json / README.md
    ├── assets/logo.svg       # 插件图标
    ├── scripts/build.mjs     # esbuild 打包至 plugin/dist/；加 --install 部署到 ~/.gemini/config/plugins/goblin-translator/
    └── test/                 # server.test.mjs（端到端 CRUD）+ parity.test.mjs（Python/JS 35 条一致性）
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

需要 Node.js 22+（运行时无需 Python）。插件提供纯内存实时三级检索（个人词典同算法置顶）、跨领域高歧义提示、3 种快捷模式（`先复述 / 做深 / 反向说人话`）、12 个微调短动词快选、一键 `updateModelContext()` 挂胶囊到下一条消息、一键复制以及个人词典新增/编辑/删除：

```bash
cd plugin
npm install
npm run build
npm test
npm run install:plugin
```

`npm run build` 仅构建到 `plugin/dist/`；执行 `npm run install:plugin` 才会将自包含产物部署到 `~/.gemini/config/plugins/goblin-translator/`，之后可在 Antigravity 右侧边栏 **`+` 菜单** 选择 **「哥布林语翻译器」** 打开。

## 覆盖领域（9 领域 / 126 条映射）

| 领域文件 | 条目数 | 典型模糊体感 |
| --- | ---: | --- |
| `software-architecture.md` | 16 | 改一处崩三处、两边数据对不上、卡一下、并发出鬼、心里虚、永远卡住、读写乱序 |
| `ui-visual-design.md` | 17 | 看着挤/发闷、看着平没重点、廉价像模板、颜色脏、动起来僵、感知延迟、没手感、信息气味弱 |
| `video-motion-editing.md` | 14 | 节奏拖、切太碎、镜头像监控、转场土、画面和声音两张皮、缺爆发感 |
| `audio-sound-mix.md` | 13 | 声音发闷、刺耳扎耳、单薄发飘、忽大忽小、音效塑料感 |
| `writing-narrative-logic.md` | 13 | 写得散、像 AI 端着、进太慢、总觉哪不对劲、没讲透 |
| `product-workflow.md` | 13 | 步骤太多、越加越难用、看着酷没人用、老卡中间、不敢放手自动跑 |
| `photography-lighting-prompt.md` | 13 | AI 塑料感、光平贴背景、影子丑、构图别扭、贴脸变形 |
| `communication-cognition-decision.md` | 13 | 心里膈应、鸡同鸭讲、一团浆糊、想拒绝怕伤人、表面答应不动 |
| `ai-agent-engineering.md` | 14 | 聊长了变笨、顺手全改了、越改越烂、嘴上说测过其实没跑、空真测试、逃生舱注释 |

## 12 个高频微调短动词

完整 `action` 与 `avoid` 定义统一收敛于 `references/catalog.json`：

| 领域 | 短动词 |
| --- | --- |
| 视觉 / UI | `降噪` · `拉层级` · `加呼吸感` |
| 代码 / 架构 | `收单源` · `入口解析` · `去吞错` |
| 产品 / AI | `降摩擦` · `左移校验` · `加闸口` |
| 写作 / 沟通 | `钢人反驳` · `拆事实` · `钉边界` |

## 实测 Benchmark（硬化评分器同口径重评）

**检索层（35 条用例：20 口语变体 + 6 跨领域歧义 + 6 无关负样本 + 3 短动词）**

| 指标 | v1（字面子串） | v3（三级检索） | v5（+`--envelope`/短动词/高杠杆术语/双端一致性） |
| --- | ---: | ---: | ---: |
| `positive_hit_rate` | 50.0% | 100.0% | **100.0%** |
| `domain_recall_at_5` | 44.4% | 100.0% | **100.0%** |
| `cross_domain_complete_rate` | 42.9% | 100.0% | **100.0%** |
| `verb_hit_rate` | N/A | N/A | **100.0%** |
| `negative_fp_rate` | 0.0% | 0.0% | **0.0%** |
| 通过用例 | 12/24 | 28/28 | **35/35** |

**端到端盲测（同口径硬化评分：含 `Avoid` 行级硬扣分、软空话扣分与快捷模式）**

| 组别 | 样本 N | Avg Core /90 | Avg Full /100 | 平均字数 | Clean（无黑话/空话） | ModeOK | Verify 信号 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| No-Skill Baseline | 7 | 49.0 | N/A | 1819.0 | 71.4% | 28.6% | 50.0% |
| Articulate v3 | 4 | 87.2 | 97.2 | 611.5 | 100.0% | 75.0% | 100.0% |
| v4_shift_left | 7 | 87.1 | 97.1 | 796.7 | 100.0% | 100.0% | 100.0% |
| **v5_aligned** | 10 | **87.7** | **97.2** | **514.4** | **100.0%** | **100.0%** | **100.0%** |

## 本地校验与复现

```bash
python3 scripts/lexicon.py check --sync-dir ~/.config/skillshare/skills/writing/goblin-translator
python3 -m unittest discover -s scripts -p 'test_*.py' -v
python3 scripts/benchmark.py retrieval --save evals/runs/retrieval_v5_after.json
python3 scripts/benchmark.py score-e2e evals/runs/e2e_baseline_no_skill.json evals/runs/e2e_v3.json evals/runs/e2e_v4.json evals/runs/e2e_v5.json
cd plugin && npm run build && npm test && npm run install:plugin
```

## License

[MIT](./LICENSE)

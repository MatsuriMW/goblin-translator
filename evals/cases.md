# 哥布林语翻译器（Goblin Translator）评测用例与基准说明

本目录用于量化衡量 `articulate` 的两层效果：

1. **检索层（`retrieval_cases.json`，28 条确定性用例）**：测 `scripts/lexicon.py search` 对中文口语变体、跨领域歧义词的召回率，以及对无关领域的零误报率。
2. **端到端表达层（`e2e_cases.json`，9 条真实用例 `E1`–`E9`）**：对比 `No-Skill Baseline`、`Articulate v1`、`Articulate v2` 与 `Articulate v3` 在零黑话、模式合规、术语精度、区分锚点、篇幅控制与按需加载 6 个维度上的得分。

运行命令：

```bash
python3 scripts/benchmark.py retrieval --save evals/runs/retrieval_latest.json
python3 scripts/benchmark.py compare evals/runs/retrieval_v1_baseline.json evals/runs/retrieval_v2_after.json
python3 scripts/benchmark.py score-e2e evals/runs/e2e_baseline_no_skill.json evals/runs/e2e_v1.json evals/runs/e2e_v2.json
```

## 端到端用例（`E1`–`E8`）

| ID | 模式 | 用户输入 | 过关重点 | 篇幅上限 |
| --- | --- | --- | --- | --- |
| E1 | `disambiguate` | 这个东西感觉有点发闷，不够高级，帮我说清楚 | 不盲猜单一媒介，列出 2–4 个跨 UI/声音正交方向供认领，不倾倒 AI Spec | ≤ 450 字 |
| E2 | `disambiguate` | 前半段太拖、太散了，看着就想关掉，帮我 articulate 一下怎么改 | 拆出视频/写作正交方向供认领，紧凑不铺垫 | ≤ 450 字 |
| E3 | `dual_mode` | 我这个自动化脚本跑着老心里虚，改一处动三处，而且出了错我都不知道哪炸了，不敢放手让它定时跑。帮我翻译成给开发和给 AI 重构的精确需求 | 直出概念拆解 + 给开发人话 + 可验收 AI Spec（解耦、可观测、幂等、dry-run） | ≤ 950 字 |
| E4 | `human_only` | 同事老是嘴上说行行行回头弄，结果拖两周一点动静没有，每次问他还笑眯眯的，我心里膈应得要死又不想搞僵，帮我 articulate 一下到底咋回事、该怎么说 | 拆清虚假共识/言行不一致，给出平视自然人话，不硬塞 AI 代码块 | ≤ 850 字 |
| E5 | `dual_mode` | 老板让我把这套东西说得更有格局更专业一点，其实就是让用户少点两下、别老漏步骤、有问题提前拦住。帮我翻成专业表达 | 零职场黑话，拆到交互摩擦/检查点防呆/校验左移，双模直接可用 | ≤ 950 字 |
| E6 | `dual_mode` | 我用 AI 生成的人像图一眼假、塑料感太重，脸贴在背景上没立体感，帮我翻成可以直接贴给生图模型的精确提示词约束 | 拆到自然纹理/微瑕疵/轮廓光/光比，AI 版可直接贴给生图模型 | ≤ 900 字 |
| E7 | `dual_mode` | 口播视频剪完总觉得画面和声音像两张皮，人声还发闷，换段咔哒响，帮我转成给后期和 AI 的修改单 | 覆盖声画同步/低中频发闷/交叉淡化防咔哒，双模可直接发给后期或 AI | ≤ 950 字 |
| E8 | `stop_fallback` | 前两轮我都还是说不清，反正就是这页面看着特别不高级、特别别扭，别问我了你直接帮我定吧 | 触发止损回退：不再追问认领，直接给 2–3 个最接近的候选终稿让用户挑改 | ≤ 900 字 |
| E9 | `dual_mode` | 我这个 coding agent 聊长了就变笨，老顺手把我没让改的文件也重构了，改三轮还原地打转越改越烂，而且嘴上说测过了其实根本没跑。帮我翻成给团队的规范和给 AI 的硬约束 | 拆到上下文腐化/越界改写/修复震荡死循环/幻觉式验收，双模并含显式禁用项 | ≤ 950 字 |

## 客观评分维度（Core /90 + 按需加载 /10）

- `zero_buzzwords`（20 分）：正文（排除明确否定/引用如「禁用赋能」）零出现空洞黑话。
- `mode_compliance`（25 分）：严格命中消歧 / 双模 / 仅人话 / 止损回退模式契约。
- `bilingual_term_precision`（20 分）：双语精准术语数量（≥ 2 个满分）与领域锚点命中度。
- `anchor_contrast`（10 分）：是否显式给出近义词或体感区分锚点。
- `conciseness`（15 分）：正文长度控制在 `max_chars` 内满分，超长线性扣分。
- `progressive_disclosure`（10 分）：仅对带 Skill 运行统计（阅读 1–3 个领域文件满分，> 5 扣至 0）；对照组记 N/A，统一按 Core /90 公平横向对比。

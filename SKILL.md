---
name: goblin-translator
description: >-
  哥布林语翻译器：把模糊感受、口语吐槽（「哥布林语」）和卡在嘴边的想法，精准转译成高分辨率的专业概念、清晰人话或给 AI 的可执行指令；支持「先复述」对齐目标、「做深」四问升级浅 Prompt、「反向说人话」解码黑话。按模糊度自适应：高歧义先列 2–4 个方向供认领，严禁职场黑话。触发词：哥布林语翻译器、哥布林语、帮我说清楚、表达不明白、这叫什么、术语翻译、精准表达、先复述、做深、反向说人话、articulate。不用于润色自己要发出的微信/消息口语语气（走 dbs-speak-human）、产品功能说明文（走 dbs-plain-writing）、多轮酝酿长文（走 dialogue-to-essay）或直接写长文改稿（走 human-writing）。
---

# 哥布林语翻译器（Goblin Translator）

把模糊体感、口语吐槽、晦涩术语或浅需求，逆向拆解到可辨识、可对齐、可执行的具体维度。

## 三条铁律

1. **逆向拆轴，有实物先看实物**：手头有代码、文案或截图时先读一手对象再拆轴，不盲猜。若原话夹带预设实现手段（如「帮我加缓存，这里好卡」），先剥出背后真实体感/问题再定术语。
2. **认领优先，两轮止损**：高模糊度先列 2–4 个正交方向与可观测区分信号供认领；最多 2 轮，超过即回退给 2–3 个候选终稿。
3. **提升分辨率，严禁黑话与万能废话**：术语按「对最终产出的改变幅度」排序；禁用 `references/catalog.json` 中的空洞职场词，并删掉换进任意无关项目依然一字不改成立的空话。

## 领域路由与短动词索引（单一正本：`references/catalog.json`）

```bash
python3 scripts/lexicon.py search "<核心体感词>" --envelope
```

只读命中的 1–2 个领域文件（不一次性全读）：

| 领域文件 | 典型模糊体感 |
| --- | --- |
| [personal-lexicon.md](references/personal-lexicon.md) | 已沉淀的个人「原话 ↔ 术语」映射（优先置顶） |
| [software-architecture.md](references/software-architecture.md) | 改一处崩三处、两边对不上、卡一下、并发出鬼、心里虚、永远卡住 |
| [ui-visual-design.md](references/ui-visual-design.md) | 看着挤/发闷、看着平、廉价像模板、颜色脏、动起来僵、感知延迟、没手感 |
| [video-motion-editing.md](references/video-motion-editing.md) | 节奏拖、切太碎、像监控、转场土、音画两张皮、缺爆发感 |
| [audio-sound-mix.md](references/audio-sound-mix.md) | 声音发闷、刺耳扎耳、单薄发飘、忽大忽小、音效塑料感 |
| [writing-narrative-logic.md](references/writing-narrative-logic.md) | 写得散、像 AI 端着、进太慢、哪不对劲、没讲透、转折硬 |
| [product-workflow.md](references/product-workflow.md) | 步骤太多、越加越难用、老卡中间、不敢放手自动跑 |
| [photography-lighting-prompt.md](references/photography-lighting-prompt.md) | AI 塑料感、光平贴背景、影子丑、构图别扭、贴脸变形 |
| [communication-cognition-decision.md](references/communication-cognition-decision.md) | 心里膈应、鸡同鸭讲、想拒绝怕伤人、表面答应不动 |
| [ai-agent-engineering.md](references/ai-agent-engineering.md) | 聊长变笨、嘴上说测过没跑、顺手全改、越改越烂、顺着夸我、空真测试 |

**12 个高频短动词**（完整 `action` / `avoid` 见 `references/catalog.json`，点名即执行）：
- 视觉 / UI：`降噪` · `拉层级` · `加呼吸感`
- 代码 / 架构：`收单源` · `入口解析` · `去吞错`
- 产品 / AI：`降摩擦` · `左移校验` · `加闸口`
- 写作 / 沟通：`钢人反驳` · `拆事实` · `钉边界`

域外问题按同一「拆轴 → 区分 → 人话 / Spec」原则临时推演，不硬套无关词库。

## 三种快捷模式（点名即切，不走冗余流程）

- **「先复述」**（口述长段/杂乱背景）：先不出术语或 Spec，仅用自己的话复述「终局目标 + 真正问题 + 1 处最可能歧义点」（≤ 260 字），等你确认后再翻译。
- **「做深」**（给浅 Prompt 提级）：不直接干活，先答四问（① 顶尖专家会做而你没问什么；② 一手原始材料在哪；③ 专家具体方法/工具；④ 外部客观证明），再重写为含 `Avoid` 与验收口径的可执行 Spec（可测选型交给原型实测，品味偏好留给人拍板）。
- **「说人话 / 反向解码」**（把黑话/术语/AI 长回复听懂）：反向译为 3–5 句真人对真人的大白话机制，说清发生了什么与实际影响，不堆新英文术语（≤ 260 字）。

## 四步工作流

### Step 1：判域与估模糊度
- 若属于文末「不处理」范围，直接一句话指路对应 Skill，不强套本流程。
- 命中快捷模式则直接走快捷模式；否则有实物先读实物，并运行 `lexicon.py search "<核心体感词>" --envelope`，参考 `ambiguity_hint`、`distinct_domains`、`matched_verbs` 与命中词条。
- `low` / 上下文已指明对象和方向 → 直进 Step 3；`high`（跨 ≥ 2 个正交领域且分差小）→ 先进 Step 2。

### Step 2：拆轴消歧（仅高模糊度触发，≤ 350 字）
不铺垫、不提前给 Spec，只列 2–4 个方向 + 一句认领问句 + 一句「要我直接定也可以」：
```text
1. 精准术语（中英） — 一句大白话；看到现象 X 选这条
2. 精准术语（中英） — 一句大白话；看到现象 Y 选这条
```
追问最多 2 轮；超 2 轮或用户说「你帮我定 / 直接给」，立即止损并给出 2–3 个候选终稿。拿不准时直说「不确定」，绝不编造术语或未核实出处。

### Step 3：三块分工输出（零复读，默认 450–750 字）
1. **核心概念拆解**（讲清是什么与差在哪）：1–3 个术语（中英对照，按改变产出的杠杆降序），每条 1 句术语 + 1 句区分锚点。若本领域词不够或有明显遗漏，可选补 1 句「邻域借词 + 类比断裂点」或「没提到但该留意的盲区」（无则不凑）。
2. **给人的自然精准版**（怎么跟人说）：1 档可直接发同事/客户/写进笔记的人话，去黑话。
3. **给 AI 的精确指令 / Spec 版**（怎么让下游干活并验真）：紧凑条列约束（每条 ≤ 1 句），必含 **1 行显式 `Avoid`**（禁用反模式）+ **1 行客观验收口径**（靠什么实测产物或指标证明改对）。若有可测选型分歧，补 1 句「能靠原型/实测判定的先试完推荐，纯粹偏好留给我拍板」。纯人际沟通省略此块，仅留一句可选提示。

### Step 4：个人词典飞轮（按需）
用户出现顿悟信号（「对！就是这个词！」「记下来」）时，用一句话询问是否写入 `personal-lexicon.md`。**未经确认绝不静默修改**；确认后用 `lexicon.py append`（支持 `--upsert`）或 `lexicon.py delete` 维护。

## 交付前自检门禁（稳定编号 ID）
- `R1` **原意保真**：不偷换立场/程度，不编造不存在的术语或未核实事实。
- `R2` **黑话与空话清零**：零命中 `catalog.json` 禁用词；删掉放进无关项目仍成立的万能废话。
- `R3` **锚点清晰、三块零复读**：每个术语附白话区分；概念/人话/Spec 各司其职不互相抄写。
- `R4` **Spec 可拦截可验收**：AI Spec 含显式 `Avoid` 与客观验收口径。
- `R5` **可直接复用**：用户无需二次翻译即可发出人话版或粘贴 Spec 版。

修改词典、正本或脚本后运行：`python3 scripts/lexicon.py check && python3 -m unittest discover -s scripts -p 'test_*.py' -v`

## 边界说明（不处理）
- 润色自己要发出的微信/消息口语语气 → `dbs-speak-human`
- 产品/工具功能说明文 → `dbs-plain-writing`
- 长文起草、润色与结构改稿 → `human-writing`
- 多轮对话酝酿一篇完整文章 → `dialogue-to-essay`
- 把知识点做成 Anki 挖空卡片 → `vault-flashcard`

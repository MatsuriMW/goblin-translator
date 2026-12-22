export const PERSONAL_FILE = "personal-lexicon.md";
export const PERSONAL_SLUG = "personal-lexicon";

export const DOMAINS = [
  { slug: "software-architecture", file: "software-architecture.md", label: "软件与架构", shortLabel: "代码架构" },
  { slug: "ui-visual-design", file: "ui-visual-design.md", label: "UI 与视觉设计", shortLabel: "UI 视觉" },
  { slug: "video-motion-editing", file: "video-motion-editing.md", label: "视频剪辑与动效", shortLabel: "视频动效" },
  { slug: "audio-sound-mix", file: "audio-sound-mix.md", label: "声音与混音", shortLabel: "声音混音" },
  { slug: "writing-narrative-logic", file: "writing-narrative-logic.md", label: "写作与逻辑", shortLabel: "写作逻辑" },
  { slug: "product-workflow", file: "product-workflow.md", label: "产品与工作流", shortLabel: "产品流程" },
  { slug: "photography-lighting-prompt", file: "photography-lighting-prompt.md", label: "摄影灯光与生图", shortLabel: "摄影生图" },
  { slug: "communication-cognition-decision", file: "communication-cognition-decision.md", label: "沟通认知与决策", shortLabel: "沟通决策" },
  { slug: "ai-agent-engineering", file: "ai-agent-engineering.md", label: "AI Agent 工程", shortLabel: "AI 工程" },
];

export const DOMAIN_BY_FILE = new Map(DOMAINS.map((d) => [d.file, d]));
export const DOMAIN_BY_SLUG = new Map(DOMAINS.map((d) => [d.slug, d]));

export const STEERING_VERBS = [
  {
    id: "declutter",
    verb: "降噪",
    group: "视觉 / UI",
    action: "删掉不承载信息的边框、徽章、渐变与厚阴影，保留 1 种主强调色（面积 ≤ 10%）",
    avoid: "禁用无意义角标、发光特效与嵌套圆角卡片（Box Soup）",
  },
  {
    id: "hierarchy",
    verb: "拉层级",
    group: "视觉 / UI",
    action: "拉开标题/正文/元信息 3 档字号字重对比，整屏只保留 1 个高对比主操作",
    avoid: "禁用所有文字与按钮同样抢眼的扁平主次关系",
  },
  {
    id: "whitespace",
    verb: "加呼吸感",
    group: "视觉 / UI",
    action: "放宽内外边距至 4px/8px 阶梯，次要元信息折叠或降级到浅灰小字",
    avoid: "禁用过紧内边距与首层堆满次要字段",
  },
  {
    id: "ssot",
    verb: "收单源",
    group: "代码 / 架构",
    action: "指定唯一权威数据源（SSOT），其余副本改为只读派生视图并隔离副作用",
    avoid: "禁用全局隐式共享可变状态与多份状态各自修改",
  },
  {
    id: "parse-boundary",
    verb: "入口解析",
    group: "代码 / 架构",
    action: "采用 Parse, don't validate——在输入边界一次性校验并收窄为合法结构",
    avoid: "禁用在内部各层零散判空或使用过宽类型",
  },
  {
    id: "no-swallow",
    verb: "去吞错",
    group: "代码 / 架构",
    action: "清零静默空 catch，在边界层保留原始 cause 并附操作步骤与输入摘要",
    avoid: "禁用 catch 后悄悄返回空值或只报一句泛泛失败",
  },
  {
    id: "reduce-friction",
    verb: "降摩擦",
    group: "产品 / AI",
    action: "合并高频路径中的多余点击与弹窗，为重复参数设置合理默认值",
    avoid: "禁用用多次无意义二次确认打断常规操作",
  },
  {
    id: "shift-left",
    verb: "左移校验",
    group: "产品 / AI",
    action: "将格式、依赖与冲突检查前置到提交前/构建期，就地给出具体可修正原因",
    avoid: "禁用仅靠文档提醒或事后返工修补拦截高频错误",
  },
  {
    id: "gate",
    verb: "加闸口",
    group: "产品 / AI",
    action: "为删除、覆写、外发等不可逆副作用加 dry-run 预览与显式人工确认",
    avoid: "禁用无预演保护直接执行不可逆外部写入",
  },
  {
    id: "steelman",
    verb: "钢人反驳",
    group: "写作 / 沟通",
    action: "先不丑化地复述对方最有力版本，再精准指出它在哪个边界条件下失效",
    avoid: "禁用稻草人歪曲或上来直接贴标签否定",
  },
  {
    id: "split-facts",
    verb: "拆事实",
    group: "写作 / 沟通",
    action: "将混乱表达拆成「已确认事实 / 主观推测 / 待决问题 / 可选行动」四项",
    avoid: "禁用把客观事实、情绪猜测与方案混成一句话",
  },
  {
    id: "set-boundary",
    verb: "钉边界",
    group: "写作 / 沟通",
    action: "明确单一负责人、具体交付物、截止时间与做不了时的直说退路",
    avoid: "禁用「回头弄」「再看看」等无时间锚点的虚假共识",
  },
];

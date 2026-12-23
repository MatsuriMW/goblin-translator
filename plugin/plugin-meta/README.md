# 哥布林语翻译器（Goblin Translator）

Antigravity 官方 MCP App 侧边栏插件，与 `goblin-translator` Skill 共用同一份词库正本（`references/catalog.json` 与领域 `.md` 表），运行时读取词库目录，零外部 Python 子进程依赖。

## 功能

- **实时纯内存逆向检索**：输入模糊体感（如 `发闷`、`太僵`、`心里虚`、`越改越烂`），在纯内存 JS 引擎中执行与 `scripts/lexicon.py` 对齐的三级匹配，并返回跨领域高歧义提示。
- **12 个高频微调短动词**：一键勾选 `降噪 / 拉层级 / 加呼吸感 / 收单源 / 入口解析 / 去吞错 / 降摩擦 / 左移校验 / 加闸口 / 钢人反驳 / 拆事实 / 钉边界`。
- **一键挂胶囊**：通过官方 `updateModelContext()` 将选中的维度与短动词挂为下一条消息的上下文胶囊，发送前完全可控。
- **复制与个人词典增删改**：支持一键复制给 AI / 给人的精准表达，并可直接将新认领的「原话 ↔ 精准术语」收入、编辑或删除 `personal-lexicon.md`（稳定身份防误覆写、行号防误删、拦截禁用黑话）。

## 源码仓库

https://github.com/MatsuriMW/goblin-translator（`plugin/` 目录）

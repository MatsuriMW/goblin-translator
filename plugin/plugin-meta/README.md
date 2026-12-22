# 哥布林语翻译器（Goblin Translator）

Antigravity 官方 MCP App 侧边栏插件，与全局 Skill `goblin-translator` 共用同一份词库正本（`~/.config/skillshare/skills/writing/goblin-translator/`）。

## 功能

- **实时逆向检索**：输入模糊体感（如 `发闷`、`太僵`、`心里虚`、`越改越烂`），走本地 `scripts/lexicon.py search --json` 三级匹配返回正交专业维度。
- **12 个高频微调短动词**：一键勾选 `降噪 / 拉层级 / 加呼吸感 / 收单源 / 入口解析 / 去吞错 / 降摩擦 / 左移校验 / 加闸口 / 钢人反驳 / 拆事实 / 钉边界`。
- **一键挂胶囊**：通过官方 `updateModelContext()` 将选中的维度与短动词挂为下一条消息的上下文胶囊，发送前完全可控。
- **复制与个人词典**：支持一键复制给 AI / 给人的精准表达，并可直接将新认领的「原话 ↔ 精准术语」收入 `personal-lexicon.md`（自动防重、拦截职场黑话，四端同步生效）。

## 源码仓库

https://github.com/MatsuriMW/goblin-translator（`plugin/` 目录）

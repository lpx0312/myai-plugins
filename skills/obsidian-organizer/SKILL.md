---
name: obsidian-organizer
description: "Use when organizing notes, extracting tags, migrating old #tag format, optimizing metadata, or establishing note links. Coordinates with official obsidian-skills for vault operations and formatting. Classifies notes by type (install/principle/troubleshooting/incident/postmortem/change/sop/reference) and enforces type-specific must-keep fields with concise Chinese output."
---

# Obsidian 笔记智能组织器

整理 Obsidian 笔记库：判定文档类型 → 补元数据 → 按类型精简正文 → 建立关联。

**核心价值**：note_type 分类 + 必留字段清单 + 精简规则 + Wikilink 验证

---

## 技能协作架构

| 官方 skill | 用途 | 本 skill 何时调用 |
|---|---|---|
| obsidian-cli | search / read / property:set | 定位、读取、写元数据 |
| obsidian-markdown | wikilink、callout、表格、代码块 | 正文格式规范 |
| defuddle | 网页 → Markdown | 导入网页内容 |
| json-canvas | 关系图谱 | 梳理笔记关系 |
| obsidian-bases | 索引视图 | 按 note_type / category 建视图 |

命令细节见各官方 skill，此处不重复。

---

## 核心工作流程

```
search 定位 → read 读取 → 判定 note_type → categorize_note 取建议
→ 补元数据 → 按必留字段精简正文 → 建关联（验证）→ 写回 → 检查清单
```

1. **定位** → `obsidian-cli search`
2. **读取** → `obsidian-cli read`
3. **判定 note_type** → 按内容判定（见「文档类型」），不只看文件名
4. **取建议** → `python scripts/categorize_note.py <文件>`，拿 tags / category 建议
5. **补元数据** → `obsidian-cli property:set` 写 note_type、tags、category
6. **精简正文**（三遍，顺序固定）
   - 6a **结构去重** → `python scripts/find_duplicates.py <文件>`：按报告把重复的数字 / 代码块 / 章节合并到一处，其他位置改写「见 X 节」
   - 6b **边缘裁剪** → 对照「必留字段」，超出 note_type 范围的内容删除、降为链接或移入附录
   - 6c **措辞压缩** → `python scripts/ste-lint-zh.py --disable semicolon <文件>`：硬违规清零，再过下方措辞规则
7. **建立关联** → 添加 wikilink，**添加前必须验证目标存在**
8. **写回** → 正文用 Edit；元数据单篇 `property:set`，批量 `scripts/add_metadata.py`
9. **过检查清单**

---

## 文档类型（note_type）

新笔记必填，旧笔记整理时补。固定 8 种：

| note_type | 含义 | 模板 | 结尾必带 |
|---|---|---|---|
| install | 安装部署、环境搭建 | assets/templates/tutorial.md | 参考资源 |
| principle | 原理解析、机制说明 | assets/templates/knowledge.md | 参考资源 |
| troubleshooting | 故障排查、定位记录 | assets/templates/troubleshooting.md | — |
| incident | 应急处置、故障恢复 | assets/templates/incident.md | — |
| postmortem | 事故复盘 | assets/templates/postmortem.md | — |
| change | 变更、升级、迁移 | assets/templates/change.md | — |
| sop | 标准流程、巡检、值班手册 | assets/templates/sop.md | 参考资源 |
| reference | 命令/配置速查、工具说明 | assets/templates/links.md | 参考资源 |

巡检归 `sop`；监控告警、性能容量按内容归 `principle` 或 `sop`。

---

## 必留字段（按类型，精简时禁止删）

| note_type | 必须保留 | 可以删 |
|---|---|---|
| install | 版本、架构、依赖、命令、路径、端口、预期输出、验证点、回滚 | 每步的"为什么"、重复的前置条件 |
| principle | 机制、数据流/时序、边界条件、例外、未验证标记 | 类比、空泛评价、重复总结 |
| troubleshooting | 现象、影响面、时间线、**排除路径**、根因 | 情绪化描述、方案优劣对比 |
| incident | 触发条件、决策依据、步骤、验证点、失败分支、回滚 | 背景铺垫、与操作无关的原理 |
| postmortem | 影响数字、时间线、直接原因、根本原因、行动项（Owner+期限） | 形容词、责任评价、重复叙述 |
| change | 影响面、维护窗口、与 SOP 的差异、回滚触发条件 | 完整步骤（引用 SOP）、过长背景 |
| sop | 前置条件、步骤、验证、失败处理、回滚 | 步骤之间的解释 |
| reference | 命令、参数、适用版本、输出示例 | 每条命令的解释段落 |

**精简只删"可以删"列的措辞，不得删"必须保留"列的任何字段。**

troubleshooting 的**排除路径**不能删：查过但没命中的假设决定下次能否跳步。

---

## 精简规则（只压措辞）

- 删客套与填充：好的/让我来/需要注意的是/简单来说/事实上/一般来说
- 删甩责与空泛：可能需要根据实际情况/至关重要/具有重要意义
- 删无出处引用：研究表明/根据最佳实践（没有来源就删）
- 合并同义重复：换句话说/也就是说/同一句换个说法
- 同一概念全篇一个名字：用户/客户、删除/移除 混用算冗余（ste-lint-zh 的 synonym-rotation 规则检出）
- 删总结印章：总而言之/一句话总结——直接给结论
- 不复述问题，不写结尾推销（如果你需要我可以…）
- 句式：`首先/其次/最后` → 直接分点；`由于…因此` → `A → B`；`不是 X 而是 Y` → 直接说 Y
- 零改动区：代码块、命令、报错原文、路径、frontmatter、表格数据

---

## 元数据规范

```yaml
---
note_type: install  # 必填，见「文档类型」
tags:               # 3-7 个，标签名 = 搜索词，不用 emoji
  - Linux
  - Linux/网络配置
  - ens33转eth0
category: SRE/Linux/网络配置  # 主分类，单值，2-3 层
---
```

可选字段：`created` / `updated` / `status`（可用 emoji）/ `difficulty` / `importance` / `sources`（纯 URL）。

- 标签树、category 映射、提取规则、旧格式迁移 → [references/tag_taxonomy.md](references/tag_taxonomy.md)
- 字段细节、标题 emoji、文件命名、图片处理 → [references/formatting_guide.md](references/formatting_guide.md)

---

## Wikilink 验证规则（强制）

**添加任何 `[[笔记名]]` 之前，必须确认目标笔记存在且名称完全匹配。**

```bash
obsidian search query="笔记关键词" limit=10
```

- 文件名 `03 - kubectl proxy.md` → 链接目标是 `[[03 - kubectl proxy]]`，不是 `[[kubectl proxy]]`
- 目标不存在 → **不添加**（推荐），或先创建空笔记再关联
- 模板占位一律用 HTML 注释，不写假 wikilink

> [!WARNING] `related` 字段禁止使用 `[[wikilink]]`
> 链接只能放在正文末尾的 `## 📚 相关笔记`。

---

## 脚本工具

| 脚本 | 用途 | 何时调用 |
|---|---|---|
| `scripts/categorize_note.py <文件>` | 推断 note_type，建议 tags / category（不改文件） | 流程第 4 步 |
| `scripts/add_metadata.py <目录或文件>` | 批量补 frontmatter（含 note_type）、迁移旧 `#标签`、保留 sources 等已有字段 | 旧笔记批量整理 |
| `scripts/find_duplicates.py <文件...>` | 结构级重复：数字多处出现、相似代码块、章节重叠（只报告，`--json` 结构化） | 流程 6a |
| `scripts/ste-lint-zh.py --disable semicolon <文件>` | 句子级措辞：套话、名词化、长句、同义轮换（vendor 自 [asd-ste100-skill-zh](https://github.com/lemonhall/asd-ste100-skill-zh)，MIT，许可见 `scripts/vendor/`） | 流程 6c |
| `scripts/update_timestamps.py <目录或文件>` | 批量更新 `updated` 字段 | 整理完成后 |
| `scripts/note_rules.py` | 共享规则：note_type 关键词、category 映射 | 改推断规则只改这里 |

note_type 按文件名优先、H1-H3 标题次之推断；推不出时 `add_metadata` 留空并在末尾列出，由 AI 手动补。

两个 linter 都只报告不改动。ste-lint-zh 对表格行不友好（单元格用分号是常规写法），所以默认禁用 `semicolon`；`passive-voice` / `vague-word` 是建议级，不阻塞。find_duplicates 报的「同值不同字段」（limit 与 memsw.limit 恰好相等）不是重复，需人工判断。

---

## 执行检查清单

- [ ] 1. 判定 `note_type`，套对应模板
- [ ] 2. `obsidian-cli search` 定位笔记
- [ ] 3. `obsidian-cli read` 读取内容
- [ ] 4. 精简三遍已做：find_duplicates 无未处理重复、必留字段外的内容已裁、ste-lint-zh 硬违规为 0
- [ ] 5. 迁移旧格式 `#标签` 到 frontmatter
- [ ] 6. `property:set` 写 note_type、tags、category
- [ ] 7. H2 标题加 emoji 前缀（`## 🧩 一、概念`），H1 可加状态 emoji
- [ ] 8. 每个 wikilink 都验证过目标存在、名称完全匹配
- [ ] 9. `related` 字段无 wikilink；链接在 `## 📚 相关笔记`
- [ ] 10. 图片：稳定外链保留，临时 URL 才本地化

---

## 参考文档

- [标签分类体系](references/tag_taxonomy.md) — 标签树、category 映射、提取规则、旧格式迁移
- [格式规范](references/formatting_guide.md) — 字段细节、标题 emoji、文件命名、图片处理
- [常见问题](references/faq.md) — sources vs 参考资源、表格取舍、类型判定

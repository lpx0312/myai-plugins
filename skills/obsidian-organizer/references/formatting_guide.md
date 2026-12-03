# Obsidian 格式规范速查

wikilink、callout、代码块、表格等通用格式见官方 obsidian-markdown skill。本文只放 obsidian-organizer 特有约定。

## Frontmatter 字段约束

必需 / 可选字段清单见 SKILL.md「元数据规范」，此处只写约束。

### tags
- 列表，`-` 分隔，3-7 个
- 层级用 `/`，最多 2-3 层
- ⚠️ 不要用 emoji
- 场景信息由 `note_type` 表达，不再加「安装配置/故障排查」类场景标签

### category
- 单值，2-3 层
- 目录名的简化形式，映射规则见 [tag_taxonomy.md](tag_taxonomy.md)

### status
- 枚举：`✅ 已验证` / `🚧 草稿` / `🔄 进行中` / `❌ 已废弃`
- ⚠️ status 可以用 emoji，tags 不可以

```yaml
# ✅ 正确
status: ✅ 已验证
tags:
  - 状态/已验证

# ❌ 错误
tags:
  - 状态/✅ 已验证
```

### 其他可选字段

| 字段 | 格式 |
|---|---|
| created | `2026-01-23` |
| updated | `2026-01-23T22:26` |
| difficulty | `初级/中级/高级` |
| importance | `低/中/高` |
| sources | 纯 URL 列表，不支持 `[标题](URL)` |

## 文档结构

结构由 note_type 决定，套 `assets/templates/` 对应模板。通用规则：

- `#` H1：仅 1 个，可加状态 emoji
- `##` H2：主要章节，加 emoji 前缀
- `###` H3：子主题
- `####` H4：细节
- 结尾固定：`## 📚 相关笔记`（wikilink）+ `## 🔗 参考资源`（外部 URL，按需）

### 标题 Emoji

| Emoji | 适用 |
|---|---|
| 📖 | 概述/背景 |
| 🧩 | 核心概念/要素 |
| 🔧 | 工具/方法/步骤 |
| ⚙️ | 配置/参数 |
| 🧠 | 原理/分析 |
| 🪄 | 技巧 |
| 🧼 | 格式/清理 |
| 🧪 | 示例/实战 |
| 🧾 | 模板/清单/速查 |
| 📌 | 注意事项 |
| ✅ | 验证/完成 |
| ❌ | 错误/警告 |
| 💡 | 提示/解决方法 |
| 🚧 | 进行中 |
| 🔍 | 排查 |
| ↩️ | 回滚 |
| 📊 | 数据/对比 |
| ⚖️ | 方案对比 |
| 🎯 | 目标/决策 |
| 🕒 | 时间线 |
| 📋 | 现象/清单 |
| 🚨 | 应急 |
| 📚 | 相关笔记 |
| 🔗 | 参考资源 |

原则：一个标题一个 emoji；格式 `## 🧩 一、核心概念`。

## 文件命名

| note_type | 格式 | 示例 |
|---|---|---|
| install | `工具-用途.md` | `Docker-离线安装.md` |
| troubleshooting | `问题简述-故障排查.md` | `Pod频繁重启-故障排查.md` |
| incident | `场景-应急处置.md` | `MySQL主从切换-应急处置.md` |
| postmortem | `YYYYMMDD-事故简述-复盘.md` | `20260123-API网关502-复盘.md` |
| change | `对象-变更类型.md` | `MySQL-升级8.0.md` |
| sop | `流程名称-SOP.md` | `生产环境发布-SOP.md` |
| principle | `主题-原理.md` | `Keepalived-VRRP原理.md` |
| reference | `工具-命令清单.md` | `kubectl-命令清单.md` |

原则：清晰表达内容、无特殊字符、不过长。

## 图片处理

**稳定外链优先，必要时才本地化。**

| 场景 | 处理 |
|---|---|
| 自己的图床 / GitHub / Imgur 等稳定源 | 保留外链 |
| 临时 URL（随机 token、时间戳参数） | 下载本地化 |
| 404 或无法访问 | 下载或删除 |
| 用户明确要求本地化 | 下载本地化 |
| 文件名已表达含义（`01-Yum仓库架构图.png`） | 保留外链 |

本地化时保留原文件名：

```bash
curl -sfo "原文件名.png" "https://example.com/path/image.png"
```

嵌入：`![[原文件名.png]]`

## 格式检查清单

- [ ] note_type、tags、category 存在
- [ ] category 与目录映射一致
- [ ] tags 无 emoji；status 的 emoji 正确
- [ ] 标题层级清晰，H2 有 emoji
- [ ] 结尾有 `## 📚 相关笔记`
- [ ] 无顶部 `#标签`
- [ ] sources 字段全是纯 URL

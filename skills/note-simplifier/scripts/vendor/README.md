# Vendored 第三方代码

## ste-lint-zh/

- **文件**：`../ste-lint-zh.py`（原样复制，未修改，便于对照上游更新）
- **上游**：https://github.com/lemonhall/asd-ste100-skill-zh
- **版本**：main @ 2026-12-03
- **许可**：MIT，Copyright (c) 2026 lemonhall。LICENSE 与 NOTICE.md 原样保留在本目录。
- **用途**：受控中文 linter，句子级措辞检查。skill 第 3 步 C 调用，默认 `--disable semicolon`。

更新方式：

```bash
gh api repos/lemonhall/asd-ste100-skill-zh/contents/scripts/ste-lint-zh.py --jq .content | base64 -d > ../ste-lint-zh.py
```

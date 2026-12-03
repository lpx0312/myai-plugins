#!/usr/bin/env python3
"""
事实锚对账：砍前 vs 砍后，数字 / 代码块 / 路径 / 术语有没有丢、有没有凭空多。
只报告，不改文件。思路来自 shxuk/sayplain 的 fact_anchor_check（MIT）。

用法：
    python fact_anchor_check.py <砍前.md> <砍后.md>
    python fact_anchor_check.py <砍前.md> <砍后.md> --sim 0.9 --json

砍前副本：动笔前 cp <文件> /tmp/before.md，砍完再对账。

锚点四类（砍前砍后同样抽法，frontmatter 与 [[wikilink]] 内文本不算）：
  数字   带单位的数值或 ≥3 位整数，含围栏代码块内（哨兵值、端口、字节常量都是事实）
  代码   围栏代码块，去空行和注释后比对。砍后某块包含砍前整块、或相似度 ≥ sim，才算保留
  路径   URL、绝对路径、带扩展名的相对路径
  术语   反引号里 ≥4 字的

报告：
  丢失  砍前有、砍后无，带砍前行号——零丢失校验的砍单
  新增  砍后有、砍前无——应为 0，只删不添
  只是换了格式的（反引号改加粗、`512Mi` 写成 `512 Mi`）去空格后仍在对方文本里，不算丢也不算增

退出码：有丢失或新增 1，干净 0，出错 2。
"""

import argparse
import json
import re
import sys
from dataclasses import dataclass, asdict, field
from difflib import SequenceMatcher
from pathlib import Path
from typing import Dict, List, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
from find_duplicates import (  # noqa: E402
    NUMBER_RE, TERM_RE, fence_spans, is_significant, normalize_code, normalize_number,
    read_with_frontmatter,
)

WIKILINK_RE = re.compile(r'!?\[\[[^\]]*\]\]')
URL_RE = re.compile(r'https?://[^\s<>()\[\]{}"\']+')
ABS_PATH_RE = re.compile(r'(?<![\w/.])(?:/[\w.-]+){2,}')
REL_PATH_RE = re.compile(r'(?<![A-Za-z0-9_./-])(?:[A-Za-z_][\w.-]*)(?:/[\w.-]+)+\.[A-Za-z]{1,5}(?![A-Za-z0-9_])')

MIN_TERM_LEN = 4
MIN_BLOCK_LEN = 15
KINDS = ('数字', '术语', '路径', '代码')


@dataclass
class Anchor:
    kind: str
    key: str
    lines: List[int] = field(default_factory=list)


@dataclass
class CodeBlock:
    start: int
    end: int
    norm: str

    @property
    def label(self) -> str:
        return f'行 {self.start}-{self.end}'


@dataclass
class Report:
    before: str
    after: str
    lost: List[Anchor]
    added: List[Anchor]
    reformatted: int                          # 只是换了格式（反引号→加粗、单位拆开），不算丢
    summary: Dict[str, Tuple[int, int]]  # kind → (砍前数, 砍后数)


def strip_links(lines: List[str]) -> List[str]:
    return [WIKILINK_RE.sub(' ', ln) for ln in lines]


def collect_text_anchors(lines: List[str]) -> Dict[str, Anchor]:
    """数字 / 术语 / 路径，含围栏代码块内。key → Anchor。"""
    anchors: Dict[str, Anchor] = {}

    def add(kind: str, key: str, lineno: int) -> None:
        a = anchors.setdefault(f'{kind}\x00{key}', Anchor(kind, key))
        if lineno not in a.lines:
            a.lines.append(lineno)

    for i, line in enumerate(lines, 1):
        for m in NUMBER_RE.finditer(line):
            num, unit = m.group(1), m.group(2) or ''
            if is_significant(num, unit):
                add('数字', normalize_number(num, unit), i)
        for m in TERM_RE.finditer(line):
            t = m.group(1).strip()
            if len(t) >= MIN_TERM_LEN and not t.startswith('#'):
                add('术语', t, i)
        rest = TERM_RE.sub(' ', line)
        for m in URL_RE.finditer(rest):
            add('路径', m.group(0).rstrip('.,;:，。；：'), i)
        for m in ABS_PATH_RE.finditer(rest):
            add('路径', m.group(0).rstrip('.,;:，。；：'), i)
        for m in REL_PATH_RE.finditer(rest):
            p = m.group(0)
            if re.search(r'[A-Za-z]', p) and not re.fullmatch(r'[\d/-]+', p):
                add('路径', p, i)
    return anchors


def collect_blocks(lines: List[str]) -> List[CodeBlock]:
    blocks = []
    for a, b in fence_spans(lines):
        norm = normalize_code(lines[a:b - 1])
        if len(norm) >= MIN_BLOCK_LEN:
            blocks.append(CodeBlock(a, b, norm))
    return blocks


def match_blocks(before: List[CodeBlock], after: List[CodeBlock], sim: float
                 ) -> Tuple[List[CodeBlock], List[CodeBlock]]:
    """返回 (丢失的砍前块, 新增的砍后块)。"""
    used = [False] * len(after)
    lost = []
    for b in before:
        best, best_ratio = -1, 0.0
        for j, a in enumerate(after):
            if used[j]:
                continue
            if b.norm in a.norm or a.norm in b.norm:
                best, best_ratio = j, 1.0
                break
            r = SequenceMatcher(None, b.norm, a.norm).ratio()
            if r > best_ratio:
                best, best_ratio = j, r
        if best >= 0 and best_ratio >= sim:
            used[best] = True
        else:
            lost.append(b)
    added = [a for j, a in enumerate(after) if not used[j]]
    return lost, added


def diff_anchors(before: Dict[str, Anchor], after: Dict[str, Anchor], kind: str
                 ) -> Tuple[List[Anchor], List[Anchor]]:
    lost = [a for k, a in before.items() if a.kind == kind and k not in after]
    added = [a for k, a in after.items() if a.kind == kind and k not in before]
    lost.sort(key=lambda a: (a.lines[0] if a.lines else 0, a.key))
    added.sort(key=lambda a: (a.lines[0] if a.lines else 0, a.key))
    return lost, added


def analyze(before_path: Path, after_path: Path, sim: float) -> Report:
    b_lines = strip_links(read_with_frontmatter(before_path))
    a_lines = strip_links(read_with_frontmatter(after_path))
    # 去空格的全文：反引号改成加粗、`512Mi` 写成 `512 Mi`，事实还在，只是换了格式
    b_flat = ''.join(b_lines).lower().replace(' ', '')
    a_flat = ''.join(a_lines).lower().replace(' ', '')

    b_anchors = collect_text_anchors(b_lines)
    a_anchors = collect_text_anchors(a_lines)
    b_blocks = collect_blocks(b_lines)
    a_blocks = collect_blocks(a_lines)
    lost_blocks, added_blocks = match_blocks(b_blocks, a_blocks, sim)

    lost, added, reformatted = [], [], []
    for kind in ('数字', '术语', '路径'):
        l, n = diff_anchors(b_anchors, a_anchors, kind)
        for a in l:
            (reformatted if a.key.lower().replace(' ', '') in a_flat else lost).append(a)
        for a in n:
            (reformatted if a.key.lower().replace(' ', '') in b_flat else added).append(a)
    lost.extend(Anchor('代码', blk.label, [blk.start]) for blk in lost_blocks)
    added.extend(Anchor('代码', blk.label, [blk.start]) for blk in added_blocks)

    summary = {}
    for kind in KINDS:
        nb = sum(1 for a in b_anchors.values() if a.kind == kind) + (len(b_blocks) if kind == '代码' else 0)
        na = sum(1 for a in a_anchors.values() if a.kind == kind) + (len(a_blocks) if kind == '代码' else 0)
        summary[kind] = (nb, na)
    return Report(str(before_path), str(after_path), lost, added, len(reformatted), summary)


def print_report(r: Report) -> None:
    print('=' * 60)
    print('[事实锚对账]')
    print('=' * 60)
    print(f"  砍前: {Path(r.before).name}")
    print(f"  砍后: {Path(r.after).name}")

    def show(title: str, items: List[Anchor]) -> None:
        if not items:
            return
        print(f"\n{title}：")
        for a in items:
            where = ', '.join(str(x) for x in a.lines[:6])
            more = f' …共 {len(a.lines)} 处' if len(a.lines) > 6 else ''
            print(f"  {a.kind:<3} {a.key[:60]:<60} 行 {where}{more}")

    show('丢失（砍前有、砍后无）', r.lost)
    show('新增（砍后有、砍前无）', r.added)
    if not r.lost and not r.added:
        print("\n  干净：没有丢失，也没有新增。")

    parts = [f"{k} {v[0]}→{v[1]}" for k, v in r.summary.items()]
    n_lost = sum(1 for a in r.lost)
    n_added = sum(1 for a in r.added)
    print(f"\n汇总：{'、'.join(parts)}；丢失 {n_lost}、新增 {n_added}"
          + (f"（另有 {r.reformatted} 条只是换了格式，未计）" if r.reformatted else ''))


def main() -> int:
    ap = argparse.ArgumentParser(description='事实锚对账：砍前 vs 砍后，数字 / 代码 / 路径 / 术语')
    ap.add_argument('before', help='砍前副本')
    ap.add_argument('after', help='砍后文件')
    ap.add_argument('--sim', type=float, default=0.9, help='代码块判定为保留的相似度（默认 0.9）')
    ap.add_argument('--json', action='store_true', help='JSON 输出')
    args = ap.parse_args()

    before, after = Path(args.before), Path(args.after)
    for p in (before, after):
        if not p.exists():
            print(f'[FAIL] 文件不存在: {p}', file=sys.stderr)
            return 2

    try:
        if hasattr(sys.stdout, 'reconfigure'):
            sys.stdout.reconfigure(encoding='utf-8')
        report = analyze(before, after, args.sim)
    except Exception as e:
        print(f'[FAIL] {e}', file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(asdict(report), ensure_ascii=False, indent=2))
    else:
        print_report(report)

    return 1 if (report.lost or report.added) else 0


if __name__ == '__main__':
    sys.exit(main())

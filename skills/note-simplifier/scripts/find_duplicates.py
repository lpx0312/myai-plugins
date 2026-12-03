#!/usr/bin/env python3
"""
结构级重复检测：同一事实在多处出现。只报告，不改文件。

ste-lint-zh 查句子级措辞；本脚本查 SRE 笔记的主要冗余——
数字抄了六遍、同一条公式出现四次、三个变体命令做同一件事、速查表重复正文字段。

用法：
    python find_duplicates.py <文件...>
    python find_duplicates.py --min-count 3 --sim 0.6 --overlap 0.4 <文件>
    python find_duplicates.py --json <文件>

检测三类：
  1. 数字重复   带单位的数值或 ≥3 位整数，在围栏代码块之外出现 ≥ min-count 次
  2. 相似代码块 两段围栏代码去掉空行和注释后，相似度 ≥ sim
  3. 章节重叠   两个 H2 节的反引号术语集合 Jaccard ≥ overlap，且共有术语 ≥ 3

不检测：围栏代码块内的数字（命令里的常量不是「重复」）、frontmatter、相关笔记节。
退出码：有发现 1，无 0，出错 2。
"""

import argparse
import json
import re
import sys
from dataclasses import dataclass, asdict
from difflib import SequenceMatcher
from pathlib import Path
from typing import Dict, List, Tuple

FENCE_OPEN_RE = re.compile(r'^\s*```')
HEADING_RE = re.compile(r'^(#{1,6})\s+(.+?)\s*$')
TABLE_ROW_RE = re.compile(r'^\s*\|')
NUMBER_RE = re.compile(
    r'(?<![\w.])'
    r'(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)'
    r'(\s?(?:KiB|MiB|GiB|TiB|KB|MB|GB|TB|Ki|Mi|Gi|Ti|ms|s|%|秒|分钟|小时|天|次|个|条|台|核|字节))?'
)
TERM_RE = re.compile(r'`([^`\n]+)`')
SKIP_SECTIONS = ('相关笔记', '参考资源')


@dataclass
class NumberHit:
    key: str
    count: int
    lines: List[int]


@dataclass
class CodeHit:
    a_start: int
    a_end: int
    b_start: int
    b_end: int
    ratio: float


@dataclass
class SectionHit:
    a: str
    b: str
    ratio: float
    shared: List[str]


@dataclass
class Report:
    file: str
    numbers: List[NumberHit]
    codes: List[CodeHit]
    sections: List[SectionHit]

    @property
    def total(self) -> int:
        return len(self.numbers) + len(self.codes) + len(self.sections)


def read_with_frontmatter(path: Path) -> List[str]:
    """返回按原文件行号对齐的行列表，frontmatter 行替换为空串。"""
    raw = path.read_text(encoding='utf-8').split('\n')
    if raw and raw[0].strip() == '---':
        for i in range(1, len(raw)):
            if raw[i].strip() == '---':
                for j in range(0, i + 1):
                    raw[j] = ''
                break
    return raw


def fence_spans(lines: List[str]) -> List[Tuple[int, int]]:
    """围栏代码块的 (起行, 止行)，1-based，含两端。"""
    spans = []
    start = None
    for i, line in enumerate(lines, 1):
        if FENCE_OPEN_RE.match(line):
            if start is None:
                start = i
            else:
                spans.append((start, i))
                start = None
    if start is not None:
        spans.append((start, len(lines)))
    return spans


def in_fence(spans: List[Tuple[int, int]], lineno: int) -> bool:
    return any(a <= lineno <= b for a, b in spans)


def normalize_number(num: str, unit: str) -> str:
    return num.replace(',', '') + (unit or '').replace(' ', '')


def is_significant(num: str, unit: str) -> bool:
    """带单位，或整数部分 ≥3 位。排除列表序号、表格 # 列这类小整数。"""
    digits = num.replace(',', '').split('.')[0]
    return bool(unit) or len(digits) >= 3


def collect_numbers(lines: List[str], spans, min_count: int) -> List[NumberHit]:
    where: Dict[str, List[int]] = {}
    for i, line in enumerate(lines, 1):
        if in_fence(spans, i):
            continue
        for m in NUMBER_RE.finditer(line):
            num, unit = m.group(1), m.group(2) or ''
            if not is_significant(num, unit):
                continue
            key = normalize_number(num, unit)
            bucket = where.setdefault(key, [])
            if i not in bucket:
                bucket.append(i)

    hits = [NumberHit(k, len(v), v) for k, v in where.items() if len(v) >= min_count]
    hits.sort(key=lambda h: (-h.count, h.key))
    return hits


def normalize_code(block: List[str]) -> str:
    out = []
    for line in block:
        s = line.strip()
        if not s or s.startswith('#') or s.startswith('//'):
            continue
        out.append(s)
    return '\n'.join(out)


def collect_code_blocks(lines: List[str], spans) -> List[Tuple[int, int, str]]:
    blocks = []
    for a, b in spans:
        body = normalize_code(lines[a:b - 1])  # 不含两端围栏
        if len(body) >= 40:  # 太短的块（比如单行命令）不比
            blocks.append((a, b, body))
    return blocks


def collect_similar_code(blocks, threshold: float) -> List[CodeHit]:
    hits = []
    for i in range(len(blocks)):
        for j in range(i + 1, len(blocks)):
            a, b = blocks[i], blocks[j]
            ratio = SequenceMatcher(None, a[2], b[2]).ratio()
            if ratio >= threshold:
                hits.append(CodeHit(a[0], a[1], b[0], b[1], round(ratio, 2)))
    hits.sort(key=lambda h: -h.ratio)
    return hits


def collect_sections(lines: List[str], spans) -> List[Tuple[str, int, int, List[str]]]:
    """按 H2 切节：(标题, 起行, 止行, 正文行)。"""
    sections = []
    cur_title, cur_start, cur_body = None, 0, []
    for i, line in enumerate(lines, 1):
        m = HEADING_RE.match(line)
        if m and len(m.group(1)) == 2 and not in_fence(spans, i):
            if cur_title is not None:
                sections.append((cur_title, cur_start, i - 1, cur_body))
            cur_title, cur_start, cur_body = m.group(2), i, []
        elif cur_title is not None:
            cur_body.append(line)
    if cur_title is not None:
        sections.append((cur_title, cur_start, len(lines), cur_body))
    return sections


def section_terms(body: List[str]) -> set:
    terms = set()
    for line in body:
        for m in TERM_RE.finditer(line):
            t = m.group(1).strip()
            if len(t) >= 3 and not t.startswith('#'):
                terms.add(t)
    return terms


def jaccard(a: set, b: set) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def collect_overlaps(sections, threshold: float, min_shared: int) -> List[SectionHit]:
    hits = []
    for i in range(len(sections)):
        for j in range(i + 1, len(sections)):
            ta, tb = sections[i][0], sections[j][0]
            if any(s in ta for s in SKIP_SECTIONS) or any(s in tb for s in SKIP_SECTIONS):
                continue
            sa, sb = section_terms(sections[i][3]), section_terms(sections[j][3])
            shared = sorted(sa & sb)
            if len(shared) < min_shared:
                continue
            ratio = jaccard(sa, sb)
            if ratio >= threshold:
                hits.append(SectionHit(ta, tb, round(ratio, 2), shared))
    hits.sort(key=lambda h: -h.ratio)
    return hits


def analyze(path: Path, min_count: int, sim: float, overlap: float, min_shared: int) -> Report:
    lines = read_with_frontmatter(path)
    spans = fence_spans(lines)
    return Report(
        file=str(path),
        numbers=collect_numbers(lines, spans, min_count),
        codes=collect_similar_code(collect_code_blocks(lines, spans), sim),
        sections=collect_overlaps(collect_sections(lines, spans), overlap, min_shared),
    )


def print_report(r: Report) -> None:
    print('=' * 60)
    print(f"[FILE] {r.file}")
    print('=' * 60)

    if r.total == 0:
        print('  未发现结构级重复。')
        return

    if r.numbers:
        print('\n数字重复（不计代码块）：')
        for h in r.numbers:
            lines = ', '.join(str(x) for x in h.lines[:8])
            more = f' …共 {len(h.lines)} 处' if len(h.lines) > 8 else ''
            print(f'  {h.key:<20} ×{h.count:<3} 行 {lines}{more}')

    if r.codes:
        print(f'\n相似代码块：')
        for h in r.codes:
            print(f'  行 {h.a_start}-{h.a_end} ≈ 行 {h.b_start}-{h.b_end}  相似度 {h.ratio}')

    if r.sections:
        print(f'\n章节重叠：')
        for h in r.sections:
            shown = ', '.join(h.shared[:6])
            more = f' …+{len(h.shared) - 6}' if len(h.shared) > 6 else ''
            print(f'  「{h.a}」 ↔ 「{h.b}」  重叠 {h.ratio}')
            print(f'      共有：{shown}{more}')


def main() -> int:
    ap = argparse.ArgumentParser(description='结构级重复检测（数字 / 代码块 / 章节重叠）')
    ap.add_argument('files', nargs='+', help='markdown 文件')
    ap.add_argument('--min-count', type=int, default=3, help='数字最少出现次数（默认 3）')
    ap.add_argument('--sim', type=float, default=0.6, help='代码块相似度阈值（默认 0.6）')
    ap.add_argument('--overlap', type=float, default=0.4, help='章节术语 Jaccard 阈值（默认 0.4）')
    ap.add_argument('--min-shared', type=int, default=3, help='章节最少共有术语数（默认 3）')
    ap.add_argument('--json', action='store_true', help='JSON 输出')
    args = ap.parse_args()

    reports = []
    for f in args.files:
        p = Path(f)
        if not p.exists():
            print(f'[FAIL] 文件不存在: {p}', file=sys.stderr)
            return 2
        try:
            reports.append(analyze(p, args.min_count, args.sim, args.overlap, args.min_shared))
        except Exception as e:
            print(f'[FAIL] {p}: {e}', file=sys.stderr)
            return 2

    if args.json:
        print(json.dumps([asdict(r) for r in reports], ensure_ascii=False, indent=2))
    else:
        for r in reports:
            print_report(r)

    return 1 if any(r.total for r in reports) else 0


if __name__ == '__main__':
    sys.exit(main())

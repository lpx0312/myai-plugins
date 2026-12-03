#!/usr/bin/env python3
"""
跨笔记查重：用当前笔记的特征词在全库找候选。只报告，不改文件。

find_duplicates.py 查篇内重复；本脚本查「同一知识点在别的笔记里也写了」。
只负责找候选——是否真重复、该压哪一篇，由 AI 读命中行后判断。

用法：
    python find_cross_refs.py <笔记> --vault <库根>
    python find_cross_refs.py <笔记> --vault <库根> --top 10 --min-shared 2
    python find_cross_refs.py <笔记> --vault <库根> --exclude .obsidian,.trash --json

特征词（取自当前笔记，不含 frontmatter 和 wikilink 内文本）：
  数字    带单位的数值，或 ≥5 位整数（哨兵值、端口、字节常量）
  术语    反引号里 4–80 字的（`inactive_file`、`kubectl top`）
  标识符  snake_case / CamelCase ≥8 字（usage_in_bytes、ReadinessProbe）
  路径    含 / 的文件路径（/sys/fs/cgroup/memory/memory.usage_in_bytes、pkg/x/y.go）

剔除：出现在全库 > --df-max（默认 2%）文件里的高频词——kubectl、yaml 这类词每篇都有，不是特征。

输出：按共有特征词数排序的候选文件，每个带共有词、前 2 条命中行、重名标记。
      stem 在库内不唯一的候选标 [重名 ×N] 并给出最短唯一路径——裸文件名链接有歧义。
退出码：有候选 1，无 0，出错 2。
"""

import argparse
import json
import os
import re
import sys
from collections import Counter
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Dict, List, Set

sys.path.insert(0, str(Path(__file__).resolve().parent))
from find_duplicates import (  # noqa: E402
    NUMBER_RE, TERM_RE, normalize_number, read_with_frontmatter,
)

# 边界用 ASCII lookaround 而不是 \b：Python 3 的 \b 把汉字也算单词字符，"使用inactive_file时" 会漏
SNAKE_RE = re.compile(r'(?<![A-Za-z0-9_])[a-z][a-z0-9]*(?:_[a-z0-9]+)+(?![A-Za-z0-9_])')
CAMEL_RE = re.compile(r'(?<![A-Za-z0-9_])[A-Z][A-Za-z0-9]*[A-Z][A-Za-z0-9]*(?![A-Za-z0-9_])')
PATH_RE = re.compile(r'(?<![\w/.])(?:/[\w.-]+){2,}|(?<![A-Za-z0-9_./-])(?:[A-Za-z_][\w.-]*)(?:/[\w.-]+)+\.[A-Za-z]{1,5}(?![A-Za-z0-9_])')
WIKILINK_RE = re.compile(r'!?\[\[[^\]]*\]\]')
# 反引号里的代码碎片不是特征：格式串 "%vmi"、赋值 "+= 0"、比较 "=="
CODE_FRAGMENT_RE = re.compile(r'[+\-*/%]=|"%|%[a-zA-Z]|==|!=')

MIN_TERM_LEN = 4
MAX_TERM_LEN = 80
MIN_IDENT_LEN = 8
MIN_INT_DIGITS = 5
DEFAULT_EXCLUDE = ('.obsidian', '.trash', '.git', 'node_modules', '__pycache__')
TOKEN_TYPES = ('num', 'term', 'ident', 'path')


@dataclass
class Hit:
    line: int
    text: str


@dataclass
class Candidate:
    path: str
    rel: str
    shared_count: int
    weight: float
    shared: List[str]
    hits: List[Hit]
    dup_count: int
    link: str


@dataclass
class Report:
    note: str
    vault: str
    token_types: Dict[str, str]
    dropped: List[str]
    scanned: int
    min_shared: int
    candidates: List[Candidate]


def extract_tokens(lines: List[str]) -> Dict[str, str]:
    """返回 {特征词小写: 类型}。调用方已把 frontmatter 置空；wikilink 内文本不算。"""
    tokens: Dict[str, str] = {}
    for line in lines:
        if not line:
            continue
        text = WIKILINK_RE.sub(' ', line)
        for m in NUMBER_RE.finditer(text):
            num, unit = m.group(1), m.group(2) or ''
            digits = num.replace(',', '').split('.')[0]
            if unit or len(digits) >= MIN_INT_DIGITS:
                tokens.setdefault(normalize_number(num, unit), 'num')
        for m in TERM_RE.finditer(text):
            t = m.group(1).strip()
            if MIN_TERM_LEN <= len(t) <= MAX_TERM_LEN and not t.startswith('#') \
                    and not CODE_FRAGMENT_RE.search(t):
                tokens.setdefault(t.lower(), 'term')
        rest = TERM_RE.sub(' ', text)
        for m in SNAKE_RE.finditer(rest):
            if len(m.group(0)) >= MIN_IDENT_LEN:
                tokens.setdefault(m.group(0).lower(), 'ident')
        for m in CAMEL_RE.finditer(rest):
            if len(m.group(0)) >= MIN_IDENT_LEN:
                tokens.setdefault(m.group(0).lower(), 'ident')
        for m in PATH_RE.finditer(rest):
            p = m.group(0)
            if len(p) >= MIN_IDENT_LEN and re.search(r'[A-Za-z]', p):
                tokens.setdefault(p.lower(), 'path')
    return tokens


def iter_markdown(vault: Path, exclude: Set[str]):
    for root, dirs, files in os.walk(vault):
        dirs[:] = [d for d in dirs if d not in exclude and not d.startswith('.')]
        for f in files:
            if f.lower().endswith('.md'):
                yield Path(root) / f


def read_text(p: Path) -> str:
    return '\n'.join(read_with_frontmatter(p)).lower()


def shortest_unique_link(rel: str, stem: str, same_stem_rels: List[str]) -> str:
    """stem 唯一 → 裸文件名；否则从右往左取最短且唯一的后缀路径。返回值不含 .md 和 [[]]。"""
    if len(same_stem_rels) == 1:
        return stem
    parts = rel.replace('\\', '/').split('/')
    for k in range(2, len(parts) + 1):
        suffix = '/'.join(parts[-k:])
        if sum(1 for r in same_stem_rels if r.replace('\\', '/').endswith('/' + suffix)) == 1:
            return suffix[:-3]
    return rel.replace('\\', '/')[:-3]


def collect_hits(p: Path, shared: List[str], limit: int = 2) -> List[Hit]:
    """每个候选最多给 limit 条命中行；一行只报一次，即使多个特征词都落在它上面。"""
    hits: List[Hit] = []
    seen: Set[int] = set()
    try:
        lines = read_with_frontmatter(p)
    except (OSError, UnicodeDecodeError):
        return hits
    lowered = [ln.lower() for ln in lines]
    for tok in shared:
        if len(hits) >= limit:
            break
        for i, ln in enumerate(lowered, 1):
            if tok in ln and i not in seen:
                text = re.sub(r'\s+', ' ', lines[i - 1].strip())
                if len(text) > 100:
                    text = text[:100] + '…'
                hits.append(Hit(i, text))
                seen.add(i)
                break
    return hits


def analyze(note: Path, vault: Path, top: int, min_shared: int,
            df_max: float, exclude: Set[str]) -> Report:
    tokens = extract_tokens(read_with_frontmatter(note))
    note_resolved = note.resolve()

    files = list(iter_markdown(vault, exclude))
    stems = Counter(p.stem for p in files)
    rels_by_stem: Dict[str, List[str]] = {}
    for p in files:
        rels_by_stem.setdefault(p.stem, []).append(str(p.relative_to(vault)))

    # 单遍：每个文件命中了哪些特征词；同时得到每个词的文档频率
    shared_by_file: Dict[Path, Set[str]] = {}
    df: Counter = Counter()
    for p in files:
        if p.resolve() == note_resolved:
            continue
        try:
            text = read_text(p)
        except (OSError, UnicodeDecodeError):
            continue
        hits = {t for t in tokens if t in text}
        if hits:
            shared_by_file[p] = hits
            df.update(hits)

    threshold = df_max * max(1, len(files))
    dropped = {t for t, c in df.items() if c > threshold}
    n_files = max(1, len(files))

    # 按稀有度加权：一个词出现在越少的文件里，越能证明两篇讲同一件事。
    # 哨兵值只出现在 3 篇 → 权重 ~900；90% 出现在 30 篇 → 权重 ~90。
    ranked = []
    for p, hits in shared_by_file.items():
        kept = hits - dropped
        if len(kept) >= min_shared:
            ranked.append((p, kept, sum(n_files / df[t] for t in kept)))
    ranked.sort(key=lambda kv: (-kv[2], -len(kv[1]), str(kv[0])))
    ranked = ranked[:top]

    candidates = []
    for p, kept, weight in ranked:
        rel = str(p.relative_to(vault))
        same = rels_by_stem.get(p.stem, [rel])
        ordered = sorted(kept, key=lambda t: (df[t], TOKEN_TYPES.index(tokens[t]), t))  # 越稀有越靠前
        candidates.append(Candidate(
            path=str(p),
            rel=rel,
            shared_count=len(kept),
            weight=round(weight),
            shared=ordered,
            hits=collect_hits(p, ordered),
            dup_count=stems.get(p.stem, 1),
            link=shortest_unique_link(rel, p.stem, same),
        ))

    return Report(
        note=str(note),
        vault=str(vault),
        token_types=tokens,
        dropped=sorted(dropped),
        scanned=len(files),
        min_shared=min_shared,
        candidates=candidates,
    )


def print_report(r: Report) -> None:
    print('=' * 60)
    print(f"[NOTE] {Path(r.note).name}")
    print('=' * 60)

    by_type = Counter(r.token_types.values())
    print(
        f"特征词 {len(r.token_types)}"
        f"（数字 {by_type['num']} / 术语 {by_type['term']}"
        f" / 标识符 {by_type['ident']} / 路径 {by_type['path']}）"
    )
    if r.dropped:
        shown = ', '.join(r.dropped[:8])
        more = f' …共 {len(r.dropped)}' if len(r.dropped) > 8 else ''
        print(f"剔除高频词：{shown}{more}")
    print(f"扫描 {r.scanned} 个文件，共有特征词 ≥{r.min_shared} 的候选 {len(r.candidates)} 个：")

    if not r.candidates:
        print("  未找到跨笔记候选。")
        return

    for i, c in enumerate(r.candidates, 1):
        flag = f"  [重名 ×{c.dup_count}]" if c.dup_count > 1 else ''
        print(f"\n  {i}. {c.rel}{flag}")
        shown = ', '.join(c.shared[:10])
        more = f' …+{len(c.shared) - 10}' if len(c.shared) > 10 else ''
        print(f"     共有 {c.shared_count}（权重 {c.weight}）：{shown}{more}")
        for h in c.hits:
            print(f"     L{h.line}: {h.text}")

    dups = [c for c in r.candidates if c.dup_count > 1]
    if dups:
        print("\n重名提醒（裸文件名链接有歧义，用下面的写法）：")
        for c in dups:
            print(f"  [[{c.link}]]  ←  {c.rel}")


def main() -> int:
    ap = argparse.ArgumentParser(description='跨笔记查重：特征词全库检索，只找候选不判重')
    ap.add_argument('note', help='当前笔记（markdown）')
    ap.add_argument('--vault', required=True, help='Obsidian 库根目录')
    ap.add_argument('--top', type=int, default=8, help='最多列出的候选数（默认 8）')
    ap.add_argument('--min-shared', type=int, default=2, help='候选最少共有特征词数（默认 2）')
    ap.add_argument('--df-max', type=float, default=0.02,
                    help='特征词出现在超过此比例的文件即剔除（默认 0.02）')
    ap.add_argument('--exclude', default='',
                    help='额外排除的目录名，逗号分隔（默认已排除 .obsidian/.trash 等点目录）')
    ap.add_argument('--json', action='store_true', help='JSON 输出')
    args = ap.parse_args()

    note, vault = Path(args.note), Path(args.vault)
    if not note.exists():
        print(f'[FAIL] 笔记不存在: {note}', file=sys.stderr)
        return 2
    if not vault.is_dir():
        print(f'[FAIL] 库根不存在: {vault}', file=sys.stderr)
        return 2
    exclude = set(DEFAULT_EXCLUDE)
    exclude.update(d.strip() for d in args.exclude.split(',') if d.strip())

    try:
        if hasattr(sys.stdout, 'reconfigure'):
            sys.stdout.reconfigure(encoding='utf-8')
        report = analyze(note, vault, args.top, args.min_shared, args.df_max, exclude)
    except Exception as e:
        print(f'[FAIL] {note}: {e}', file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(asdict(report), ensure_ascii=False, indent=2))
    else:
        print_report(report)

    return 1 if report.candidates else 0


if __name__ == '__main__':
    sys.exit(main())

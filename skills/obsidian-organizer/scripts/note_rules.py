#!/usr/bin/env python3
"""
note_type 与 category 的推断规则，add_metadata.py / categorize_note.py 共用。

改这个文件就同时影响两个脚本。
category 映射须与 references/tag_taxonomy.md「Category 映射规则」保持一致。
"""

import re
from pathlib import Path


# 文档类型 → 关键词。字典顺序即优先级：先遍历到的类型生效。
# 例：「MySQL升级故障排查」同时命中 change(升级) 与 troubleshooting(排查)，
#     troubleshooting 排在 change 前面 → 判为排查笔记。
NOTE_TYPE_KEYWORDS = {
    'postmortem':     ['复盘', 'postmortem', '事故报告'],
    'incident':       ['应急处置', '应急', '故障恢复', '恢复流程', '切流', '割接方案'],
    'troubleshooting': ['故障排查', '排查', '排错', '报错', 'troubleshoot', '问题定位'],
    'change':         ['变更', '升级', '迁移', 'change', 'upgrade', 'migrate', 'cutover'],
    'sop':            ['sop', '标准流程', '操作手册', '巡检', '值班', 'runbook'],
    'reference':      ['速查', '命令清单', '命令参考', 'cheatsheet', '参数说明', '常用命令'],
    'install':        ['安装', '部署', '搭建', 'install', 'deploy', 'setup', '教程', 'tutorial'],
    'principle':      ['原理', '机制', '解析', 'principle', 'how it works', '架构'],
}

NOTE_TYPES = list(NOTE_TYPE_KEYWORDS.keys())

# 所有 note_type 关键词的小写集合，用于过滤文件名拆出的场景词标签
SCENE_WORDS = {kw.lower() for kws in NOTE_TYPE_KEYWORDS.values() for kw in kws}


def strip_scene_tags(tags):
    """去掉与 note_type 关键词重名的标签（场景由 note_type 表达，不进 tags）"""
    return [t for t in tags if t.strip().lower() not in SCENE_WORDS]


# 关键词 → category。顺序即优先级，先命中先得。
CATEGORY_KEYWORDS = {
    'k8s': '云原生/K8S',
    'kubernetes': '云原生/K8S',
    'docker': '云原生/Docker',
    'linux': 'SRE/Linux',
    'centos': 'SRE/Linux',
    'ubuntu': 'SRE/Linux',
    'rhel': 'SRE/Linux',
    'sre': 'SRE',
    'devops': 'SRE/DevOps',
    'jenkins': 'CI-CD/Jenkins',
    'gitlab': 'CI-CD/GitLab',
    'mysql': '数据库/MySQL',
    'mariadb': '数据库/MySQL',
    'oracle': '数据库/Oracle',
    'redis': '数据库/Redis',
    'mongodb': '数据库/MongoDB',
    'postgresql': '数据库/PostgreSQL',
    'nginx': '中间件/Nginx',
    'kafka': '中间件/Kafka',
    'elk': '监控/ELK',
    'prometheus': '监控/Prometheus',
    'grafana': '监控/Grafana',
    'python': '编程/Python',
    'java': '编程/Java',
    'shell': '编程/Shell',
    'bash': '编程/Shell',
}

UNCATEGORIZED = '未分类'


def infer_note_type(filename, content=''):
    """
    推断 note_type。文件名优先，其次正文标题（只看 H1-H3，不看全文，避免噪音）。
    推不出返回 None，不猜——由调用方决定是留空还是报给人工。
    """
    stem = Path(filename).stem.lower()
    headings = ' '.join(re.findall(r'^#{1,3}\s+(.+)$', content, flags=re.M)).lower()

    for text in (stem, headings):
        for note_type, keywords in NOTE_TYPE_KEYWORDS.items():
            if any(kw in text for kw in keywords):
                return note_type

    return None


def infer_category(text):
    """从路径或文件名字符串推断 category；传入前自行 lower()。"""
    text = text.lower()
    for keyword, category in CATEGORY_KEYWORDS.items():
        if keyword in text:
            return category
    return UNCATEGORIZED

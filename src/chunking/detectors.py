"""医学教材结构化检测器

基于规则+正则，识别教材中的章节和系统边界。
疾病识别已迁移至 MedicalEntityRecognizerV2（71K 词典引擎）。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional


# ── 正则模式 ──────────────────────────────────

# 章节标题模式（按优先级排序）
CHAPTER_PATTERNS = [
    # "第一章 呼吸系统" / "第十二章 循环系统"
    re.compile(r"第[一二三四五六七八九十百零\d]+[章篇节部]\s*(.+)"),
    # "第1章 呼吸系统" / "第12章 循环系统"
    re.compile(r"第\d+[章篇节部]\s*(.+)"),
    # "一、呼吸系统" / "（一）呼吸系统"
    re.compile(r"[一二三四五六七八九十]+[、.．]\s*(.+)"),
    # "1.1 呼吸系统" / "1.1.1 肺部"
    re.compile(r"\d+\.\d+(?:\.\d+)?\s+(.+)"),
    # "【例】" / "【附】"
    re.compile(r"【[^】]+】"),
]

# 系统/学科关键词（用于识别章节标题中的系统归属）
SYSTEM_KEYWORDS = [
    "呼吸系统", "循环系统", "消化系统", "泌尿系统", "生殖系统",
    "神经系统", "内分泌系统", "运动系统", "骨骼系统", "心血管系统",
    "血液系统", "免疫系统", "淋巴系统", "感觉系统", "皮肤系统",
    "总论", "概论", "绪论",
]




@dataclass
class DetectedBoundary:
    """检测到的边界"""
    line_index: int          # 在文本行列表中的索引
    level: str               # "chapter" / "system" / "disease" / "paragraph"
    label: str               # 边界标签（章节名/系统名/疾病名）
    page_number: int = 0     # 所在页码


class ChapterDetector:
    """章节检测器"""

    @staticmethod
    def detect(text_lines: list[str]) -> list[DetectedBoundary]:
        """从文本行中检测章节边界"""
        boundaries: list[DetectedBoundary] = []

        for idx, line in enumerate(text_lines):
            line = line.strip()
            if not line or len(line) > 80:
                continue

            for pattern in CHAPTER_PATTERNS:
                match = pattern.search(line)
                if match:
                    label = match.group(1) if pattern.groups >= 1 else line
                    boundaries.append(DetectedBoundary(
                        line_index=idx,
                        level="chapter",
                        label=label.strip(),
                    ))
                    break

        return boundaries


class SystemDetector:
    """系统/学科检测器"""

    @staticmethod
    def detect(text_lines: list[str]) -> list[DetectedBoundary]:
        """从文本行中检测系统归属"""
        boundaries: list[DetectedBoundary] = []

        for idx, line in enumerate(text_lines):
            line = line.strip()
            if not line or len(line) > 100:
                continue

            for keyword in SYSTEM_KEYWORDS:
                if keyword in line and len(line) < 60:
                    boundaries.append(DetectedBoundary(
                        line_index=idx,
                        level="system",
                        label=keyword,
                    ))
                    break

        return boundaries

"""MedicalChunker + detectors 单元测试"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.chunking.detectors import (
    ChapterDetector,
    DiseaseDetector,
    SystemDetector,
    _FIXED_DISEASE_PATTERNS,
)
from src.chunking.chunker import MedicalChunker


CHAPTER_TEXT = [
    "第一章 总论",
    "医学影像学是……",
    "第二章 呼吸系统",
    "肺癌是最常见的恶性肿瘤之一。",
    "第三章 循环系统",
    "心肌梗死的影像学表现。",
]


class TestChapterDetector:

    def test_detect_chinese_chapter(self):
        bounds = ChapterDetector.detect(["第一章 总论", "内容"])
        assert len(bounds) >= 1
        assert "总论" in bounds[0].label

    def test_detect_numeric_chapter(self):
        bounds = ChapterDetector.detect(["第1章 呼吸系统", "内容"])
        assert len(bounds) >= 1
        assert "呼吸系统" in bounds[0].label

    def test_multiple_chapters(self):
        bounds = ChapterDetector.detect(CHAPTER_TEXT)
        labels = [b.label for b in bounds]
        assert any("总论" in l for l in labels)
        assert any("呼吸系统" in l for l in labels)
        assert any("循环系统" in l for l in labels)

    def test_no_chapter(self):
        assert len(ChapterDetector.detect(["普通文本"])) == 0


class TestSystemDetector:

    def test_detect_system(self):
        bounds = SystemDetector.detect(["呼吸系统", "内容"])
        assert len(bounds) >= 1

    def test_multiple_systems(self):
        text = ["呼吸系统", "内容", "消化系统", "内容"]
        assert len(SystemDetector.detect(text)) == 2

    def test_no_system(self):
        assert len(SystemDetector.detect(["普通文本"])) == 0


class TestDiseaseDetector:

    def test_detect_cancer(self):
        text = ["肺癌", "临床表现"]
        diseases = DiseaseDetector.detect_in_text("\n".join(text))
        assert "肺癌" in diseases

    def test_detect_multiple(self):
        text = "肺癌CT表现与肺结核不同。肝癌需与肝血管瘤鉴别。"
        diseases = DiseaseDetector.detect_in_text(text)
        assert any("肺癌" in d for d in diseases)
        assert any("肝癌" in d for d in diseases)
        assert any("肺结核" in d for d in diseases)
        assert any("肝血管瘤" in d for d in diseases)

    def test_detect_in_lines(self):
        lines = ["内容", "脑梗死CT表现", "更多内容"]
        bounds = DiseaseDetector.detect(lines)
        assert any(b.label == "脑梗死" for b in bounds)

    def test_no_disease(self):
        assert len(DiseaseDetector.detect(["普通文本"])) == 0

    def test_primary_disease(self):
        lines = ["前面", "肝癌", "后面"]
        disease = DiseaseDetector.detect_primary_disease(lines, 1)
        assert disease == "肝癌"


@pytest.fixture
def pages():
    return [
        (1, "第一章 总论\n医学影像学概述"),
        (2, "第二章 呼吸系统\n肺癌是最常见的恶性肿瘤。\n肺结核是常见传染病。"),
        (3, "X线表现：渗出、增殖。\nMRI也是重要手段。"),
        (4, "第三章 循环系统\n心肌梗死影像学表现。"),
    ]


class TestMedicalChunker:

    def test_chunk_detects_chapters(self, pages):
        result = MedicalChunker().chunk_text(pages, doc_id=1)
        assert result.total_chunks > 0
        assert "chapter" in result.levels_used

    def test_chunk_detects_diseases(self, pages):
        result = MedicalChunker().chunk_text(pages, doc_id=1)
        assert len(result.detected_diseases) > 0
        assert "肺癌" in result.detected_diseases

    def test_chunk_structure(self, pages):
        result = MedicalChunker().chunk_text(pages, doc_id=1)
        for c in result.chunks:
            assert "chunk_id" in c
            assert "text_content" in c
            assert "page_start" in c

    def test_avg_word_count(self, pages):
        result = MedicalChunker().chunk_text(pages, doc_id=1)
        assert result.avg_word_count > 0

    def test_empty_text(self):
        assert MedicalChunker().chunk_text([], doc_id=1).total_chunks == 0

    def test_fallback_to_disease(self):
        result = MedicalChunker().chunk_text(
            [(1, "肺癌CT表现。\n肝癌MRI表现。")], doc_id=1
        )
        assert result.total_chunks > 0
        assert len(result.detected_diseases) > 0

    def test_fallback_to_paragraph(self):
        result = MedicalChunker().chunk_text(
            [(1, "第一段。\n第二段。\n第三段。\n第四段。\n第五段。")], doc_id=1
        )
        assert result.total_chunks > 0
        assert "paragraph" in result.levels_used


class TestPatternValidation:

    def test_cancer_pattern(self):
        p = [x for x in _FIXED_DISEASE_PATTERNS if "癌" in x.pattern][0]
        assert p.search("肺癌") is not None
        assert p.search("正常") is None

    def test_infarction_pattern(self):
        p = [x for x in _FIXED_DISEASE_PATTERNS if "梗死" in x.pattern][0]
        assert p.search("脑梗死") is not None

    def test_chapter_pattern(self):
        from src.chunking.detectors import CHAPTER_PATTERNS
        for p in CHAPTER_PATTERNS:
            if p.search("第一章 总论"):
                return
        pytest.fail("未匹配")

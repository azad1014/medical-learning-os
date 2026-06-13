"""RAG 问答服务测试"""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from src.rag.rag_service import RAGService, RAGAnswer, RAGReference
from src.llm.service import LLMService
from src.llm.base import BaseLLMProvider


# ── Mock 组件 ────────────────────────────────

class MockVectorStore:
    """模拟向量库"""

    def __init__(self, has_results=True):
        self._has_results = has_results

    def search(self, query, k=5, where=None):
        from src.embeddings.vector_store import SearchResult
        if not self._has_results:
            return SearchResult()

        result = SearchResult(query_text=query, total_results=2, search_time_ms=50)
        result.chunks = [
            {
                "id": "chunk_1",
                "text": "肺癌CT表现：分叶状肿块，边缘毛刺征、胸膜凹陷征。",
                "metadata": {
                    "source_pdf": "医学影像学.pdf",
                    "chapter": "呼吸系统",
                    "disease": "肺癌",
                    "page_start": 15,
                    "page_end": 16,
                },
                "distance": 0.15,
            },
            {
                "id": "chunk_2",
                "text": "增强扫描呈不均匀强化。中央型以鳞癌多见，周围型以腺癌多见。",
                "metadata": {
                    "source_pdf": "医学影像学.pdf",
                    "chapter": "呼吸系统",
                    "disease": "肺癌",
                    "page_start": 17,
                    "page_end": 18,
                },
                "distance": 0.25,
            },
        ]
        return result


class MockLLM(BaseLLMProvider):
    """模拟 LLM Provider"""

    def __init__(self, response=None):
        self._response = response or self._default_response()

    def _default_response(self):
        return """### AI总结
肺癌典型CT表现为分叶状肿块，边缘可见毛刺征和胸膜凹陷征。增强后呈不均匀强化。

### 考试重点
- 分叶征是肺癌的重要特征
- 毛刺征提示恶性肿瘤
- 中央型与周围型肺癌的鉴别

### 易错点
- 分叶征也可见于结核球
- 毛刺征并非肺癌特有

### 记忆技巧
- 肺CA口诀：分叶毛刺胸膜凹"""

    def generate(self, prompt, system_prompt=None, temperature=0.2, max_tokens=4096):
        return self._response

    def generate_with_messages(self, messages, temperature=0.2, max_tokens=4096):
        return self._response

    def count_tokens(self, text):
        return len(text) // 2


# ── 测试 ─────────────────────────────────────

class TestRAGAnswer:
    """RAGAnswer 数据类测试"""

    def test_default_answer(self):
        a = RAGAnswer()
        assert a.question == ""
        assert len(a.references) == 0
        assert len(a.exam_points) == 0

    def test_answer_with_data(self):
        ref = RAGReference(text="test", chapter="呼吸", disease="肺癌", page_start=15, page_end=16)
        a = RAGAnswer(
            question="肺癌CT表现？",
            summary="分叶状肿块",
            references=[ref],
            exam_points=["分叶征", "毛刺征"],
        )
        assert a.question == "肺癌CT表现？"
        assert len(a.references) == 1
        assert a.references[0].disease == "肺癌"
        assert a.references[0].page_start == 15


class TestRAGReference:
    """引用数据类测试"""

    def test_default_reference(self):
        r = RAGReference()
        assert r.text == ""
        assert r.similarity == 0.0

    def test_reference_with_data(self):
        r = RAGReference(text="CT表现", page_start=10, page_end=12, chapter="呼吸", disease="肺癌", similarity=0.95)
        assert r.chapter == "呼吸"
        assert r.similarity == 0.95


class TestRAGService:
    """RAG 服务测试"""

    @pytest.fixture
    def rag_service(self):
        vs = MockVectorStore()
        llm = LLMService(provider=MockLLM())
        return RAGService(vector_store=vs, llm_service=llm, prompt_dir=Path("."))

    def test_initialization(self, rag_service):
        assert rag_service._vector_store is not None
        assert rag_service._llm is not None
        assert rag_service._prompt is not None

    def test_answer_success(self, rag_service):
        result = rag_service.answer("肺癌典型CT表现是什么？")
        assert result.success
        assert len(result.summary) > 0
        assert len(result.references) >= 2
        assert result.references[0].disease == "肺癌"

    def test_answer_contains_exam_points(self, rag_service):
        result = rag_service.answer("肺癌典型CT表现是什么？")
        assert len(result.exam_points) >= 2
        assert any("分叶征" in p for p in result.exam_points)

    def test_answer_contains_error_points(self, rag_service):
        result = rag_service.answer("肺癌典型CT表现是什么？")
        assert len(result.error_prone_points) >= 1

    def test_reference_metadata(self, rag_service):
        result = rag_service.answer("肺癌典型CT表现是什么？")
        for ref in result.references:
            assert ref.source_pdf is not None
            assert ref.chapter is not None
            assert ref.page_start > 0

    def test_no_results(self):
        vs = MockVectorStore(has_results=False)
        llm = LLMService(provider=MockLLM())
        service = RAGService(vector_store=vs, llm_service=llm, prompt_dir=Path("."))
        result = service.answer("不存在的疾病")
        assert not result.success
        assert "相关信息" in result.error_message

    def test_processing_time(self, rag_service):
        result = rag_service.answer("肺癌CT表现？")
        assert result.processing_time_ms >= 0


class TestMockRAGAnswer:
    """模拟回答测试（离线模式）"""

    def test_get_mock_answer_lung_cancer(self):
        result = RAGService.get_mock_answer("肺癌典型CT表现是什么？")
        assert result.success
        assert "分叶" in result.summary
        assert len(result.references) >= 1

    def test_get_mock_answer_infarction(self):
        result = RAGService.get_mock_answer("脑梗死MRI特点是什么？")
        assert result.success
        assert "DWI" in result.summary
        assert len(result.exam_points) >= 2

    def test_get_mock_answer_unknown(self):
        result = RAGService.get_mock_answer("糖尿病的影像表现")
        assert result.success
        assert result.summary

    def test_mock_contains_references(self):
        result = RAGService.get_mock_answer("肺癌典型CT表现")
        assert len(result.references) > 0
        ref = result.references[0]
        assert ref.page_start > 0
        assert ref.chapter
        assert ref.similarity > 0

    def test_mock_contains_points(self):
        result = RAGService.get_mock_answer("脑梗死MRI特点是什么？")
        assert len(result.exam_points) > 0
        assert len(result.error_prone_points) > 0
        assert len(result.memory_tips) > 0

    def test_preset_questions(self):
        questions = RAGService.get_test_questions()
        assert len(questions) == 3
        assert "肺癌" in questions[0]
        assert "脑梗死" in questions[1]
        assert "肺结核" in questions[2]


class TestRAGFlow:
    """完整流程测试"""

    def test_full_flow_with_mock(self):
        """使用 Mock 的端到端测试"""
        vs = MockVectorStore()
        llm = LLMService(provider=MockLLM())
        service = RAGService(vector_store=vs, llm_service=llm, prompt_dir=Path("."))

        result = service.answer("肺癌典型CT表现是什么？")

        assert result.success
        assert result.question == "肺癌典型CT表现是什么？"
        assert "分叶状" in result.summary
        assert len(result.references) >= 2
        assert result.references[0].disease == "肺癌"
        assert result.processing_time_ms >= 0

    def test_mock_answer_fields(self):
        """模拟回答所有字段验证"""
        result = RAGService.get_mock_answer("肺癌CT表现")

        assert result.success
        assert result.summary
        assert result.references
        assert result.exam_points
        assert result.error_prone_points
        assert result.processing_time_ms >= 0

        # 验证引用字段完整性
        for ref in result.references:
            assert ref.text
            assert ref.source_pdf
            assert ref.chapter
            assert ref.disease
            assert ref.page_start > 0
            assert ref.similarity > 0

"""DiseaseExtractionService 测试"""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from src.database.connection import init_db
from src.database.models import Base, Disease, DiseaseFeature, ExamPoint, ImagingSign
from src.extraction.disease_extractor import DiseaseExtractionService
from src.llm.base import BaseLLMProvider
from src.llm.service import LLMService


# ── Mock LLM Provider ──────────────────────────

class MockLLMProvider(BaseLLMProvider):
    """模拟 LLM Provider，返回预定义 JSON"""

    def __init__(self, response_json: dict):
        self._response = json.dumps(response_json, ensure_ascii=False)

    def generate(self, prompt, system_prompt=None, temperature=0.2, max_tokens=4096):
        return self._response

    def generate_with_messages(self, messages, temperature=0.2, max_tokens=4096):
        return self._response

    def count_tokens(self, text):
        return len(text) // 2


@pytest.fixture
def db_session():
    """内存 SQLite 测试数据库"""
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    session = Session(bind=engine)
    yield session
    session.close()


@pytest.fixture
def mock_disease_data() -> dict:
    return {
        "disease_name": "肺癌",
        "definition": "最常见肺部恶性肿瘤",
        "pathology": "病理类型包括鳞癌、腺癌",
        "image_techniques": "X线、CT、MRI",
        "xray_findings": "中央型：肺门肿块",
        "ct_findings": "分叶状肿块，毛刺征",
        "mri_findings": "T1WI等低信号，T2WI高信号",
        "enhancement_features": "不均匀强化",
        "imaging_signs": [
            {"name": "分叶征", "description": "边缘分叶状"},
            {"name": "毛刺征", "description": "边缘毛刺"},
        ],
        "differential_diagnosis": "肺结核球、肺炎性假瘤",
        "high_freq_points": "1. 分叶征\n2. 毛刺征",
    }


class TestMockLLMProvider:
    """Mock Provider 本身的功能测试"""

    def test_returns_json(self, mock_disease_data):
        provider = MockLLMProvider(mock_disease_data)
        llm = LLMService(provider=provider)
        result = llm.extract_structured("test prompt")
        assert result["disease_name"] == "肺癌"
        assert result["ct_findings"] == "分叶状肿块，毛刺征"


class TestDiseaseExtractionService:
    """提取服务测试"""

    def test_extract_disease_saves_to_db(self, db_session, mock_disease_data):
        provider = MockLLMProvider(mock_disease_data)
        llm = LLMService(provider=provider)
        service = DiseaseExtractionService(llm_service=llm)

        result = service.extract_disease(
            disease_name="肺癌",
            chunk_texts=["肺癌是最常见的恶性肿瘤。CT表现：分叶状肿块。"],
            session=db_session,
        )

        assert result.success
        assert result.disease_name == "肺癌"

        # 验证 Disease 表
        disease = db_session.query(Disease).filter(Disease.name == "肺癌").first()
        assert disease is not None
        assert disease.definition == "最常见肺部恶性肿瘤"
        assert disease.pathology == "病理类型包括鳞癌、腺癌"

    def test_extract_saves_features(self, db_session, mock_disease_data):
        provider = MockLLMProvider(mock_disease_data)
        llm = LLMService(provider=provider)
        service = DiseaseExtractionService(llm_service=llm)

        result = service.extract_disease("肺癌", ["text"], db_session)
        assert result.success

        features = db_session.query(DiseaseFeature).all()
        assert len(features) >= 4  # X线, CT, MRI, 增强

        ct_feature = db_session.query(DiseaseFeature).filter(
            DiseaseFeature.modality == "CT"
        ).first()
        assert ct_feature is not None
        assert "分叶状" in ct_feature.description

    def test_extract_saves_signs(self, db_session, mock_disease_data):
        provider = MockLLMProvider(mock_disease_data)
        llm = LLMService(provider=provider)
        service = DiseaseExtractionService(llm_service=llm)

        service.extract_disease("肺癌", ["text"], db_session)

        signs = db_session.query(ImagingSign).all()
        assert len(signs) == 2
        assert any(s.name == "分叶征" for s in signs)
        assert any(s.name == "毛刺征" for s in signs)

    def test_extract_saves_exam_points(self, db_session, mock_disease_data):
        provider = MockLLMProvider(mock_disease_data)
        llm = LLMService(provider=provider)
        service = DiseaseExtractionService(llm_service=llm)

        service.extract_disease("肺癌", ["text"], db_session)

        points = db_session.query(ExamPoint).all()
        assert len(points) >= 1

    def test_extract_updates_existing(self, db_session, mock_disease_data):
        """多次提取同一疾病应更新已有记录"""
        provider = MockLLMProvider(mock_disease_data)
        llm = LLMService(provider=provider)
        service = DiseaseExtractionService(llm_service=llm)

        service.extract_disease("肺癌", ["text1"], db_session)
        service.extract_disease("肺癌", ["text2"], db_session)

        diseases = db_session.query(Disease).filter(Disease.name == "肺癌").all()
        assert len(diseases) == 1  # 不重复创建

    def test_empty_disease_name(self, db_session):
        provider = MockLLMProvider({"disease_name": ""})
        llm = LLMService(provider=provider)
        service = DiseaseExtractionService(llm_service=llm)

        result = service.extract_disease("", ["text"], db_session)
        assert not result.success

    def test_missing_disease_data(self, db_session):
        """LLM 返回空数据时的处理"""
        provider = MockLLMProvider({})
        llm = LLMService(provider=provider)
        service = DiseaseExtractionService(llm_service=llm)

        result = service.extract_disease("肺癌", ["text"], db_session)
        assert result.success  # 即使数据为空，disease_name 会回退


class TestExtractionResult:
    """提取结果验证"""

    def test_fields_extracted_count(self, db_session, mock_disease_data):
        provider = MockLLMProvider(mock_disease_data)
        llm = LLMService(provider=provider)
        service = DiseaseExtractionService(llm_service=llm)

        result = service.extract_disease("肺癌", ["text"], db_session)
        assert len(result.fields_extracted) >= 8  # 大部分字段应被提取
        assert "definition" in result.fields_extracted
        assert "ct_findings" in result.fields_extracted

    def test_processing_time(self, db_session, mock_disease_data):
        provider = MockLLMProvider(mock_disease_data)
        llm = LLMService(provider=provider)
        service = DiseaseExtractionService(llm_service=llm)

        result = service.extract_disease("肺癌", ["text"], db_session)
        assert result.processing_time_ms >= 0


class TestMockData:
    """模拟数据生成测试"""

    def test_create_mock_data(self, db_session):
        diseases = DiseaseExtractionService.create_mock_data(db_session)
        assert len(diseases) == 3  # 肺癌、肺炎、脑梗死

        for disease in diseases:
            assert disease.name in ["肺癌", "肺炎", "脑梗死"]
            assert disease.definition is not None

        signs = db_session.query(ImagingSign).all()
        assert len(signs) >= 3  # 三种疾病都有征象

        points = db_session.query(ExamPoint).all()
        assert len(points) >= 2

    def test_mock_data_can_query(self, db_session):
        DiseaseExtractionService.create_mock_data(db_session)

        lung_cancer = db_session.query(Disease).filter(Disease.name == "肺癌").first()
        assert lung_cancer is not None
        assert "分叶征" in str([s.name for s in lung_cancer.signs])

        features = db_session.query(DiseaseFeature).filter(
            DiseaseFeature.disease_id == lung_cancer.id
        ).all()
        assert len(features) >= 3

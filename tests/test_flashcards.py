"""闪卡系统测试"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from src.database.models import Base, Disease, FlashCard
from src.flashcards.generator import FlashCardGenerator, FlashCardData
from src.flashcards.exporter import FlashCardExporter


@pytest.fixture
def db_session():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    session = Session(bind=engine)
    yield session
    session.close()


@pytest.fixture
def sample_disease(db_session):
    d = Disease(name="肺癌", definition="最常见肺部恶性肿瘤",
                ct_findings="分叶状肿块，毛刺征", xray_findings="肺门肿块",
                mri_findings="T1WI低T2WI高", enhancement_features="不均匀强化",
                image_techniques="CT、MRI、X线",
                differential_diagnosis="肺结核球、肺炎性假瘤",
                high_freq_points="分叶征是重要特征")
    db_session.add(d)
    db_session.commit()
    return d


class TestFlashCardData:

    def test_default(self):
        c = FlashCardData()
        assert c.card_type == ""
        assert c.front == ""

    def test_with_data(self):
        c = FlashCardData(card_type="疾病→表现", front="front", back="back", tags=["tag"])
        assert c.card_type == "疾病→表现"
        assert "tag" in c.tags


class TestFlashCardGenerator:

    def test_high_freq_detection(self):
        assert FlashCardGenerator.is_high_freq("肺癌")
        assert not FlashCardGenerator.is_high_freq("普通疾病")

    def test_card_count_normal(self):
        gen = FlashCardGenerator()
        assert gen.get_card_count("普通疾病") == 8

    def test_card_count_high_freq(self):
        gen = FlashCardGenerator()
        assert gen.get_card_count("肺癌") == 18

    def test_template_generation(self, sample_disease):
        gen = FlashCardGenerator()  # No LLM -> falls to template
        cards = gen._generate_template(sample_disease)
        assert len(cards) > 0
        assert cards[0].card_type in gen.CARD_TYPES
        assert "肺癌" in cards[0].front

    def test_template_includes_all_types(self, sample_disease):
        gen = FlashCardGenerator()
        cards = gen._generate_template(sample_disease)
        types = set(c.card_type for c in cards)
        assert "疾病→表现" in types
        assert "检查技术" in types
        assert "鉴别诊断" in types

    def test_generate_without_llm(self, sample_disease):
        gen = FlashCardGenerator()
        cards = gen.generate_with_llm(sample_disease)
        assert len(cards) > 0

    def test_mock_cards_lung_cancer(self):
        cards = FlashCardGenerator.get_mock_cards("肺癌")
        assert len(cards) >= 8
        assert any("CT" in c.front for c in cards)

    def test_mock_cards_pneumonia(self):
        cards = FlashCardGenerator.get_mock_cards("肺炎")
        assert len(cards) >= 5

    def test_mock_cards_infarction(self):
        cards = FlashCardGenerator.get_mock_cards("脑梗死")
        assert len(cards) >= 5
        assert any("DWI" in c.back for c in cards)


class TestFlashCardExporter:

    @pytest.fixture
    def sample_cards(self, db_session, sample_disease):
        cards = [
            FlashCard(disease_id=sample_disease.id, card_type="疾病→表现",
                      front="肺癌CT表现", back="分叶状肿块", tags='["肺癌"]'),
            FlashCard(disease_id=sample_disease.id, card_type="高频考点",
                      front="考点", back="答案", tags='["肺癌","考点"]'),
        ]
        for c in cards:
            db_session.add(c)
        db_session.commit()
        return db_session.query(FlashCard).all()

    def test_export_csv(self, tmp_path, sample_cards):
        exporter = FlashCardExporter(export_dir=tmp_path)
        path = exporter.export_csv(sample_cards)
        assert path.exists()
        content = path.read_text(encoding="utf-8-sig")
        assert "card_type" in content
        assert "肺癌CT表现" in content

    def test_export_json(self, tmp_path, sample_cards):
        exporter = FlashCardExporter(export_dir=tmp_path)
        path = exporter.export_json(sample_cards)
        assert path.exists()
        data = json.loads(path.read_text(encoding="utf-8"))
        assert len(data) == 2
        assert data[0]["card_type"] == "疾病→表现"

    def test_export_apkg(self, tmp_path, sample_cards):
        exporter = FlashCardExporter(export_dir=tmp_path)
        path = exporter.export_anki_apkg(sample_cards)
        assert path.exists()
        assert path.suffix == ".apkg"

    def test_export_all(self, tmp_path, sample_cards):
        exporter = FlashCardExporter(export_dir=tmp_path)
        files = exporter.export_all(sample_cards)
        assert "csv" in files
        assert "json" in files
        assert "apkg" in files


class TestFlashCardModel:
    """数据库模型测试"""

    def test_create_flashcard(self, db_session, sample_disease):
        card = FlashCard(disease_id=sample_disease.id, card_type="疾病→表现",
                         front="front", back="back")
        db_session.add(card)
        db_session.commit()

        saved = db_session.query(FlashCard).first()
        assert saved.front == "front"
        assert saved.card_type == "疾病→表现"
        assert saved.disease.name == "肺癌"

    def test_repr(self, db_session, sample_disease):
        card = FlashCard(disease_id=sample_disease.id, card_type="疾病→表现",
                         front="f", back="b")
        assert "FlashCard" in repr(card)
        assert "疾病→表现" in repr(card)

    def test_multiple_cards_per_disease(self, db_session, sample_disease):
        for i in range(3):
            db_session.add(FlashCard(disease_id=sample_disease.id, card_type="高频考点",
                                     front=f"q{i}", back=f"a{i}"))
        db_session.commit()
        assert db_session.query(FlashCard).count() == 3
        assert len(sample_disease.flashcards) == 3

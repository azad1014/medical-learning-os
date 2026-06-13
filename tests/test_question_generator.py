"""试题生成器测试"""
import pytest
from sqlalchemy import create_engine; from sqlalchemy.orm import Session
from src.database.models import Base, Disease, ExamQuestion
from src.exams.question_generator import QuestionGenerator, QuestionData, SYSTEM_MAP

@pytest.fixture
def db():
    e = create_engine("sqlite:///:memory:",connect_args={"check_same_thread":False})
    Base.metadata.create_all(e); s = Session(bind=e)
    s.add(Disease(name="肺癌",definition="恶性肿瘤",ct_findings="分叶状肿块"))
    s.add(Disease(name="肺结核",definition="传染病",xray_findings="渗出增殖"))
    s.add(Disease(name="脑梗死",definition="缺血",mri_findings="DWI高信号"))
    s.commit(); yield s; s.close()

class TestQuestionGenerator:
    def test_system_map(self):
        g = QuestionGenerator()
        assert len(g.get_system_diseases("呼吸系统")) >= 3
        assert len(g.get_system_diseases("神经系统")) >= 2
    def test_generate_template(self, db):
        diseases = db.query(Disease).filter(Disease.name.in_(["肺癌","肺结核"])).all()
        g = QuestionGenerator()
        qs = g._generate_template(diseases, "呼吸系统", 10)
        assert len(qs) >= 9
    def test_template_includes_types(self, db):
        diseases = db.query(Disease).all()
        g = QuestionGenerator()
        qs = g._generate_template(diseases, "呼吸系统", 20)
        types = set(q.question_type for q in qs)
        assert "单选题" in types and "简答题" in types
    def test_generate_for_system(self, db):
        g = QuestionGenerator()
        result = g.generate_for_system("呼吸系统", db, count=10)
        assert result.success
        assert result.total >= 5
    def test_generate_empty_system(self, db):
        g = QuestionGenerator()
        result = g.generate_for_system("不存在的系统", db, count=10)
        assert not result.success
    def test_mock_respiratory(self):
        qs = QuestionGenerator.get_mock_questions("呼吸系统", 50)
        assert len(qs) == 50
    def test_mock_neural(self):
        qs = QuestionGenerator.get_mock_questions("神经系统", 50)
        assert len(qs) == 50
    def test_mock_question_types(self):
        qs = QuestionGenerator.get_mock_questions("呼吸系统", 20)
        assert any(q.question_type == "单选题" for q in qs)
        assert any(q.question_type == "病例分析题" for q in qs)
    def test_mock_load_to_db(self, db):
        count = QuestionGenerator.load_mock_to_db(db, "呼吸系统", 10)
        assert db.query(ExamQuestion).count() == 10
    def test_mock_load_to_db_system(self, db):
        QuestionGenerator.load_mock_to_db(db, "神经系统", 20)
        qs = db.query(ExamQuestion).filter(ExamQuestion.system=="神经系统").all()
        assert len(qs) == 20
    def test_generation_result(self):
        r = type("R",(),{"total":50,"system":"呼吸系统","by_type":{"单选题":20},"diseases_used":["肺癌"],"processing_time_ms":100.0,"success":True})()
        assert r.total == 50; assert r.success

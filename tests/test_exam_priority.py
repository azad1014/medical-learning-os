"""考试优先级引擎测试"""
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from src.database.models import Base, Disease, ImagingSign
from src.exams.priority_engine import ExamPriorityEngine, DiseasePriority, EXAM_MODES

@pytest.fixture
def db():
    e = create_engine("sqlite:///:memory:", connect_args={"check_same_thread":False})
    Base.metadata.create_all(e)
    s = Session(bind=e)
    d = Disease(name="肺癌", definition="恶性肿瘤", ct_findings="分叶状肿块", xray_findings="肺门肿块", mri_findings="低信号", enhancement_features="不均匀", differential_diagnosis="肺结核、肺炎", high_freq_points="1.分叶征\n2.毛刺征\n3.TNM分期")
    s.add(d); s.flush()
    s.add(ImagingSign(disease_id=d.id, name="分叶征", description="边缘分叶"))
    s.add(ImagingSign(disease_id=d.id, name="毛刺征", description="边缘毛刺"))
    s.add(Disease(name="普通病", definition="测试"))
    s.commit(); yield s; s.close()

class TestExamPriorityEngine:
    def test_init_default(self):
        e = ExamPriorityEngine()
        assert e.mode == "期末考试模式"
    def test_init_custom_mode(self):
        e = ExamPriorityEngine("考研西综模式")
        assert e.mode == "考研西综模式"
    def test_init_invalid_mode(self):
        e = ExamPriorityEngine("invalid")
        assert e.mode == "期末考试模式"
    def test_available_modes(self):
        e = ExamPriorityEngine()
        assert len(e.get_available_modes()) == 3
    def test_high_freq_detection(self, db):
        e = ExamPriorityEngine()
        d = db.query(Disease).filter(Disease.name=="肺癌").first()
        dp = e.calculate_priority(d)
        assert dp.is_high_freq
    def test_normal_freq_detection(self, db):
        e = ExamPriorityEngine()
        d = db.query(Disease).filter(Disease.name=="普通病").first()
        dp = e.calculate_priority(d)
        assert not dp.is_high_freq
    def test_priority_score_high_freq(self, db):
        e = ExamPriorityEngine()
        d = db.query(Disease).filter(Disease.name=="肺癌").first()
        dp = e.calculate_priority(d)
        assert dp.priority_score > 50
    def test_priority_score_normal(self, db):
        e = ExamPriorityEngine()
        d = db.query(Disease).filter(Disease.name=="普通病").first()
        dp = e.calculate_priority(d)
        assert dp.priority_score < 50
    def test_card_count_high_freq(self, db):
        e = ExamPriorityEngine()
        d = db.query(Disease).filter(Disease.name=="肺癌").first()
        dp = e.calculate_priority(d)
        assert dp.card_count >= 10
    def test_card_count_normal(self, db):
        e = ExamPriorityEngine()
        d = db.query(Disease).filter(Disease.name=="普通病").first()
        dp = e.calculate_priority(d)
        assert dp.card_count >= 5
    def test_review_weight(self, db):
        e = ExamPriorityEngine()
        d = db.query(Disease).filter(Disease.name=="肺癌").first()
        dp = e.calculate_priority(d)
        assert 0.5 <= dp.review_weight <= 3.0
    def test_importance_factors(self, db):
        e = ExamPriorityEngine()
        d = db.query(Disease).filter(Disease.name=="肺癌").first()
        dp = e.calculate_priority(d)
        assert len(dp.importance_factors) >= 2
    def test_get_top(self, db):
        e = ExamPriorityEngine()
        top = e.get_top(db, n=5)
        assert len(top) <= 5
        assert top[0].disease_name == "肺癌"
    def test_get_high_freq_signs(self, db):
        e = ExamPriorityEngine()
        signs = e.get_high_freq_signs(db)
        assert len(signs) >= 1
    def test_get_high_freq_ddx(self, db):
        e = ExamPriorityEngine()
        ddx = e.get_high_freq_ddx(db)
        assert len(ddx) >= 1
    def test_get_stats(self, db):
        e = ExamPriorityEngine()
        stats = e.get_stats(db)
        assert stats["mode"] == "期末考试模式"
        assert stats["total"] >= 2
    def test_get_system_distribution(self, db):
        e = ExamPriorityEngine()
        dist = e.get_system_distribution(db)
        assert len(dist) >= 1
    def test_switch_mode(self, db):
        e = ExamPriorityEngine()
        assert e.switch_mode("考研西综模式")
        assert e.mode == "考研西综模式"
        stats = e.get_stats(db)
        assert stats["mode"] == "考研西综模式"
    def test_different_scores_by_mode(self, db):
        d = db.query(Disease).filter(Disease.name=="肺癌").first()
        e1 = ExamPriorityEngine("期末考试模式"); s1 = e1.calculate_priority(d).priority_score
        e2 = ExamPriorityEngine("考研西综模式"); s2 = e2.calculate_priority(d).priority_score
        assert s1 != s2  # Different modes give different scores
    def test_card_count_changes_with_mode(self, db):
        d = db.query(Disease).filter(Disease.name=="肺癌").first()
        e1 = ExamPriorityEngine("期末考试模式"); c1 = e1.calculate_priority(d).card_count
        e2 = ExamPriorityEngine("考研西综模式"); c2 = e2.calculate_priority(d).card_count
        assert c2 >= c1

"""错题本测试"""
import pytest
from sqlalchemy import create_engine; from sqlalchemy.orm import Session
from src.database.models import Base, WrongQuestion
from src.wrong.wrong_questions_service import WrongQuestionService, WRONG_SOURCES
@pytest.fixture
def db():
    e = create_engine("sqlite:///:memory:",connect_args={"check_same_thread":False})
    Base.metadata.create_all(e); s = Session(bind=e); yield s; s.close()
class TestWQS:
    def test_record_wrong(self,db):
        w = WrongQuestionService.record(db,"Q?","c",ua="w"); assert w.wrong_count==1 and w.correct_count==0
    def test_record_correct(self,db):
        w = WrongQuestionService.record(db,"Q?","c",ua="c"); assert w.wrong_count==0 and w.correct_count==1
    def test_record_existing(self,db):
        WrongQuestionService.record(db,"Q?","c",ua="w"); WrongQuestionService.record(db,"Q?","c",ua="w")
        assert db.query(WrongQuestion).count()==1 and db.query(WrongQuestion).first().wrong_count==2
    def test_get_all(self,db):
        WrongQuestionService.record(db,"Q1","A"); WrongQuestionService.record(db,"Q2","B")
        assert len(WrongQuestionService.get_all(db))==2
    def test_get_most_wrong(self,db):
        WrongQuestionService.record(db,"Q1","A",ua="x"); WrongQuestionService.record(db,"Q1","A",ua="x"); WrongQuestionService.record(db,"Q2","B",ua="y")
        assert WrongQuestionService.get_most_wrong(db,5)[0].wrong_count==2
    def test_search(self,db):
        WrongQuestionService.record(db,"肺癌CT","分叶状"); WrongQuestionService.record(db,"肺炎X线","实变")
        assert len(WrongQuestionService.search(db,"肺癌"))>=1
    def test_stats(self,db):
        WrongQuestionService.record(db,"Q1","A",ua="w"); WrongQuestionService.record(db,"Q1","A",ua="A")
        s = WrongQuestionService.get_stats(db)
        assert s["total"]==1 and s["total_wrong"]==1 and s["total_correct"]==1
    def test_gen_flashcard(self,db):
        w = WrongQuestionService.record(db,"Q?","C",ua="w")
        assert WrongQuestionService.gen_flashcard(db,w.question_id) is not None
    def test_add_to_fav(self,db):
        w = WrongQuestionService.record(db,"Q?","C",ua="w",dis="肺癌")
        assert WrongQuestionService.add_to_fav(db,w.question_id) is not None
    def test_delete(self,db):
        w = WrongQuestionService.record(db,"Q?","C")
        assert WrongQuestionService.delete(db,w.question_id) and len(WrongQuestionService.get_all(db))==0
    def test_review(self,db):
        w = WrongQuestionService.record(db,"Q?","C",ua="w")
        WrongQuestionService.review(db,w.question_id,ok=True)
        assert db.query(WrongQuestion).filter(WrongQuestion.question_id==w.question_id).first().correct_count==1
    def test_mock(self):
        assert len(WrongQuestionService.get_mock())>=3
    def test_load_mock(self,db):
        for m in WrongQuestionService.get_mock(): db.add(WrongQuestion(**m))
        db.commit(); assert db.query(WrongQuestion).count()>=3
    def test_sources(self):
        assert len(WRONG_SOURCES)==4

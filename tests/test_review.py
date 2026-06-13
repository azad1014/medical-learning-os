"""复习测试"""
import pytest
from datetime import datetime, timedelta
from sqlalchemy import create_engine;from sqlalchemy.orm import Session
from src.database.models import Base, ReviewSchedule
from src.review.review_service import ReviewService, sm2, QUALITY_MAP, QUALITY_NAMES
@pytest.fixture
def db():
    e=create_engine("sqlite:///:memory:",connect_args={"check_same_thread":False})
    Base.metadata.create_all(e);s=Session(bind=e);yield s;s.close()
class TestSM2:
    def test_again(self): i,ef,r=sm2(1);assert i==1 and r==0
    def test_hard(self): i,ef,r=sm2(2);assert i==1 and r==0
    def test_good_1st(self): i,ef,r=sm2(3);assert i==1 and r==1
    def test_good_2nd(self): i,ef,r=sm2(3,0,2.5,1);assert i==6 and r==2
    def test_good_3rd(self): i,ef,r=sm2(3,6,2.5,2);assert i==15 and r==3
    def test_ef_min(self): _,ef,_=sm2(1,0,1.3,0);assert ef==1.3
    def test_names(self):assert "Again" in QUALITY_NAMES
    def test_map(self):assert QUALITY_MAP["Good"]==3
class TestReview:
    def test_schedule(self,db):
        rs=ReviewService.schedule(db,"flashcard",1);assert rs.id>0
    def test_unschedule(self,db):
        rs=ReviewService.schedule(db,"f",1)
        assert ReviewService.unschedule(db,"f",1) and len(ReviewService.get_all(db))==0
    def test_due(self,db):
        rs=ReviewService.schedule(db,"f",1)
        rs.next_review_time=datetime.now()-timedelta(hours=1);db.commit()
        assert len(ReviewService.get_due(db))==1
    def test_not_due(self,db):
        rs=ReviewService.schedule(db,"f",1)
        rs.next_review_time=datetime.now()+timedelta(days=7);db.commit()
        assert len(ReviewService.get_due(db))==0
    def test_review_good(self,db):
        rs=ReviewService.schedule(db,"f",1,"t","f","b")
        r=ReviewService.review(db,rs.id,"Good")
        assert r.repetition_count==1 and r.total_correct==1
    def test_review_again(self,db):
        rs=ReviewService.schedule(db,"f",1)
        r=ReviewService.review(db,rs.id,"Again")
        assert r.repetition_count==0 and r.total_wrong==1
    def test_stats(self,db):
        rs=ReviewService.schedule(db,"f",1)
        ReviewService.review(db,rs.id,"Good");ReviewService.review(db,rs.id,"Again")
        s=ReviewService.get_stats(db)
        assert s["total"]==1 and s["total_reviews"]==2 and s["accuracy"]==50.0
    def test_plan(self,db):
        ReviewService.schedule(db,"f",1)
        p=ReviewService.get_plan(db,3)
        assert len(p)==3

"""SM-2间隔重复复习"""
from __future__ import annotations
from datetime import datetime, timedelta, date
from typing import List, Tuple
from loguru import logger
from src.database.models import ReviewSchedule, FlashCard, WrongQuestion, Favorite
QUALITY_MAP = {"Again":1,"Hard":2,"Good":3,"Easy":4}
QUALITY_NAMES = ["Again","Hard","Good","Easy"]
def sm2(quality,interval=0,ef=2.5,reps=0):
    if quality<3: nr=0; ni=1
    else:
        nr=reps+1
        if nr==1: ni=1
        elif nr==2: ni=6
        else: ni=round(interval*ef)
    nef=max(1.3, ef+(0.1-(5-quality)*(0.08+(5-quality)*0.02)))
    return ni, round(nef,2), nr
class ReviewService:
    @staticmethod
    def schedule(session, it, iid, title="", front="", back=""):
        e=session.query(ReviewSchedule).filter(ReviewSchedule.source_item_type==it,ReviewSchedule.source_item_id==iid).first()
        if e: return e
        rs=ReviewSchedule(source_item_type=it,source_item_id=iid,title=title,front=front,back=back,next_review_time=datetime.now())
        session.add(rs);session.commit();return rs
    @staticmethod
    def unschedule(session,it,iid):
        rs=session.query(ReviewSchedule).filter(ReviewSchedule.source_item_type==it,ReviewSchedule.source_item_id==iid).first()
        if rs: session.delete(rs);session.commit();return True
        return False
    @staticmethod
    def get_due(session):
        return session.query(ReviewSchedule).filter(ReviewSchedule.next_review_time<=datetime.now()).order_by(ReviewSchedule.next_review_time.asc()).all()
    @staticmethod
    def review(session,iid,qn):
        rs=session.query(ReviewSchedule).filter(ReviewSchedule.id==iid).first()
        if not rs or qn not in QUALITY_MAP: return None
        q=QUALITY_MAP[qn]
        ni,nef,nr=sm2(q,rs.interval,rs.easiness_factor,rs.repetition_count)
        rs.interval=ni;rs.easiness_factor=nef;rs.repetition_count=nr
        rs.last_review_time=datetime.now();rs.next_review_time=datetime.now()+timedelta(days=ni)
        if q>=3: rs.total_correct+=1
        else: rs.total_wrong+=1
        session.commit();return rs
    @staticmethod
    def get_all(session):
        return session.query(ReviewSchedule).order_by(ReviewSchedule.next_review_time.asc().nullslast()).all()
    @staticmethod
    def get_stats(session):
        a=session.query(ReviewSchedule).all()
        n=datetime.now()
        due=[r for r in a if r.next_review_time and r.next_review_time<=n]
        rt=[r for r in a if r.last_review_time and r.last_review_time.date()==date.today()]
        tc=sum(r.total_correct for r in a); tw=sum(r.total_wrong for r in a); tr=tc+tw
        return {"total":len(a),"due":len(due),"reviewed_today":len(rt),"total_reviews":tr,"total_correct":tc,"total_wrong":tw,"accuracy":round(tc/max(tr,1)*100,1)}
    @staticmethod
    def get_plan(session,days=7):
        p=[]
        for i in range(days):
            d=date.today()+timedelta(days=i)
            if i==0: cnt=session.query(ReviewSchedule).filter(ReviewSchedule.next_review_time<=datetime.combine(d,datetime.max.time())).count()
            else: cnt=session.query(ReviewSchedule).filter(datetime.combine(d,datetime.min.time())<=ReviewSchedule.next_review_time,ReviewSchedule.next_review_time<=datetime.combine(d,datetime.max.time())).count()
            p.append({"date":d.strftime("%m-%d"),"count":cnt,"is_today":i==0})
        return p
    @staticmethod
    def import_fc(session):
        c=0
        for f in session.query(FlashCard).all():
            if not session.query(ReviewSchedule).filter(ReviewSchedule.source_item_type=="flashcard",ReviewSchedule.source_item_id==f.id).first():
                ReviewService.schedule(session,"flashcard",f.id,title=f.front[:50],front=f.front,back=f.back);c+=1
        session.commit();return c
    @staticmethod
    def import_wq(session):
        c=0
        for w in session.query(WrongQuestion).all():
            if not session.query(ReviewSchedule).filter(ReviewSchedule.source_item_type=="wrong_question",ReviewSchedule.source_item_id==w.question_id).first():
                ReviewService.schedule(session,"wrong_question",w.question_id,title=w.question_text[:50],front=w.question_text,back=w.correct_answer);c+=1
        session.commit();return c
    @staticmethod
    def import_fav(session):
        c=0
        for f in session.query(Favorite).all():
            if not session.query(ReviewSchedule).filter(ReviewSchedule.source_item_type=="favorite",ReviewSchedule.source_item_id==f.favorite_id).first():
                ReviewService.schedule(session,"favorite",f.favorite_id,title=f.title[:50],front=f.title,back=f.content or "");c+=1
        session.commit();return c

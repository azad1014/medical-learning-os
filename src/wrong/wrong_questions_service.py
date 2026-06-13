"""错题本服务"""
from __future__ import annotations
from datetime import datetime
from typing import Optional
from loguru import logger
from sqlalchemy import or_
from src.database.models import WrongQuestion, FlashCard, Favorite
WRONG_SOURCES = ["模拟考试", "章节测试", "RAG问答", "闪卡测试"]
class WrongQuestionService:
    @staticmethod
    def record(session, q, ca, ua="", src="模拟考试", dis="", pg=0, ch="", spdf="") -> WrongQuestion:
        e = session.query(WrongQuestion).filter(WrongQuestion.question_text == q).first()
        if e:
            if ua != ca: e.wrong_count += 1
            else: e.correct_count += 1
            e.user_answer = ua; e.last_review_time = datetime.now(); session.commit(); return e
        w = WrongQuestion(question_text=q, user_answer=ua, correct_answer=ca, wrong_count=1 if ua!=ca else 0, correct_count=1 if ua==ca else 0, last_review_time=datetime.now(), question_source=src if src in WRONG_SOURCES else "模拟考试", disease=dis, page=pg, chapter=ch, source_pdf=spdf)
        session.add(w); session.commit(); return w
    @staticmethod
    def get_all(session, src=None, dis=None) -> list[WrongQuestion]:
        q = session.query(WrongQuestion).order_by(WrongQuestion.wrong_count.desc(), WrongQuestion.last_review_time.desc().nullslast())
        if src: q = q.filter(WrongQuestion.question_source == src)
        if dis: q = q.filter(WrongQuestion.disease == dis)
        return q.all()
    @staticmethod
    def get_most_wrong(session, limit=10): return session.query(WrongQuestion).order_by(WrongQuestion.wrong_count.desc()).limit(limit).all()
    @staticmethod
    def review(session, qid, ok=False):
        w = session.query(WrongQuestion).filter(WrongQuestion.question_id == qid).first()
        if not w: return False
        if ok: w.correct_count += 1
        else: w.wrong_count += 1
        w.last_review_time = datetime.now(); session.commit(); return True
    @staticmethod
    def delete(session, qid):
        w = session.query(WrongQuestion).filter(WrongQuestion.question_id == qid).first()
        if w: session.delete(w); session.commit(); return True
        return False
    @staticmethod
    def search(session, q):
        l = f"%{q}%"; return session.query(WrongQuestion).filter(or_(WrongQuestion.question_text.like(l), WrongQuestion.disease.like(l), WrongQuestion.correct_answer.like(l))).order_by(WrongQuestion.wrong_count.desc()).all()
    @staticmethod
    def get_stats(session):
        a = session.query(WrongQuestion).all()
        return {"total":len(a),"total_wrong":sum(q.wrong_count for q in a),"total_correct":sum(q.correct_count for q in a),"unreviewed":sum(1 for q in a if q.last_review_time is None),"most_wrong":[q for q in WrongQuestionService.get_most_wrong(session,5)]}
    @staticmethod
    def gen_flashcard(session, qid) -> Optional[FlashCard]:
        w = session.query(WrongQuestion).filter(WrongQuestion.question_id == qid).first()
        if not w: return None
        fc = FlashCard(disease_id=0,card_type="错题",front=w.question_text,back=w.correct_answer,tags=f"错题,{w.disease or ''}")
        session.add(fc); session.commit(); return fc
    @staticmethod
    def add_to_fav(session, qid, tag="必考") -> Optional[Favorite]:
        w = session.query(WrongQuestion).filter(WrongQuestion.question_id == qid).first()
        if not w: return None
        f = Favorite(favorite_type="question",title=f"[错题]{w.question_text[:50]}",content=f"正确答案: {w.correct_answer}",tag=tag,disease=w.disease or "",source_pdf=w.source_pdf or "",page=w.page or 0)
        session.add(f); session.commit(); return f
    @staticmethod
    def get_mock():
        return [{"question_text":"肺癌典型CT表现","user_answer":"片状模糊影","correct_answer":"分叶状肿块伴毛刺征","wrong_count":3,"correct_count":0,"question_source":"模拟考试","disease":"肺癌","page":15},
        {"question_text":"脑梗死超急性期最佳检查","user_answer":"CT平扫","correct_answer":"MRI DWI","wrong_count":2,"correct_count":1,"question_source":"章节测试","disease":"脑梗死"},
        {"question_text":"肺结核好发部位","user_answer":"肺底","correct_answer":"上叶尖后段和下叶背段","wrong_count":4,"correct_count":0,"question_source":"模拟考试","disease":"肺结核"},
        {"question_text":"大叶性肺炎典型X线","user_answer":"空洞","correct_answer":"肺叶实变伴空气支气管征","wrong_count":2,"correct_count":2,"question_source":"RAG问答","disease":"肺炎"},
        {"question_text":"中央型肺癌常见病理类型","user_answer":"腺癌","correct_answer":"鳞癌","wrong_count":3,"correct_count":0,"question_source":"闪卡测试","disease":"肺癌"}]
"""收藏夹服务"""
from __future__ import annotations
import json, csv, time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Optional
from loguru import logger
from src.database.disease_repository import DiseaseRepository
from src.database.models import Favorite, ExamQuestion, FlashCard, Highlight, ImagingSign

FAVORITE_TAGS = ["必考", "易混淆", "老师强调", "高频考点", "我的薄弱点"]
FAVORITE_TYPES = ["highlight", "disease", "sign", "question", "flashcard", "page"]

@dataclass
class AIRecommendation:
    title: str = ""; reason: str = ""; source: str = ""; priority: float = 0.0

class FavoritesService:
    @staticmethod
    def add(session, ftype: str, title: str, content: str = "", tag: str = "必考", source_pdf: str = "", page: int = 0, disease: str = "") -> Favorite:
        fav = Favorite(favorite_type=ftype, title=title, content=content, tag=tag, source_pdf=source_pdf, page=page, disease=disease)
        session.add(fav); session.commit(); logger.info(f"收藏: {title} [{tag}]"); return fav
    @staticmethod
    def delete(session, fav_id: int) -> bool:
        f = session.query(Favorite).filter(Favorite.favorite_id == fav_id).first()
        if f: session.delete(f); session.commit(); return True
        return False
    @staticmethod
    def get_all(session, tag: Optional[str] = None, ftype: Optional[str] = None) -> list[Favorite]:
        q = session.query(Favorite).order_by(Favorite.created_time.desc())
        if tag: q = q.filter(Favorite.tag == tag)
        if ftype: q = q.filter(Favorite.favorite_type == ftype)
        return q.all()
    @staticmethod
    def search(session, query: str) -> list[Favorite]:
        from sqlalchemy import or_
        like = f"%{query}%"
        return session.query(Favorite).filter(or_(Favorite.title.like(like), Favorite.content.like(like), Favorite.disease.like(like))).order_by(Favorite.created_time.desc()).all()
    @staticmethod
    def get_stats(session) -> dict:
        favs = session.query(Favorite).all()
        by_tag = {t: sum(1 for f in favs if f.tag == t) for t in FAVORITE_TAGS}
        by_type = {t: sum(1 for f in favs if f.favorite_type == t) for t in FAVORITE_TYPES}
        return {"total": len(favs), "by_tag": by_tag, "by_type": by_type}
    @staticmethod
    def export_csv(session, filepath: Path) -> Path:
        favs = session.query(Favorite).order_by(Favorite.created_time.desc()).all()
        import csv
        with open(filepath, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f); w.writerow(["favorite_id","type","title","content","tag","disease","source_pdf","page","created"])
            for fav in favs: w.writerow([fav.favorite_id,fav.favorite_type,fav.title,fav.content,fav.tag,fav.disease or "",fav.source_pdf or "",fav.page or "",fav.created_time.isoformat()])
        logger.info(f"收藏导出: {filepath}"); return filepath
    @staticmethod
    def export_json(session, filepath: Path) -> Path:
        favs = session.query(Favorite).order_by(Favorite.created_time.desc()).all()
        data = [{"favorite_id":f.favorite_id,"type":f.favorite_type,"title":f.title,"content":f.content,"tag":f.tag,"disease":f.disease,"source_pdf":f.source_pdf,"page":f.page,"created":f.created_time.isoformat()} for f in favs]
        with open(filepath, "w", encoding="utf-8") as f: json.dump(data, f, ensure_ascii=False, indent=2)
        return filepath
    @staticmethod
    def get_ai_recommendations(session) -> list[AIRecommendation]:
        recs = []
        existing = set(f.title for f in session.query(Favorite).all())
        diseases = DiseaseRepository(session).search("", limit=9999)
        for d in diseases:
            if d.name not in existing and (d.high_freq_points or "").strip() not in ("","无","文本未提及"):
                recs.append(AIRecommendation(title=f"收藏疾病: {d.name}", reason=f"该疾病有考点数据，建议收藏以便快速复习", source="AI分析-考点检测", priority=0.9))
        signs = session.query(ImagingSign).all() if hasattr(Disease, "signs") else []
        for s in signs[:5]:
            if s.name not in existing: recs.append(AIRecommendation(title=f"收藏征象: {s.name}", reason="典型影像征象，考试高频出现", source="AI分析-征象频率", priority=0.8))
        exams = session.query(ExamQuestion).all()
        if exams:
            diseases_in_questions = set(q.disease.name for q in exams if q.disease)
            for d in diseases_in_questions:
                if d not in existing: recs.append(AIRecommendation(title=f"收藏题目相关: {d}", reason="该疾病在试题中多次出现，建议重点复习", source="AI分析-试题统计", priority=0.85))
        return sorted(recs, key=lambda x: -x.priority)[:10]
    @staticmethod
    def get_sprint_review(session) -> list[Favorite]:
        return session.query(Favorite).filter(Favorite.tag.in_(["必考","高频考点","我的薄弱点"])).order_by(Favorite.created_time.desc()).limit(30).all()
    @staticmethod
    def get_mock_favorites() -> list[dict]:
        return [
            {"favorite_type":"disease","title":"肺癌","content":"分叶状肿块，毛刺征，胸膜凹陷征","tag":"必考","disease":"肺癌"},
            {"favorite_type":"disease","title":"脑梗死","content":"DWI高信号ADC低信号","tag":"高频考点","disease":"脑梗死"},
            {"favorite_type":"sign","title":"分叶征","content":"肿瘤边缘分叶状","tag":"必考","disease":"肺癌"},
            {"favorite_type":"sign","title":"空气支气管征","content":"实变区内含气支气管","tag":"易混淆","disease":"肺炎"},
            {"favorite_type":"question","title":"【单选题】肺癌CT表现","content":"分叶状肿块最常见于？","tag":"老师强调","disease":"肺癌"},
            {"favorite_type":"flashcard","title":"肺癌→CT表现","content":"分叶状肿块、毛刺征","tag":"高频考点","disease":"肺癌"},
            {"favorite_type":"page","title":"呼吸系统章节总复习","content":"第15-45页","tag":"必考","source_pdf":"医学影像学.pdf","page":15},
            {"favorite_type":"highlight","title":"肺癌TNM分期","content":"T1-T4,N0-N3,M0-M1","tag":"我的薄弱点","disease":"肺癌","page":20},
            {"favorite_type":"disease","title":"肺炎","content":"肺叶实变，空气支气管征","tag":"易混淆","disease":"肺炎"},
            {"favorite_type":"disease","title":"肺结核","content":"上叶尖后段好发，多种病灶共存","tag":"高频考点","disease":"肺结核"},
        ]
    @staticmethod
    def load_mock_to_db(session):
        for f in FavoritesService.get_mock_favorites():
            session.add(Favorite(**f))
        session.commit()
        return len(FavoritesService.get_mock_favorites())

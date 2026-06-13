"""统一访问层：DiseaseV2 + DiseaseRow 兼容包装"""
from __future__ import annotations
from typing import Optional
from src.database.connection import get_session
from src.database.models import Disease as OldDisease
from sqlalchemy import text


class DiseaseRow:
    """兼容 Disease ORM，支持 .name .definition 等属性访问"""
    def __init__(self, data: dict):
        self.__dict__["_d"] = {}
        for k, v in data.items():
            self._d[k] = v
    def __getattr__(self, name):
        return self._d.get(name, "")
    def __setattr__(self, name, value):
        self._d[name] = value
    def get(self, key, default=None):
        return self.__dict__["_d"].get(key, default)
    def __contains__(self, key):
        return key in self.__dict__["_d"]
    def __getitem__(self, key):
        return self.__dict__["_d"].get(key, "")
    def __repr__(self):
        return "<DiseaseRow: %s>" % self.name


class DiseaseRepository:
    """疾病仓库 - DiseaseV2优先，旧表回退"""

    def __init__(self, session=None):
        self._s = session or get_session()

    def get_disease(self, name: str) -> Optional[DiseaseRow]:
        r = self._s.execute(text("SELECT * FROM disease_v2 WHERE name=:n"), {"n": name}).first()
        if r:
            return DiseaseRow(dict(r._mapping))
        o = self._s.query(OldDisease).filter(OldDisease.name == name).first()
        if o:
            return DiseaseRow({c.name: getattr(o, c.name) for c in OldDisease.__table__.columns})
        return None

    def get_disease_knowledge(self, name: str) -> Optional[DiseaseRow]:
        result = self.get_disease(name)
        if not result:
            return None
        o = self._s.query(OldDisease).filter(OldDisease.name == name).first()
        if o:
            for f in ["definition", "pathology", "ct_findings", "mri_findings", "xray_findings", "high_freq_points"]:
                if not result.get(f):
                    v = getattr(o, f, None)
                    if v and str(v).strip() not in ("None", "", "text not extracted", "\u6587\u672c\u672a\u63d0\u53d6", "\u6587\u672c\u672a\u63d0\u53ca"):
                        setattr(result, f, str(v).strip())
        return result

    def search(self, query: str, limit: int = 50):
        q = f"%{query}%"
        rows = self._s.execute(text("SELECT * FROM disease_v2 WHERE name LIKE :q LIMIT :lim"), {"q": q, "lim": limit}).fetchall()
        return [DiseaseRow(dict(r._mapping)) for r in rows]

    def get_core_diseases(self, limit: int = 100):
        rows = self._s.execute(text("SELECT * FROM disease_v2 WHERE level='CORE' LIMIT :lim"), {"lim": limit}).fetchall()
        return [DiseaseRow(dict(r._mapping)) for r in rows]

    def get_random_disease(self, count: int = 1):
        rows = self._s.execute(text("SELECT * FROM disease_v2 ORDER BY RANDOM() LIMIT :cnt"), {"cnt": count}).fetchall()
        return [DiseaseRow(dict(r._mapping)) for r in rows]

    def count_by_category(self) -> dict:
        return {"disease_v2": self._s.execute(text("SELECT COUNT(*) FROM disease_v2")).scalar()}

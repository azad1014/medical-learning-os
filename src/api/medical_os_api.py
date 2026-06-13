"""Medical OS API Layer - 统一医学AI服务接口

所有下游模块必须通过此API访问数据，禁止直接访问ORM/DB。
"""

from __future__ import annotations
from typing import Optional
from src.database.disease_repository import DiseaseRepository
from loguru import logger


class MedicalOSAPI:
    """医学AI操作系统统一API"""
    
    def __init__(self, session=None):
        self._repo = DiseaseRepository(session)
    
    def get_disease(self, name: str) -> Optional[dict]:
        """获取疾病完整知识"""
        row = self._repo.get_disease_knowledge(name)
        if not row:
            return None
        return {
            "name": row.name,
            "canonical_name": row.get("canonical_name", ""),
            "system_name": row.system_name,
            "organ_name": row.organ_name,
            "definition": row.definition,
            "pathology": row.pathology,
            "imaging": {
                "ct": row.ct_findings,
                "mri": row.mri_findings,
                "xray": row.xray_findings,
            },
            "high_freq_points": row.high_freq_points,
        }
    
    def search_disease(self, query: str, limit: int = 20) -> list[dict]:
        """搜索疾病"""
        rows = self._repo.search(query, limit=limit)
        return [{
            "name": r.name,
            "system_name": r.system_name,
            "organ_name": r.organ_name,
            "definition": (r.definition or "")[:100],
        } for r in rows]
    
    def generate_flashcard_disease(self, name: str) -> dict:
        """生成疾病闪卡"""
        disease = self._repo.get_disease_knowledge(name)
        if not disease:
            return {"error": "not_found"}
        return {
            "disease_name": disease.name,
            "system": disease.system_name,
            "definition": disease.definition or "",
            "imaging_highlights": (disease.ct_findings or "")[:200],
            "key_points": (disease.high_freq_points or ""),
            "source": "disease_v2",
        }
    
    def generate_exam_question(self, name: str) -> dict:
        """生成考试题目"""
        disease = self._repo.get_disease_knowledge(name)
        if not disease:
            return {"error": "not_found"}
        return {
            "disease_name": disease.name,
            "stem": f"关于{disease.name}的影像学表现，以下哪项描述是正确的？",
            "options": [
                f"A. {disease.definition[:50] if disease.definition else '典型表现'}",
                f"B. {disease.ct_findings[:50] if disease.ct_findings else 'CT表现'}",
                f"C. {disease.mri_findings[:50] if disease.mri_findings else 'MRI表现'}",
                f"D. 以上均正确",
            ],
            "correct_answer": "D",
            "explanation": f"{disease.name}的典型影像学表现包括CT上{disease.ct_findings[:100] if disease.ct_findings else '典型改变'}",
            "system": disease.system_name,
        }
    
    def rag_query(self, query: str, limit: int = 5) -> dict:
        """RAG检索"""
        results = self._repo.search(query, limit=limit)
        return {
            "query": query,
            "retrieved_diseases": [{
                "name": r.name,
                "system": r.system_name,
                "definition": (r.definition or "")[:200],
            } for r in results],
            "result_count": len(results),
        }

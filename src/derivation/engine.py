"""
Derivation Engine - single source of truth content generator
All flashcards, questions, exams derived ONLY from diseaseV2
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Optional
import random

EMPTY = {"None", "", "text not extracted", "\u6587\u672c\u672a\u63d0\u53d6", "\u6587\u672c\u672a\u63d0\u53ca"}

def has_content(val) -> bool:
    return bool(val and str(val).strip() not in EMPTY)

@dataclass
class FlashcardContent:
    disease_id: int
    disease_name: str
    card_type: str
    front: str
    back: str
    tags: list = field(default_factory=list)

@dataclass
class QuestionContent:
    disease_id: int
    disease_name: str
    question_type: str
    question_text: str
    options: dict
    correct_answer: str
    explanation: str
    system: str = ""

class DerivationEngine:
    """Central derivation engine - all content from diseaseV2 only"""
    
    @staticmethod
    def derive_flashcards(disease) -> list[FlashcardContent]:
        cards = []
        level = getattr(disease, 'level', None) or 'CATEGORY'
        did = getattr(disease, 'id', 0)
        name = getattr(disease, 'name', '')
        if not did or not name or level == 'CATEGORY':
            return cards
        if has_content(disease.definition):
            cards.append(FlashcardContent(did, name, "\u5b9a\u4e49", f"{name}\u7684\u5b9a\u4e49\u662f\u4ec0\u4e48\uff1f", disease.definition, ["\u5b9a\u4e49"]))
        if has_content(disease.pathology):
            cards.append(FlashcardContent(did, name, "\u75c5\u7406", f"{name}\u7684\u75c5\u7406\u673a\u5236\uff1f", disease.pathology, ["\u75c5\u7406"]))
        if has_content(disease.ct_findings):
            cards.append(FlashcardContent(did, name, "CT", f"{name}\u7684CT\u8868\u73b0\uff1f", disease.ct_findings, ["CT"]))
        if has_content(disease.mri_findings):
            cards.append(FlashcardContent(did, name, "MRI", f"{name}\u7684MRI\u8868\u73b0\uff1f", disease.mri_findings, ["MRI"]))
        if has_content(disease.xray_findings):
            cards.append(FlashcardContent(did, name, "X\u7ebf", f"{name}\u7684X\u7ebf\u8868\u73b0\uff1f", disease.xray_findings, ["X\u7ebf"]))
        if has_content(disease.high_freq_points):
            cards.append(FlashcardContent(did, name, "\u8003\u70b9", f"{name}\u7684\u9ad8\u9891\u8003\u70b9", disease.high_freq_points, ["\u8003\u70b9"]))
        return cards
    
    @staticmethod
    def derive_questions(disease) -> list[QuestionContent]:
        qs = []
        level = getattr(disease, 'level', None) or 'CATEGORY'
        did = getattr(disease, 'id', 0)
        name = getattr(disease, 'name', '')
        sys_n = getattr(disease, 'system_name', '')
        if not did or not name or level == 'CATEGORY':
            return qs
        if level == 'CORE':
            if has_content(disease.definition):
                qs.append(QuestionContent(did, name, "\u5355\u9009\u9898", f"{name}\u7684\u5178\u578b\u5b9a\u4e49\u662f\uff1f",
                    {"A": disease.definition[:50]+("..." if len(disease.definition)>50 else ""), "B": "\u5176\u4ed6\u75be\u75c5\u7684\u5b9a\u4e49", "C": "\u6b63\u5e38\u89e3\u5256\u63cf\u8ff0", "D": "\u4e34\u5e8a\u75c7\u72b6\u63cf\u8ff0"},
                    "A", f"{name}\u7684\u5b9a\u4e49\uff1a{disease.definition[:300]}", sys_n))
            if has_content(disease.ct_findings):
                qs.append(QuestionContent(did, name, "\u5355\u9009\u9898", f"{name}\u7684\u5178\u578bCT\u8868\u73b0\u662f\uff1f",
                    {"A": disease.ct_findings[:40]+"...", "B": "\u7247\u72b6\u6a21\u7cca\u5f71", "C": "\u7a7a\u6d1e", "D": "\u9499\u5316"},
                    "A", f"{name}\u7684CT\u8868\u73b0\uff1a{disease.ct_findings[:300]}", sys_n))
            if has_content(disease.mri_findings):
                qs.append(QuestionContent(did, name, "\u5355\u9009\u9898", f"{name}\u7684\u5178\u578bMRI\u8868\u73b0\u662f\uff1f",
                    {"A": disease.mri_findings[:40]+"...", "B": "T1WI\u4f4e\u4fe1\u53f7", "C": "T2WI\u9ad8\u4fe1\u53f7", "D": "\u589e\u5f3a\u626b\u63cf\u663e\u7740\u5f3a\u5316"},
                    "A", f"{name}\u7684MRI\u8868\u73b0\uff1a{disease.mri_findings[:300]}", sys_n))
            if has_content(disease.differential_diagnosis):
                qs.append(QuestionContent(did, name, "\u5355\u9009\u9898", f"{name}\u9700\u8981\u4e0e\u54ea\u4e9b\u75be\u75c5\u9274\u522b\uff1f",
                    {"A": disease.differential_diagnosis[:40]+"...", "B": "\u4ee5\u4e0a\u90fd\u662f", "C": "\u65e0\u9700\u9274\u522b", "D": "\u4e0d\u80fd\u786e\u5b9a"},
                    "A", f"{name}\u7684\u9274\u522b\u8bca\u65ad\uff1a{disease.differential_diagnosis[:300]}", sys_n))
        elif level in ('SUBTYPE', 'PATHOLOGY'):
            if has_content(disease.definition):
                qs.append(QuestionContent(did, name, "\u5355\u9009\u9898", f"{name}\u7684\u7279\u70b9\u662f\uff1f",
                    {"A": disease.definition[:50]+"...", "B": "\u975e\u7279\u5f02\u6027\u8868\u73b0", "C": "\u5e38\u89c1\u4e8e\u8001\u5e74\u4eba", "D": "\u9700\u624b\u672f\u6cbb\u7597"},
                    "A", f"{name}\uff1a{disease.definition[:300]}", sys_n))
        return qs
    
    @staticmethod
    def derive_exam(diseases, count: int = 50) -> list[QuestionContent]:
        core = [d for d in diseases if getattr(d, 'level', None) == 'CORE' and (has_content(d.definition) or has_content(d.ct_findings))]
        random.shuffle(core)
        result = []
        for d in core:
            qs = DerivationEngine.derive_questions(d)
            if qs:
                result.append(random.choice(qs))
                if len(result) >= count:
                    break
        return result

"""考试强化模式 - 优先级引擎"""
from __future__ import annotations
import re
from dataclasses import dataclass, field
from loguru import logger
from src.database.disease_repository import DiseaseRepository
from src.database.models import ImagingSign
from src.flashcards.generator import HIGH_FREQ_DISEASES, NORMAL_CARD_COUNT, HIGH_FREQ_CARD_COUNT

EXAM_MODES = {
    "期末考试模式": {"name":"期末考试模式","description":"侧重教材基础知识点、定义、典型影像表现","weights":{"completeness":0.3,"high_freq":0.3,"exam_points":0.2,"signs":0.2},"card_multiplier":1.0,"highlight_systems":[]},
    "考研西综模式": {"name":"考研西综模式","description":"侧重高频考点、鉴别诊断、易错点、历年真题知识点","weights":{"completeness":0.15,"high_freq":0.35,"exam_points":0.35,"signs":0.15},"card_multiplier":1.5,"highlight_systems":["呼吸系统","循环系统","消化系统","神经系统"]},
    "执业医师模式":{"name":"执业医师模式","description":"侧重临床实用知识、诊断流程、检查方法选择","weights":{"completeness":0.2,"high_freq":0.25,"exam_points":0.3,"signs":0.25},"card_multiplier":1.2,"highlight_systems":[]},
}

@dataclass
class DiseasePriority:
    disease_name: str = ""
    priority_score: float = 0.0
    card_count: int = NORMAL_CARD_COUNT
    review_weight: float = 1.0
    is_high_freq: bool = False
    completeness_score: float = 0.0
    exam_points_count: int = 0
    sign_count: int = 0
    importance_factors: list[str] = field(default_factory=list)

class ExamPriorityEngine:
    SYSTEM_HIGH_FREQ = {
        "呼吸系统": ["肺癌","肺结核","肺炎","肺栓塞","支气管扩张","肺气肿"],
        "循环系统": ["冠心病","心肌梗死","心包积液","主动脉夹层"],
        "消化系统": ["肝癌","胰腺癌","肝血管瘤","胆囊炎","胰腺炎"],
        "泌尿系统": ["肾癌","肾结石","肾囊肿"],
        "神经系统": ["脑梗死","脑出血","脑膜瘤","胶质瘤"],
        "骨骼系统": ["骨肉瘤","骨折","骨质疏松"],
    }
    def __init__(self, mode="期末考试模式"):
        if mode not in EXAM_MODES: mode = "期末考试模式"
        self._mode = mode; self._config = EXAM_MODES[mode]
    @property
    def mode(self): return self._mode
    @property
    def config(self): return self._config
    def get_available_modes(self): return list(EXAM_MODES.keys())
    def get_mode_description(self, m): return EXAM_MODES.get(m,{}).get("description","")
    def calculate_priority(self, disease):
        dp = DiseasePriority(disease_name=disease.name)
        dp.is_high_freq = disease.name in HIGH_FREQ_DISEASES
        fields = [("definition",0.15),("pathology",0.1),("image_techniques",0.1),("xray_findings",0.15),("ct_findings",0.2),("mri_findings",0.15),("enhancement_features",0.1),("differential_diagnosis",0.15),("high_freq_points",0.2)]
        completeness = 0.0
        for f,w in fields:
            v = getattr(disease,f,"") or ""
            if v and v not in ("无","文本未提及",""): completeness += w
        dp.completeness_score = min(completeness, 1.0)
        pts = disease.high_freq_points or ""
        if pts and pts not in ("无","文本未提及",""):
            dp.exam_points_count = len(re.findall(r"\d+\.",pts)) + pts.count("\n") + 1
        if dp.exam_points_count > 10: dp.exam_points_count = 10
        if dp.exam_points_count == 0 and pts and pts not in ("无","文本未提及",""): dp.exam_points_count = 1
        dp.sign_count = len(disease.signs) if hasattr(disease,"signs") and disease.signs else 0
        w = self._config["weights"]
        dp.priority_score = round(w["completeness"]*dp.completeness_score*100 + w["high_freq"]*(100 if dp.is_high_freq else 20) + w["exam_points"]*min(dp.exam_points_count*10,100) + w["signs"]*min(dp.sign_count*15,100), 1)
        if dp.is_high_freq: dp.card_count = int(HIGH_FREQ_CARD_COUNT * self._config["card_multiplier"])
        else: dp.card_count = int(NORMAL_CARD_COUNT * self._config["card_multiplier"])
        dp.card_count = max(dp.card_count, 5)
        dp.review_weight = round(max(0.5, min(3.0, dp.priority_score/100)), 1)
        if dp.is_high_freq: dp.importance_factors.append("高频疾病")
        if dp.completeness_score >= 0.7: dp.importance_factors.append("数据完整")
        if dp.exam_points_count >= 3: dp.importance_factors.append(f"考点丰富({dp.exam_points_count}个)")
        if dp.sign_count >= 2: dp.importance_factors.append(f"征象明确({dp.sign_count}个)")
        return dp
    def analyze_all(self, session):
        ps = [self.calculate_priority(d) for d in DiseaseRepository(session).search("", limit=9999)]
        ps.sort(key=lambda x: x.priority_score, reverse=True); return ps
    def get_top(self, session, n=20): return self.analyze_all(session)[:n]
    def get_high_freq_signs(self, session):
        signs = session.query(ImagingSign).all()
        freq = {}
        for s in signs: freq[s.name] = freq.get(s.name,0)+1
        return [{"name":n,"count":c} for n,c in sorted(freq.items(),key=lambda x:-x[1])[:10]]
    def get_high_freq_ddx(self, session):
        freq = {}
        for d in DiseaseRepository(session).search("", limit=9999):
            if d.differential_diagnosis and d.differential_diagnosis not in ("无","文本未提及"):
                for item in re.split(r"[、,，]",d.differential_diagnosis):
                    item = item.strip()
                    if item and len(item)>=2: freq[item] = freq.get(item,0)+1
        return [{"name":n,"count":c} for n,c in sorted(freq.items(),key=lambda x:-x[1])[:10]]
    def get_stats(self, session):
        ps = self.analyze_all(session)
        return {"mode":self._mode,"mode_description":self._config["description"],"total":len(ps),"high_freq_count":sum(1 for p in ps if p.is_high_freq),"avg_priority":round(sum(p.priority_score for p in ps)/len(ps),1) if ps else 0,"top_score":ps[0].priority_score if ps else 0,"card_multiplier":self._config["card_multiplier"]}
    def get_system_distribution(self, session):
        ps = self.analyze_all(session); sm = {}
        for dp in ps:
            assigned = False
            for sys,diseases in self.SYSTEM_HIGH_FREQ.items():
                if dp.disease_name in diseases:
                    sm.setdefault(sys,[]).append(dp); assigned=True; break
            if not assigned: sm.setdefault("其他",[]).append(dp)
        return [{"system":s,"disease_count":len(dps),"avg_priority":round(sum(p.priority_score for p in dps)/len(dps),1) if dps else 0,"top_diseases":[d.disease_name for d in dps[:3]]} for s,dps in sorted(sm.items())]
    def switch_mode(self, new_mode):
        if new_mode in EXAM_MODES: self._mode = new_mode; self._config = EXAM_MODES[new_mode]; return True
        return False

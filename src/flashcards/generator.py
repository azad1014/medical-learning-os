from __future__ import annotations
import json, time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional
from loguru import logger
from src.database.models import Disease, FlashCard
from src.llm.service import LLMService

HIGH_FREQ_DISEASES = {"肺癌", "肺结核", "肺炎", "脑梗死", "脑出血", "肝癌", "胰脾癌", "肺栓塞"}
NORMAL_CARD_COUNT = 8
HIGH_FREQ_CARD_COUNT = 18

@dataclass
class FlashCardData:
    card_type: str = ""
    front: str = ""
    back: str = ""
    tags: list[str] = field(default_factory=list)

@dataclass
class GenerationResult:
    total_generated: int = 0
    diseases_processed: list[str] = field(default_factory=list)
    processing_time_ms: float = 0.0

class FlashCardGenerator:
    CARD_TYPES = ["疾病→表现", "表现→疾病", "检查技术", "鉴别诊断", "高频考点"]
    def __init__(self, llm_service: Optional[LLMService] = None):
        self._llm = llm_service
        self._prompt = self._load_prompt()
    @staticmethod
    def _load_prompt() -> str:
        p = Path(__file__).resolve().parent.parent / "prompts" / "flashcard_generation.txt"
        return p.read_text("utf-8") if p.exists() else ""
    @staticmethod
    def is_high_freq(name: str) -> bool:
        return name in HIGH_FREQ_DISEASES
    def get_card_count(self, name: str) -> int:
        return HIGH_FREQ_CARD_COUNT if self.is_high_freq(name) else NORMAL_CARD_COUNT
    def generate_with_llm(self, disease: Disease) -> list[FlashCardData]:
        if not self._llm:
            return self._generate_template(disease)
        card_count = self.get_card_count(disease.name)
        ctx = self._build_context(disease)
        prompt = self._prompt.replace("{disease_data}", ctx).replace("{card_count}", str(card_count))
        try:
            r = self._llm.extract_structured(prompt, temperature=0.2)
            if isinstance(r, list):
                return [FlashCardData(**i) for i in r if all(k in i for k in ("card_type","front","back"))]
        except: pass
        return self._generate_template(disease)
    def _generate_template(self, disease: Disease) -> list[FlashCardData]:
        cards = []; cnt = self.get_card_count(disease.name); d = disease
        findings = [x for x in [d.xray_findings,d.ct_findings,d.mri_findings,d.enhancement_features] if x and x not in ("无","文本未提及","")]
        for i in range(max(1,int(cnt*0.3))):
            if findings: f=findings[i%len(findings)]; cards.append(FlashCardData(card_type="疾病→表现",front=f"{d.name}的影像表现是什么？",back=f,tags=[d.name]))
        for i in range(max(1,int(cnt*0.2))):
            if findings: f=findings[i%len(findings)]; s=(f[:30]+"…") if len(f)>30 else f; cards.append(FlashCardData(card_type="表现→疾病",front=f"以下表现最常见于哪种癌症？\n{s}",back=d.name,tags=[d.name]))
        if d.image_techniques and d.image_techniques not in ("无","文本未提及"):
            cards.append(FlashCardData(card_type="检查技术",front=f"{d.name}的常用检查方法有哪些？",back=d.image_techniques,tags=[d.name]))
        for i in range(max(1,int(cnt*0.15))):
            if d.differential_diagnosis: dd=[x.strip() for x in d.differential_diagnosis.split("、") if x.strip()]; cards.append(FlashCardData(card_type="鉴别诊断",front=f"{d.name}的鉴别诊断包括哪些？",back=d.differential_diagnosis,tags=[d.name]))
        if d.high_freq_points: cards.append(FlashCardData(card_type="高频考点",front=f"【考点】{d.name}",back=d.high_freq_points,tags=[d.name]))
        while len(cards) < cnt:
            cards.append(FlashCardData(card_type="高频考点",front=f"{d.name}的定义是什么？",back="详见教材。",tags=[d.name]))
        return cards[:cnt]
    @staticmethod
    def _build_context(d: Disease) -> str:
        parts=[f"癌症名称：{d.name}"]
        for a,l in [("definition","定义"),("pathology","癌理基础"),("image_techniques","检查技术"),("xray_findings","X线表现"),("ct_findings","CT表现"),("mri_findings","MRI表现"),("enhancement_features","增强特点"),("differential_diagnosis","鉴别诊断"),("high_freq_points","高频考点")]:
            v=getattr(d,a,"") or ""
            if v and v not in ("无","文本未提及",""): parts.append(f"{l}：{v}")
        return "\n".join(parts)
    def generate_and_save(self, diseases, session) -> GenerationResult:
        r=GenerationResult(); s=time.time()
        for d in diseases:
            for c in self.generate_with_llm(d):
                session.add(FlashCard(disease_id=d.id,card_type=c.card_type,front=c.front,back=c.back,tags=json.dumps(c.tags,ensure_ascii=False)))
            r.total_generated+=len(cards_from_d); r.diseases_processed.append(d.name)
        session.commit(); r.processing_time_ms=(time.time()-s)*1000; return r
    @staticmethod
    def get_mock_cards(name: str) -> list[FlashCardData]:
        from src.flashcards.mock_data import MOCK_CARDS
        return [FlashCardData(**c) for c in MOCK_CARDS.get(name, [])]

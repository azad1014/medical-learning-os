"""医学试题生成器"""
from __future__ import annotations
import json, random, time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional
from loguru import logger
from src.database.disease_repository import DiseaseRepository
from src.database.models import ExamQuestion
from src.llm.service import LLMService

# 动态从 DiseaseV2 获取疾病列表
def _get_v2_diseases(session, system=None):
    from sqlalchemy import text
    if system:
        rows = session.execute(text("SELECT name FROM disease_v2 WHERE system_name=:s AND level IN ('CORE','SUBTYPE','PATHOLOGY') ORDER BY name"), {"s": system}).fetchall()
    else:
        rows = session.execute(text("SELECT name FROM disease_v2 WHERE level IN ('CORE','SUBTYPE','PATHOLOGY') ORDER BY name")).fetchall()
    return [r[0] for r in rows]

SYSTEM_MAP = {
    "呼吸系统": [],
    "循环系统": [],
    "消化系统": [],
    "泌尿系统": [],
    "神经系统": [],
}
QUESTION_TYPES = ["单选题","多选题","简答题","病例分析题","影像描述题"]
TYPE_RATIOS = [0.4, 0.1, 0.2, 0.15, 0.15]
TOTAL_QUESTIONS = 50

@dataclass
class QuestionData:
    question_type: str = ""
    question_text: str = ""
    options: Optional[dict] = None
    correct_answer: str = ""
    explanation: str = ""
    difficulty: str = "中"

@dataclass
class GenerationResult:
    total: int = 0; system: str = ""; by_type: dict = field(default_factory=dict)
    diseases_used: list[str] = field(default_factory=list)
    processing_time_ms: float = 0.0; success: bool = False

class QuestionGenerator:
    def __init__(self, llm_service: Optional[LLMService] = None):
        self._llm = llm_service
        self._prompt = self._load_prompt()
    @staticmethod
    def _load_prompt() -> str:
        p = Path(__file__).resolve().parent.parent / "prompts" / "exam_generation.txt"
        return p.read_text("utf-8") if p.exists() else ""
    def get_system_diseases(self, system: str, session=None) -> list[str]:
        if session:
            return _get_v2_diseases(session, system if system != "全部" else None)
        return SYSTEM_MAP.get(system, [])
    def generate_for_system(self, system: str, session, count: int = TOTAL_QUESTIONS) -> GenerationResult:
        result = GenerationResult(system=system, success=False)
        start = time.time()
        diseases = self.get_system_diseases(system, session)
        existing = []
        for name in diseases:
            d = DiseaseRepository(session).get_disease_knowledge(name)
            if d: existing.append(d)
        if not existing:
            result.success = False
            result.processing_time_ms = (time.time()-start)*1000
            return result
        result.diseases_used = [d.name for d in existing]
        parts = []
        for d in existing:
            fields = []
            for a,l in [("definition","定义"),("ct_findings","CT"),("xray_findings","X线"),("mri_findings","MRI"),("enhancement_features","增强"),("differential_diagnosis","鉴别诊断"),("high_freq_points","考点")]:
                v = getattr(d,a,"") or ""
                if v and v not in ("无","文本未提及",""): fields.append(f"{l}:{v}")
            if fields: parts.append(f"疾病:{d.name}\n"+"\n".join(fields))
        ctx = "\n\n".join(parts)
        prompt = self._prompt.replace("{disease_data}",ctx).replace("{question_count}",str(count))
        # Try LLM first
        if self._llm:
            try:
                data = self._llm.extract_structured(prompt,temperature=0.2)
                if isinstance(data,list):
                    for item in data:
                        qt = item.get("question_type","")
                        if qt in QUESTION_TYPES:
                            q = ExamQuestion(question_type=qt,question_text=item.get("question_text",""),options=json.dumps(item.get("options",{}),ensure_ascii=False) if item.get("options") else None,correct_answer=item.get("correct_answer",""),explanation=item.get("explanation",""),system=system,chapter=item.get("chapter",""),difficulty=item.get("difficulty","中"))
                            session.add(q); result.total += 1
                    session.commit()
                    result.success = True
                    result.processing_time_ms = (time.time()-start)*1000
                    return result
            except:
                pass
        # Fallback: template generation
        questions = self._generate_template(existing, system, count)
        for q in questions:
            session.add(ExamQuestion(question_type=q.question_type,question_text=q.question_text,options=json.dumps(q.options,ensure_ascii=False) if q.options else None,correct_answer=q.correct_answer,explanation=q.explanation,system=system,difficulty=q.difficulty))
        result.total = len(questions)
        session.commit()
        result.success = True
        result.processing_time_ms = (time.time()-start)*1000
        return result
    def _generate_template(self, diseases, system, count) -> list[QuestionData]:
        """智能生成选择题，正确选项用疾病知识，干扰项用同系统其他疾病的相同字段"""
        import random
        questions = []
        fields = [
            ("definition", "的典型定义是？"),
            ("ct_findings", "的典型CT表现是？"),
            ("mri_findings", "的典型MRI表现是？"),
            ("xray_findings", "的典型X线表现是？"),
            ("pathology", "的病理机制是？"),
            ("high_freq_points", "的高频考点是？"),
        ]
        # 收集所有疾病的知识字段值
        fv = {f[0]: {} for f in fields}
        for d in diseases:
            for field, _ in fields:
                val = getattr(d, field, "") or ""
                if val and val not in ("无", "文本未提及", ""):
                    clean = val.replace("\n", " ").strip()
                    if len(clean) > 70:
                        cut = clean[:70].rfind("。")
                        if cut > 15:
                            clean = clean[:cut+1]
                        else:
                            clean = clean[:70] + "..."
                    fv[field][d.name] = clean

        # 为每个疾病生成单选题，干扰项来自其他疾病
        for d in diseases:
            for field, suffix in fields:
                correct = fv[field].get(d.name)
                if not correct or len(correct) < 5:
                    continue
                # 从同系统其他疾病取干扰项
                others = [v for n2, v in fv[field].items() if n2 != d.name and v != correct and len(v) >= 5]
                random.shuffle(others)
                if len(others) < 3:
                    continue
                # 构建四个选项并打乱顺序
                opts = [correct] + others[:3]
                random.shuffle(opts)
                labels = ["A", "B", "C", "D"]
                opt_dict = {labels[i]: opts[i] for i in range(4)}
                correct_idx = opts.index(correct)
                q = QuestionData(
                    question_type="单选题", difficulty="中",
                    question_text=d.name + suffix,
                    options=opt_dict,
                    correct_answer=labels[correct_idx],
                    explanation=d.name + "：" + correct,
                )
                questions.append(q)
                if len(questions) >= count:
                    random.shuffle(questions)
                    # 重建索引并返回
                    result = questions[:count]
                    print("Smart generated", len(result), "questions")
                    return result

        # 补充传统模板题
        if len(questions) < count:
            for d in diseases:
                q = QuestionData(question_type="单选题", difficulty="中")
                q.question_text = d.name + "的典型CT表现是？"
                q.options = {"A":"分叶状肿块","B":"片状模糊影","C":"空洞形成","D":"钙化灶"}
                q.correct_answer = "A"
                q.explanation = d.name + "典型CT表现为分叶状肿块。"
                questions.append(q)
                if len(questions) >= count:
                    break

        random.shuffle(questions)
        return questions[:count]
    @staticmethod
    def get_mock_questions(system: str, count: int = 50) -> list[QuestionData]:
        mock = {
            "呼吸系统": [
                ("单选题","肺癌的典型CT表现是？","分叶状肿块，边缘毛刺征","A"),
                ("单选题","肺结核的好发部位是？","上叶尖后段和下叶背段","B"),
                ("单选题","大叶性肺炎的典型X线表现是？","肺叶实变伴空气支气管征","C"),
                ("多选题","肺癌的影像征象包括？","分叶征、毛刺征、胸膜凹陷征","ABC"),
                ("多选题","肺结核的X线表现包括？","渗出、增殖、纤维化、钙化","ABCD"),
                ("简答题","简述周围型肺癌的CT特征。","周围型肺癌CT表现为分叶状肿块、毛刺征、胸膜凹陷征。"),
                ("病例分析题","患者65岁男性，咳嗽咳痰2月，CT示右上肺分叶状肿块伴毛刺征，最可能的诊断及鉴别诊断？","最可能诊断为周围型肺癌，需与肺结核球、肺炎性假瘤鉴别。"),
                ("影像描述题","请描述肺癌的影像特征。","肺癌CT表现：分叶状肿块，毛刺征，胸膜凹陷征，增强不均匀强化。"),
                ("单选题","中央型肺癌最常见的病理类型是？","鳞癌","D"),
                ("单选题","周围型肺癌最常见的病理类型是？","腺癌","E"),
            ] * 10,
            "神经系统": [
                ("单选题","急性脑梗死最佳影像检查方法是？","MRI DWI序列","A"),
                ("单选题","脑梗死超急性期CT表现是？","多无阳性发现","B"),
                ("多选题","脑梗死的MRI表现包括？","DWI高信号、ADC低信号、T2高信号","ABC"),
                ("多选题","需要与脑梗死鉴别的疾病？","脑出血、脑肿瘤、脑炎","ABC"),
                ("简答题","简述脑梗死的MRI分期表现。","超急性期DWI高信号ADC低，急性期T2高信号，慢性期软化灶。"),
                ("病例分析题","患者突发右侧肢体无力2小时，DWI示左侧基底节高信号，ADC低信号，诊断及治疗？","急性脑梗死，需溶栓治疗。"),
                ("影像描述题","描述急性脑梗死的MRI特征。","DWI高信号、ADC低信号、T1WI低信号、T2WI/FLAIR高信号。"),
            ] * 14,
        }
        qs = []
        for item in mock.get(system, mock["呼吸系统"])[:count]:
            q = QuestionData(question_type=item[0],question_text=item[1],correct_answer=item[2],difficulty="中")
            if len(item) > 3: q.options = {"A":"选项A","B":"选项B","C":"选项C","D":"选项D"}
            qs.append(q)
        return qs[:count]
    @staticmethod
    def load_mock_to_db(session, system: str, count: int = 50):
        qs = QuestionGenerator.get_mock_questions(system, count)
        for q in qs:
            session.add(ExamQuestion(question_type=q.question_type,question_text=q.question_text,options=json.dumps(q.options,ensure_ascii=False) if q.options else None,correct_answer=q.correct_answer,system=system))
        session.commit()
        return len(qs)

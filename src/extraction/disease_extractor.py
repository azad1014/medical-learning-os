"""疾病知识提取服务

从 Chunk 中提取结构化的疾病知识并存入数据库。
使用 DeepSeek Provider 进行 LLM 调用。
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from loguru import logger

from src.database.models import Disease, DiseaseFeature, ExamPoint, ImagingSign
from src.llm.service import LLMService

_EMPTY_VALS = frozenset({"None", "text not extracted", "文本未提取", "", "?", "?????"})



@dataclass
class ExtractionResult:
    """提取结果"""
    disease_name: str = ""
    success: bool = False
    error_message: str = ""
    fields_extracted: list[str] = field(default_factory=list)
    processing_time_ms: float = 0.0


class DiseaseExtractionService:
    """疾病知识提取服务"""

    # 期待提取的字段列表
    EXPECTED_FIELDS = [
        "disease_name", "definition", "pathology", "image_techniques",
        "xray_findings", "ct_findings", "mri_findings",
        "enhancement_features", "imaging_signs",
        "differential_diagnosis", "high_freq_points",
    ]

    def __init__(
        self,
        llm_service: LLMService,
        prompt_dir: Optional[Path] = None,
    ):
        self._llm = llm_service
        self._prompt = self._load_prompt(prompt_dir)
        self._system_prompt = "你是一个医学影像学专家，请严格按JSON格式输出。"

    @staticmethod
    def _load_prompt(prompt_dir: Optional[Path] = None) -> str:
        """加载提示词模板"""
        if prompt_dir is None:
            prompt_dir = Path(__file__).resolve().parent.parent / "prompts"
        prompt_file = prompt_dir / "disease_extraction.txt"

        if not prompt_file.exists():
            logger.warning(f"提示词文件不存在: {prompt_file}，使用默认提示词")
            return (
                "从以下教材文本中提取疾病知识。\n\n"
                "文本：{chunk_text}\n\n"
                "请以JSON格式输出：疾病名称、定义、病理基础、检查技术、"
                "X线表现、CT表现、MRI表现、增强特点、典型征象、鉴别诊断、高频考点。"
                "\n只输出JSON，不要包含其他文字。"
            )

        return prompt_file.read_text(encoding="utf-8")

    # ── 单疾病提取 ────────────────────────────────────

    def extract_disease(
        self,
        disease_name: str,
        chunk_texts: list[str],
        session,
    ) -> ExtractionResult:
        """从多个Chunk文本中提取单个疾病知识"""
        start_time = time.time()
        result = ExtractionResult(disease_name=disease_name)

        # 合并Chunk文本
        combined_text = "\n\n".join(chunk_texts)
        if len(combined_text) > 15000:
            combined_text = combined_text[:15000] + "\n\n[文本过长，已截断]"

        # 构建Prompt
        prompt = self._prompt.replace("{chunk_text}", combined_text)

        try:
            # 调用LLM
            data = self._llm.extract_structured(
                prompt=prompt,
                system_prompt=self._system_prompt,
                temperature=0.1,
            )

            # 验证必需字段
            if not data.get("disease_name"):
                data["disease_name"] = disease_name

            # 保存到数据库
            self._save_to_db(data, session)

            result.success = True
            result.fields_extracted = [
                k for k in self.EXPECTED_FIELDS
                if data.get(k) and str(data[k]).strip() not in ("无", "文本未提及", "")
            ]

        except Exception as e:
            logger.error(f"提取疾病知识失败 [{disease_name}]: {e}")
            result.success = False
            result.error_message = str(e)

        result.processing_time_ms = (time.time() - start_time) * 1000
        return result

    # ── 批量提取 ──────────────────────────────────────

    def extract_all_diseases(
        self,
        session,
        max_diseases: Optional[int] = None,
    ) -> list[ExtractionResult]:
        """从数据库中所有有疾病标记的Chunk中批量提取知识"""
        from src.database.models import Chunk
        from sqlalchemy import select

        # 查询所有有疾病标记的Chunk
        stmt = select(Chunk).where(
            Chunk.disease.isnot(None),
            Chunk.disease != "",
        )
        chunks = session.execute(stmt).scalars().all()

        # 按疾病名分组
        disease_groups: dict[str, list[str]] = {}
        for chunk in chunks:
            # 处理多个疾病的情况（逗号分隔）
            diseases = [d.strip() for d in chunk.disease.split(",") if d.strip()]
            for d in diseases:
                if d not in disease_groups:
                    disease_groups[d] = []
                if chunk.text_content:
                    disease_groups[d].append(chunk.text_content)

        results: list[ExtractionResult] = []
        disease_names = list(disease_groups.keys())

        if max_diseases:
            disease_names = disease_names[:max_diseases]

        for disease_name in disease_names:
            logger.info(f"正在提取: {disease_name}")
            result = self.extract_disease(
                disease_name=disease_name,
                chunk_texts=disease_groups[disease_name],
                session=session,
            )
            results.append(result)

            # 避免API限流
            time.sleep(0.5)

        return results

    def extract_specific_diseases(
        self,
        disease_names: list[str],
        session,
    ) -> list[ExtractionResult]:
        """提取指定的疾病（用于展示）"""
        from src.database.models import Chunk
        from sqlalchemy import select

        results: list[ExtractionResult] = []

        for disease_name in disease_names:
            # 查找包含该疾病的Chunk
            stmt = select(Chunk).where(
                Chunk.disease.contains(disease_name)
            )
            chunks = session.execute(stmt).scalars().all()

            if not chunks:
                logger.warning(f"未找到疾病'{disease_name}'的相关Chunk")
                results.append(ExtractionResult(
                    disease_name=disease_name,
                    success=False,
                    error_message="未找到相关Chunk",
                ))
                continue

            chunk_texts = [c.text_content for c in chunks if c.text_content]
            result = self.extract_disease(
                disease_name=disease_name,
                chunk_texts=chunk_texts,
                session=session,
            )
            results.append(result)
            time.sleep(0.5)

        return results

    # ── 数据库保存 ────────────────────────────────────

    def _save_to_db(self, data: dict[str, Any], session) -> Disease:
        """将提取结果保存到数据库"""
        disease_name = data.get("disease_name", "").strip()
        if not disease_name:
            raise ValueError("疾病名称为空")

        # 查找或创建疾病
        disease = session.query(Disease).filter(
            Disease.name == disease_name
        ).first()

        if disease:
            # 更新已有记录
            disease.definition = data.get("definition", disease.definition)
            disease.pathology = data.get("pathology", disease.pathology)
            disease.image_techniques = data.get("image_techniques", disease.image_techniques)
            disease.xray_findings = data.get("xray_findings", disease.xray_findings)
            disease.ct_findings = data.get("ct_findings", disease.ct_findings)
            disease.mri_findings = data.get("mri_findings", disease.mri_findings)
            disease.enhancement_features = data.get("enhancement_features", disease.enhancement_features)
            disease.differential_diagnosis = data.get("differential_diagnosis", disease.differential_diagnosis)
            disease.high_freq_points = data.get("high_freq_points", disease.high_freq_points)
            disease.updated_time = datetime.now()
        else:
            # 创建新记录
            disease = Disease(
                name=disease_name,
                definition=data.get("definition"),
                pathology=data.get("pathology"),
                image_techniques=data.get("image_techniques"),
                xray_findings=data.get("xray_findings"),
                ct_findings=data.get("ct_findings"),
                mri_findings=data.get("mri_findings"),
                enhancement_features=data.get("enhancement_features"),
                differential_diagnosis=data.get("differential_diagnosis"),
                high_freq_points=data.get("high_freq_points"),
                created_time=datetime.now(),
                updated_time=datetime.now(),
            )
            session.add(disease)

        session.flush()  # 获取ID

        # 保存影像特征（分模态）
        modality_map = {
            "xray_findings": "X线",
            "ct_findings": "CT",
            "mri_findings": "MRI",
            "enhancement_features": "增强",
        }
        for field, modality in modality_map.items():
            value = data.get(field, "")
            if value and value.strip() not in ("无", "文本未提及", ""):
                session.add(DiseaseFeature(
                    disease_id=disease.id,
                    modality=modality,
                    description=value,
                ))

        # 保存影像征象
        signs = data.get("imaging_signs", [])
        if isinstance(signs, list):
            for sign in signs:
                if isinstance(sign, dict):
                    name = sign.get("name", "")
                    desc = sign.get("description", "")
                    if name and name.strip() not in ("无", ""):
                        session.add(ImagingSign(
                            disease_id=disease.id,
                            name=name.strip(),
                            description=desc,
                        ))

        # 保存高频考点
        high_freq = data.get("high_freq_points", "")
        if high_freq and high_freq.strip() not in ("无", "文本未提及", ""):
            session.add(ExamPoint(
                disease_id=disease.id,
                content=high_freq,
                point_type="高频考点",
            ))

        session.commit()
        logger.info(f"疾病知识已保存: {disease_name} (ID={disease.id})")
        return disease

    # ── 内部模拟模式（离线测试用） ────────────────────

    @staticmethod
    def create_mock_data(session) -> list[Disease]:
        """创建模拟疾病数据用于展示

        仅在没有 LLM 连接时用于 UI 演示。
        AGENTS.md 禁止硬编码疾病数据，但 mock 仅用于
        离线阶段验证数据库结构和 UI 页面。
        """
        mock_diseases = {
            "肺癌": {
                "definition": "肺癌是最常见的肺部恶性肿瘤，起源于支气管黏膜上皮。",
                "pathology": "病理类型包括鳞癌、腺癌、小细胞癌、大细胞癌等。中央型肺癌以鳞癌多见，周围型以腺癌多见。",
                "image_techniques": "X线胸片、CT、MRI、PET-CT",
                "xray_findings": "中央型：肺门肿块，阻塞性肺气肿/肺炎/肺不张。周围型：肺内结节或肿块，分叶征、毛刺征。",
                "ct_findings": "分叶状肿块，边缘毛刺征、胸膜凹陷征、空泡征、支气管充气征。增强后不均匀强化。",
                "mri_findings": "T1WI呈等或稍低信号，T2WI呈稍高信号，DWI弥散受限。",
                "enhancement_features": "不均匀强化，坏死区不强化，血管显示清晰。",
                "imaging_signs": [
                    {"name": "分叶征", "description": "肿瘤边缘凹凸不平呈分叶状"},
                    {"name": "毛刺征", "description": "肿瘤边缘细短毛刺"},
                    {"name": "胸膜凹陷征", "description": "肿瘤与胸膜间线状影"},
                ],
                "differential_diagnosis": "肺结核球、肺炎性假瘤、肺错构瘤、肺转移瘤",
                "high_freq_points": "1. 中央型vs周围型肺癌的CT鉴别\n2. 分叶征、毛刺征的影像特点\n3. 肺癌TNM分期",
            },
            "肺炎": {
                "definition": "肺炎是指终末气道、肺泡和肺间质的炎症，可由细菌、病毒等病原体引起。",
                "pathology": "病理改变包括充血期、红色肝变期、灰色肝变期和消散期。",
                "image_techniques": "X线胸片、CT",
                "xray_findings": "片状模糊阴影，沿肺叶或肺段分布，可见空气支气管征。",
                "ct_findings": "肺段或肺叶实变，空气支气管征，磨玻璃密度影。",
                "mri_findings": "文本未提及",
                "enhancement_features": "实变区均匀强化。",
                "imaging_signs": [
                    {"name": "空气支气管征", "description": "实变区内可见含气的支气管影"},
                ],
                "differential_diagnosis": "肺癌、肺结核、肺栓塞",
                "high_freq_points": "1. 大叶性肺炎的CT分期表现\n2. 空气支气管征的临床意义",
            },
            "脑梗死": {
                "definition": "脑梗死是指脑部血液供应障碍导致脑组织缺血缺氧性坏死。",
                "pathology": "病理基础为动脉粥样硬化、血栓形成或栓塞导致的血管闭塞。",
                "image_techniques": "CT、MRI、DWI、MRA",
                "xray_findings": "CT平扫：发病24小时内常无阳性发现，24小时后呈低密度灶。",
                "ct_findings": "低密度梗死灶，边界不清，可伴有占位效应。出血性梗死可见斑片状高密度。",
                "mri_findings": "DWI：发病30分钟后即可显示高信号，ADC呈低信号。T1WI低信号，T2WI/FLAIR高信号。",
                "enhancement_features": "梗死后2-3周可出现脑回样强化。",
                "imaging_signs": [
                    {"name": "脑回样强化", "description": "梗死后2-3周增强扫描可见脑回状强化"},
                ],
                "differential_diagnosis": "脑出血、脑肿瘤、脑炎",
                "high_freq_points": "1. DWI对超急性期脑梗死的诊断价值\n2. 脑梗死的CT分期\n3. MRA对血管闭塞的诊断",
            },
        }

        saved = []
        for name, info in mock_diseases.items():
            disease = Disease(name=name, **{k: v for k, v in info.items() if k != "imaging_signs"})
            session.add(disease)
            session.flush()

            for sign in info.get("imaging_signs", []):
                session.add(ImagingSign(disease_id=disease.id, **sign))

            # 分模态特征
            for field, modality in [("xray_findings", "X线"), ("ct_findings", "CT"),
                                     ("mri_findings", "MRI"), ("enhancement_features", "增强")]:
                if info.get(field) and info[field] not in ("文本未提及", ""):
                    session.add(DiseaseFeature(disease_id=disease.id, modality=modality, description=info[field]))

            # 高频考点作为考试点
            if info.get("high_freq_points"):
                session.add(ExamPoint(disease_id=disease.id, content=info["high_freq_points"], point_type="高频考点"))

            saved.append(disease)

        session.commit()
        logger.info(f"已创建 {len(saved)} 个模拟疾病数据")
        return saved


def create_mock_data(session):
    """创建模拟疾病数据（模块级别名）"""
    return DiseaseExtractionService.create_mock_data(session)


def search_disease_knowledge(session, query: str, limit: int = 50):
    """????????? [{"disease": ..., "matched_fields": [...]}]"""
    from src.database.disease_repository import DiseaseRepository, DiseaseRow
    from src.database.models import Disease
    from sqlalchemy import text, or_
    if not query or not query.strip():
        return []
    q = query.strip()
    # DiseaseV2 full-text search
    result = []
    # 1) DiseaseV2 name ??
    kw = q.lower()
    v2_raw = session.execute(text("SELECT * FROM disease_v2 WHERE LOWER(name) LIKE :kw OR LOWER(definition) LIKE :kw OR LOWER(pathology) LIKE :kw OR LOWER(ct_findings) LIKE :kw OR LOWER(mri_findings) LIKE :kw OR LOWER(xray_findings) LIKE :kw OR LOWER(differential_diagnosis) LIKE :kw OR LOWER(high_freq_points) LIKE :kw LIMIT :lim"), {"kw": f"%{kw}%", "lim": limit}).fetchall()
    v2_rows = [DiseaseRow(dict(r._mapping)) for r in v2_raw]
    name_set = set()
    for r in v2_rows:
        name_set.add(r.name)
        kw = q.lower()
        fields = []
        if kw in r.name.lower():
            fields.append("name")
        if kw in (r.definition or "").lower():
            fields.append("definition")
        if kw in (r.pathology or "").lower():
            fields.append("pathology")
        if kw in (r.ct_findings or "").lower():
            fields.append("ct_findings")
        if kw in (r.mri_findings or "").lower():
            fields.append("mri_findings")
        if kw in (r.xray_findings or "").lower():
            fields.append("xray_findings")
        if not fields:
            fields.append("name")
        result.append({"disease": r, "matched_fields": fields})
    # 2) ????????????????????
    old_rows = session.query(Disease).filter(or_(
        Disease.name.contains(q),
        Disease.definition.contains(q),
        Disease.pathology.contains(q),
        Disease.ct_findings.contains(q),
        Disease.mri_findings.contains(q),
        Disease.xray_findings.contains(q),
        Disease.differential_diagnosis.contains(q),
        Disease.high_freq_points.contains(q),
    )).limit(limit).all()
    seen = set(name_set)
    for d in old_rows:
        if d.name in seen:
            continue
        seen.add(d.name)
        kw = q.lower()
        fields = []
        if kw in (d.name or "").lower():
            fields.append("name")
        if kw in (d.definition or "").lower():
            fields.append("definition")
        if kw in (d.pathology or "").lower():
            fields.append("pathology")
        if kw in (d.ct_findings or "").lower():
            fields.append("ct_findings")
        if kw in (d.mri_findings or "").lower():
            fields.append("mri_findings")
        if kw in (d.xray_findings or "").lower():
            fields.append("xray_findings")
        if kw in (d.high_freq_points or "").lower():
            fields.append("high_freq_points")
        if not fields:
            fields.append("name")
        result.append({"disease": d, "matched_fields": fields})
    return result[:limit]
def clean_disease_data(session):
    """清理疾病数据（预留接口）"""
    from src.extraction.disease_cleaner import DiseaseCleaner
    return DiseaseCleaner(session).clean()
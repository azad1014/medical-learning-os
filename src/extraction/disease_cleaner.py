"""疾病清洗服务（V2.1）

对 Disease 表进行质量检查、噪声标记、信息补充。
只标记，不删除。保留所有历史数据。
"""

from __future__ import annotations

import json
import re
from collections import Counter
from datetime import datetime
from typing import Any, Optional

from loguru import logger
from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

from src.database.models import Disease, Chunk, ChunkDisease, DiseaseFeature, ImagingSign, ExamPoint


# ── 噪声检测规则（与 disease_extractor.py 兼容） ──

_DISEASE_SUFFIXES = frozenset({
    "症", "病", "瘤", "癌", "肿", "炎", "伤", "折",
    "征", "变", "死", "血", "窄", "塞", "梗", "疡",
    "孔", "水", "连", "疝", "瘫", "痹",
    "综合征", "畸形", "硬化", "扩张", "栓塞", "梗死",
    "出血", "溃疡", "穿孔", "坏死", "积水", "粘连",
    "骨折", "狭窄", "变性",
    "结核", "结石", "梗阻", "积液", "水肿",
})

_NOISE_WORD_STARTS = frozenset({
    "和", "的", "因", "即", "为", "属于", "如", "或",
    "是", "可", "其", "此", "该", "各", "而", "有",
    "都", "只", "但", "与", "及",
})

_NOISE_EXACT = frozenset({
    "文本未提及", "体征", "主要征", "中心点征", "上肿", "或肿",
    "实性肿", "恶性肿", "良性肿", "软组织肿", "细胞性肿",
    "上表现为肿", "不同类型的副肿", "不均匀的实性肿",
    "不清的结节或肿", "不规则软组织肿", "下层的炎性水肿",
    "不作为骨折", "一旦发生肺栓塞", "一组临床综合征",
    "一般在高级别肿", "上常称为肝癌", "上所见的分房征",
    "上纵隔椭圆形肿", "下腔静脉发生瘤", "且末端既无结石",
    "仅作为尿路结石", "低信号是其特征", "代谢和分子特征",
    "为滑膜型关节结核", "其内可合并结石", "其应用指征",
    "其表现缺乏特征", "具有上述征", "具有影像学特征",
    "具有一定特征", "具有特征", "亦具有一定特征", "亦具有特征",
    "依椎体结核", "例如胆囊结石", "例如判断肠梗阻",
    "例如应用恶性肿", "例如肾上腺腺瘤", "停低通气综合征",
    "免疫缺陷综合征", "号表现缺乏特征", "现具有一定特征",
    "线表现具有特征", "与临床症状体征", "为结核",
    "为胸内淋巴结结核", "下用导丝开通狭窄", "不张的肺门区肿",
    "一些先天发育畸形", "凹陷征", "双弧征", "充盈缺损征",
    "可代表", "提示诊断", "具有上述征",
    "间接征",  # 前 30 频率中出现的高频噪声
    "特征", "的肿", "最常见的恶性肿", "再狭窄",
    "管腔狭窄", "现代偿性肺气肿", "局限性纤维性肿",
    "乳腺恶性肿", "纵隔原发肿", "腺神经内分泌肿",
    "肺动脉血栓栓塞", "部分性脾动脉栓塞", "急性出血",
})

# 学科关键词映射
_DISCIPLINE_KEYWORDS = {
    "影像学": ["影像", "X线", "CT", "MRI", "超声", "放射", "核医学"],
    "病理学": ["病理", "组织", "细胞", "活检", "HE染色"],
    "诊断学": ["体征", "症状", "诊断", "鉴别"],
    "内科学": ["内科", "呼吸", "消化", "心血管", "肾"],
    "外科学": ["外科", "手术", "切除", "术"],
    "妇产科学": ["妇科", "产科", "子宫", "卵巢", "妊娠"],
    "儿科学": ["儿科", "小儿", "儿童", "新生儿"],
}

# 系统关键词映射（与 chunking/detectors.py 一致）
_SYSTEM_KEYWORDS = {
    "呼吸系统": ["呼吸", "肺", "气管", "支气管", "胸膜"],
    "循环系统": ["心脏", "血管", "动脉", "静脉", "循环", "心"],
    "消化系统": ["食管", "胃", "肠", "肝", "胆", "胰", "消化"],
    "泌尿系统": ["肾", "输尿管", "膀胱", "尿道", "泌尿"],
    "生殖系统": ["子宫", "卵巢", "前列腺", "睾丸", "生殖"],
    "神经系统": ["脑", "脊髓", "神经", "颅"],
    "内分泌系统": ["甲状腺", "肾上腺", "垂体", "内分泌"],
    "运动系统": ["骨", "关节", "肌肉", "骨骼"],
    "血液系统": ["血液", "淋巴", "骨髓", "脾"],
    "心血管系统": ["心", "血管", "动脉"],
}

# 常见器官关键词
_ORGAN_KEYWORDS = {
    "肺": ["肺", "支气管"],
    "心脏": ["心", "心肌", "冠脉"],
    "肝": ["肝", "肝脏"],
    "胆": ["胆", "胆囊"],
    "胰腺": ["胰", "胰腺"],
    "肾": ["肾", "肾脏"],
    "胃": ["胃"],
    "肠": ["肠", "结肠", "小肠"],
    "脑": ["脑", "大脑", "小脑"],
    "子宫": ["子宫"],
    "卵巢": ["卵巢"],
    "前列腺": ["前列腺"],
    "甲状腺": ["甲状腺"],
    "乳腺": ["乳腺"],
    "骨": ["骨", "骨折"],
    "关节": ["关节"],
    "脾": ["脾"],
    "膀胱": ["膀胱"],
    "食管": ["食管"],
    "淋巴结": ["淋巴结"],
}


class DiseaseCleaner:
    """疾病清洗服务
    
    职责：
    1. 自动迁移：为 Disease 表新增 V2.1 字段
    2. 规则分析：基于三层规则标记噪声条目
    3. 信息补充：从 chunk 关联推导 discipline / system / organ
    4. 报告生成：输出清洗统计报告
    
    原则：
    - 只标记，不删除
    - 增量操作，不影响现有数据
    """
    
    def __init__(self, session: Session):
        self.session = session
    
    # ── 数据库迁移 ──────────────────────────────────
    
    def migrate_schema(self):
        """为 diseases 表添加 V2.1 新字段（幂等，可重复运行）"""
        engine = self.session.get_bind()
        inspector = inspect(engine)
        existing = {col["name"] for col in inspector.get_columns("diseases")}
        
        new_columns = {
            "is_noise": "BOOLEAN DEFAULT 0",
            "clean_status": "VARCHAR(20) DEFAULT 'pending'",
            "clean_notes": "TEXT",
            "discipline": "VARCHAR(100)",
            "system_name": "VARCHAR(200)",
            "organ_name": "VARCHAR(200)",
            "cleaned_at": "DATETIME",
        }
        
        added = 0
        for col_name, col_def in new_columns.items():
            if col_name not in existing:
                self.session.execute(text(
                    f"ALTER TABLE diseases ADD COLUMN {col_name} {col_def}"
                ))
                added += 1
                logger.info(f"新增字段 diseases.{col_name}")
        
        if added:
            self.session.commit()
            logger.info(f"数据库迁移完成：新增 {added} 个字段")
        else:
            logger.info("所有字段已存在，无需迁移")
    
    # ── 疾病分析 ─────────────────────────────────────
    
    def analyze_disease(self, disease: Disease) -> dict:
        """分析单条疾病记录
        
        Returns:
            dict with keys: is_noise, reason, confidence
        """
        name = disease.name.strip()
        if not name:
            return {"is_noise": True, "reason": "空名称", "confidence": 1.0}
        
        # L1: 精确噪声名匹配
        if name in _NOISE_EXACT:
            return {"is_noise": True, "reason": f"精确噪声列表匹配", "confidence": 0.95}
        
        # L2: 噪声前缀匹配
        if any(name.startswith(p) for p in _NOISE_WORD_STARTS):
            return {"is_noise": True, "reason": f"噪声前缀匹配: {name[0]}", "confidence": 0.85}
        
        # L3a: 无有效疾病后缀
        has_suffix = any(name.endswith(s) for s in _DISEASE_SUFFIXES)
        if not has_suffix:
            return {"is_noise": True, "reason": "无有效疾病后缀", "confidence": 0.75}
        
        # L3b: 过短（不含有效后缀的正常疾病名至少2字）
        if len(name) <= 1:
            return {"is_noise": True, "reason": "名称过短", "confidence": 0.90}
        
        # L3c: 包含明显非疾病模式（全英文、纯数字等）
        if re.match(r'^[a-zA-Z0-9\s\-\.]+$', name):
            return {"is_noise": True, "reason": "全英文/数字名称", "confidence": 0.70}
        
        # L3d: 以"的"或"为"开头（常见噪声模式）
        if name.startswith("的") or name.startswith("为"):
            return {"is_noise": True, "reason": "以'的/为'开头", "confidence": 0.80}
        
        # 通过所有检查
        return {"is_noise": False, "reason": "通过规则检查", "confidence": 0.60}
    
    def analyze_all(self) -> list[dict]:
        """分析所有疾病记录
        
        Returns:
            list of analysis results
        """
        diseases = self.session.query(Disease).order_by(Disease.id).all()
        results = []
        
        for d in diseases:
            analysis = self.analyze_disease(d)
            analysis["disease_id"] = d.id
            analysis["disease_name"] = d.name
            
            # Count associated chunks
            chunk_count = self.session.query(ChunkDisease).filter(
                ChunkDisease.disease_id == d.id
            ).count()
            analysis["chunk_count"] = chunk_count
            
            results.append(analysis)
        
        return results
    
    # ── 信息补充 ─────────────────────────────────────
    
    def infer_discipline(self, disease: Disease) -> str:
        """从疾病名称和定义推导学科归属"""
        search_text = f"{disease.name} {disease.definition or ''} {disease.pathology or ''}"
        
        # 从关联 chunk 的 chapter 字段补充
        chunk_ids = [
            r[0] for r in self.session.query(ChunkDisease.chunk_id)
            .filter(ChunkDisease.disease_id == disease.id)
            .all()
        ]
        if chunk_ids:
            chunks = self.session.query(Chunk).filter(Chunk.id.in_(chunk_ids)).all()
            for c in chunks:
                if c.chapter:
                    search_text += f" {c.chapter}"
                if c.system:
                    search_text += f" {c.system}"
        
        for discipline, keywords in _DISCIPLINE_KEYWORDS.items():
            for kw in keywords:
                if kw in search_text:
                    return discipline
        
        return ""
    
    def infer_system_name(self, disease: Disease) -> str:
        """从疾病名称和关联 chunk 推导系统名称"""
        search_text = disease.name

        # 优先从关联 chunk 的 system 字段获取
        chunk_ids = [
            r[0] for r in self.session.query(ChunkDisease.chunk_id)
            .filter(ChunkDisease.disease_id == disease.id)
            .all()
        ]
        if chunk_ids:
            chunks = self.session.query(Chunk).filter(Chunk.id.in_(chunk_ids)).all()
            for c in chunks:
                if c.system:
                    return c.system
                if c.chapter:
                    # 尝试从 chapter 标题直接匹配系统
                    for system, keywords in _SYSTEM_KEYWORDS.items():
                        if any(kw in c.chapter for kw in keywords):
                            return system
                    search_text += f" {c.chapter}"

        # 从疾病名 + 关联文本反推
        if disease.definition:
            search_text += f" {disease.definition}"

        for system, keywords in _SYSTEM_KEYWORDS.items():
            for kw in keywords:
                if kw in search_text:
                    return system

        # 从疾病名中的器官关键词推断系统
        for organ, system in _ORGAN_TO_SYSTEM.items():
            if organ in disease.name:
                return system

        return ""

    def infer_organ_name(self, disease: Disease) -> str:
        """从疾病名称推导器官名称"""
        # 1. 优先从疾病名直接匹配
        for organ, keywords in _ORGAN_KEYWORDS.items():
            if any(kw in disease.name for kw in keywords):
                return organ

        # 2. 从关联 chunk 的 chapter 和 system 匹配
        chunk_ids = [
            r[0] for r in self.session.query(ChunkDisease.chunk_id)
            .filter(ChunkDisease.disease_id == disease.id)
            .all()
        ]
        if chunk_ids:
            chunks = self.session.query(Chunk).filter(Chunk.id.in_(chunk_ids)).all()
            for c in chunks:
                if c.chapter:
                    for organ, keywords in _ORGAN_KEYWORDS.items():
                        if any(kw in c.chapter for kw in keywords):
                            return organ

        # 3. 从疾病名+定义全文匹配
        search_text = disease.name
        if disease.definition:
            search_text += f" {disease.definition}"
        for organ, keywords in _ORGAN_KEYWORDS.items():
            if any(kw in search_text for kw in keywords):
                return organ

        return ""
    
    def enrich_disease(self, disease: Disease):
        """补充一条疾病记录的 discipline / system / organ"""
        if not disease.discipline:
            disease.discipline = self.infer_discipline(disease)
        if not disease.system_name:
            disease.system_name = self.infer_system_name(disease)
        if not disease.organ_name:
            disease.organ_name = self.infer_organ_name(disease)
    
    def enrich_all(self):
        """补充所有疾病记录的信息"""
        diseases = self.session.query(Disease).all()
        count = 0
        for d in diseases:
            self.enrich_disease(d)
            if d.discipline or d.system_name or d.organ_name:
                count += 1
        self.session.commit()
        logger.info(f"信息补充完成：{count}/{len(diseases)} 条疾病记录了新字段")
    
    # ── 清洗执行 ─────────────────────────────────────
    
    def clean(self) -> dict:
        """执行完整清洗流程
        
        1. 迁移 schema
        2. 分析所有疾病
        3. 标记噪声（只标记，不删除）
        4. 补充信息字段
        5. 提交事务
        
        Returns:
            dict with cleaning stats
        """
        self.migrate_schema()
        
        analyses = self.analyze_all()
        
        noise_count = 0
        clean_count = 0
        stats = {
            "total": len(analyses),
            "noise": 0,
            "clean": 0,
            "noise_list": [],
            "chunk_stats": Counter(),
        }
        
        for a in analyses:
            disease = self.session.query(Disease).get(a["disease_id"])
            if not disease:
                continue
            
            disease.is_noise = a["is_noise"]
            disease.clean_status = "noise" if a["is_noise"] else "clean"
            disease.clean_notes = json.dumps({
                "reason": a["reason"],
                "confidence": a["confidence"],
                "chunk_count": a["chunk_count"],
            }, ensure_ascii=False)
            disease.cleaned_at = datetime.now()
            
            # 补充信息字段（非噪声条目）
            if not a["is_noise"]:
                self.enrich_disease(disease)
            
            if a["is_noise"]:
                noise_count += 1
                stats["noise"] += 1
                stats["noise_list"].append({
                    "id": a["disease_id"],
                    "name": a["disease_name"],
                    "reason": a["reason"],
                    "chunks": a["chunk_count"],
                })
            else:
                clean_count += 1
                stats["clean"] += 1
            
            stats["chunk_stats"][a["chunk_count"]] += 1
        
        self.session.commit()
        
        stats["noise_count"] = noise_count
        stats["clean_count"] = clean_count
        stats["noise_rate"] = round(noise_count / len(analyses) * 100, 1) if analyses else 0
        
        logger.info(f"清洗完成: 总计{len(analyses)}条, "
                    f"噪声{noise_count}({stats['noise_rate']}%), "
                    f"清洁{clean_count}")
        
        return stats
    
    # ── 报告生成 ─────────────────────────────────────
    
    def generate_report(self, stats: dict) -> str:
        """生成清洗报告 Markdown"""
        lines = []
        lines.append("# 疾病清洗报告")
        lines.append(f"**生成时间：** {datetime.now().strftime('%Y-%m-%d %H:%M')}")
        lines.append("")
        
        # 总览
        lines.append("## 总览")
        lines.append(f"| 指标 | 数值 |")
        lines.append(f"|------|------|")
        lines.append(f"| 总疾病数 | {stats['total']} |")
        lines.append(f"| 标记为噪声 | {stats['noise']} ({stats['noise_rate']}%) |")
        lines.append(f"| 标记为清洁 | {stats['clean']} ({100 - stats['noise_rate']}%) |")
        lines.append("")
        
        # 噪声条目列表
        lines.append("## 噪声条目列表")
        lines.append(f"| Disease ID | 名称 | 判断理由 | 关联 Chunk |")
        lines.append(f"|-----------|------|---------|-----------|")
        for item in sorted(stats["noise_list"], key=lambda x: x["chunks"], reverse=True):
            lines.append(f"| {item['id']} | {item['name']} | {item['reason']} | {item['chunks']} |")
        lines.append("")
        
        # 关联 Chunk 统计
        lines.append("## 关联 Chunk 统计")
        lines.append(f"| 关联 Chunk 数 | 疾病数量 |")
        lines.append(f"|-------------|---------|")
        for count, freq in sorted(stats["chunk_stats"].items()):
            lines.append(f"| {count} | {freq} |")
        lines.append("")
        
        # 按学科统计
        lines.append("## 按学科分布")
        lines.append("（详见 UI 疾病知识库页面）")
        lines.append("")
        
        return "\n".join(lines)
_ORGAN_TO_SYSTEM = {
    "肺": "呼吸系统", "气管": "呼吸系统", "支气管": "呼吸系统", "胸膜": "呼吸系统",
    "纵隔": "呼吸系统", "胸": "呼吸系统",
    "心脏": "循环系统", "心": "循环系统", "血管": "循环系统", "动脉": "循环系统", "静脉": "循环系统",
    "肝": "消化系统", "胆": "消化系统", "胃": "消化系统", "肠": "消化系统",
    "食管": "消化系统", "胰腺": "消化系统", "胰": "消化系统", "脾": "消化系统",
    "肾": "泌尿系统", "膀胱": "泌尿系统", "输尿管": "泌尿系统",
    "子宫": "生殖系统", "卵巢": "生殖系统", "乳腺": "生殖系统", "前列腺": "生殖系统",
    "乳头": "生殖系统", "乳房": "生殖系统",
    "睾丸": "生殖系统", "阴道": "生殖系统",
    "脑": "神经系统", "脊髓": "神经系统", "神经": "神经系统", "颅": "神经系统",
    "骨": "运动系统", "关节": "运动系统", "脊柱": "运动系统", "肌肉": "运动系统",
    "甲状腺": "内分泌系统", "肾上腺": "内分泌系统", "垂体": "内分泌系统",
    "淋巴结": "免疫系统", "淋巴": "免疫系统",
}

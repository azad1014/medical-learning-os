"""V2.05B 实体识别管线

词典优先 → 规则补充 → AI验证 → 标准化

Modules:
- CandidateDiscovery: 从 Chunk 提取候选短语
- MedicalDictionaryMatcher: 71K 词典匹配（主力）
- RuleMatcher: 正则补充（仅词典未覆盖）
- AIValidator: LLM 验证（仅对候选）
- EntityNormalizer: 术语标准化
- EntityPipeline: 编排器
"""

from __future__ import annotations

import json
import re
from collections import Counter
from datetime import datetime
from typing import Any, Optional

from loguru import logger

from src.database.models import Chunk, Disease, MedicalConcept, ChunkDisease
from src.extraction.medical_entity_recognizer_v2 import MedicalEntityRecognizerV2

# ── 归一化规则（同 MedicalDictionaryBuilder） ──────────

_SYNONYM_MAP = {
    '肺部恶性肿瘤': '肺癌',
    '原发性肺癌': '肺癌',
    '继发性肺癌': '肺癌',
    '原发性肝癌': '肝癌',
    '肝转移癌': '肝癌',
    '继发性肝癌': '肝癌',
    '肝细胞癌': '肝癌',
    '肺转移癌': '肺癌',
    '乳腺浸润癌': '乳腺癌',
    '贲门癌': '胃癌',
    '胃窦癌': '胃癌',
    '结肠癌': '结直肠癌',
    '直肠癌': '结直肠癌',
    '肾细胞癌': '肾癌',
    'NSCLC': '非小细胞肺癌',
    'MRI': '磁共振成像',
    'CT': '计算机断层扫描',
    'CTA': 'CT血管成像',
    'MRA': '磁共振血管成像',
}


_SUBTYPE_PARENT_MAP = {
    '支气管肺癌': '肺癌',
    '肝细胞肝癌': '肝癌',
    '非小细胞肺癌': '肺癌',
    '小细胞肺癌': '肺癌',
    '肺鳞癌': '肺癌',
    '肺腺癌': '肺癌',
    '肺大细胞癌': '肺癌',
    '中央型肺癌': '肺癌',
    '周围型肺癌': '肺癌',
    '支气管源性肺癌': '肺癌',
    '乳腺导管癌': '乳腺癌',
    '乳腺小叶癌': '乳腺癌',
    '胃腺癌': '胃癌',
    '结直肠腺癌': '结直肠癌',
    '食管鳞癌': '食管癌',
    '食管腺癌': '食管癌',
    '前列腺腺癌': '前列腺癌',
    '甲状腺乳头状癌': '甲状腺癌',
    '甲状腺滤泡癌': '甲状腺癌',
    '肾透明细胞癌': '肾癌',
    '膀胱尿路上皮癌': '膀胱癌',
    '胰腺导管腺癌': '胰腺癌',
    '鼻咽鳞癌': '鼻咽癌',
    '导管癌': '乳腺癌',
    '浸润性导管癌': '乳腺癌',
    '小叶癌': '乳腺癌',
    '浸润性小叶癌': '乳腺癌',
    '髓样癌': '乳腺癌',
    '粘液癌': '乳腺癌',
    '移行细胞癌': '膀胱癌',
}

_REMOVE_PREFIXES = [
    "原发性", "继发性", "转移性", "良性", "恶性",
    "急性", "亚急性", "慢性", "浸润性", "侵袭性",
    "左", "右", "双侧", "单侧",
    "上", "下", "中",
    "上叶", "中叶", "下叶", "左上叶", "左下叶",
    "右上叶", "右下叶",
]

# 常用器官列表（用于亚型→母类推断）
_ORGANS = [
    "肺", "肝", "胃", "肾", "脾", "乳腺", "食管", "膀胱", "甲状腺",
    "胰腺", "前列腺", "鼻咽", "卵巢", "子宫", "宫颈", "结肠", "直肠",
    "纵隔", "胸腺", "肾上腺", "输尿管", "胆囊", "胆管", "小肠",
    "十二指肠", "阑尾", "肛管", "阴茎", "睾丸", "舌", "喉", "口腔",
    "腮腺", "颌", "胸壁", "腹膜", "精囊", "阴道", "尿道", "支气管",
]

# 肿瘤亚型后缀（按长度降序，长模式优先匹配）
_SUBTYPE_SUFFIXES = sorted([
    "鳞状细胞癌", "尿路上皮癌", "移行细胞癌", "透明细胞癌", "基底细胞癌",
    "导管腺癌", "粘液腺癌", "印戒细胞癌", "梭形细胞癌",
    "乳头状癌", "小细胞癌", "大细胞癌", "未分化癌",
    "滤泡癌", "导管癌", "小叶癌", "髓样癌", "粘液癌",
    "鳞癌", "腺癌", "类癌",
], key=len, reverse=True)

_TEXT_FIELDS = [
    "definition", "pathology", "image_techniques",
    "xray_findings", "ct_findings", "mri_findings",
    "enhancement_features", "differential_diagnosis", "high_freq_points",
]


# ====================================================================
# 1. CandidateDiscovery
# ====================================================================

class CandidateDiscovery:
    """从 Chunk 文本中提取候选医学实体短语"""
    
    @staticmethod
    def extract(chunks: list[Chunk]) -> list[dict]:
        """提取候选实体
        
        Returns:
            [{"text": str, "chunk_id": int, "source": str, "chapter": str}, ...]
        """
        candidates = []
        seen_phrases: set[str] = set()
        
        for chunk in chunks:
            text = chunk.text_content or ""
            if not text.strip():
                continue
            
            # 1. 从 chunk.disease 字段提取（已有正则检测结果）
            if chunk.disease:
                for name in chunk.disease.split(","):
                    name = name.strip()
                    if len(name) >= 2 and name not in seen_phrases:
                        seen_phrases.add(name)
                        candidates.append({
                            "text": name, "chunk_id": chunk.id,
                            "source": "chunk_disease", "chapter": chunk.chapter or "",
                        })
            
            # 2. 从正文提取可能的名词短语（通过标点/空格分隔）
            for sent in re.split(r"[，。；！？、\n]", text):
                sent = sent.strip()
                if not sent or len(sent) < 2:
                    continue
                # 找连续中文片段（医学实体通常为2-8字中文）
                for match in re.finditer(r"[\u4e00-\u9fff]{2,8}", sent):
                    phrase = match.group()
                    if phrase not in seen_phrases:
                        seen_phrases.add(phrase)
                        candidates.append({
                            "text": phrase, "chunk_id": chunk.id,
                            "source": "text_ngram", "chapter": chunk.chapter or "",
                        })
        
        return candidates
    
    @staticmethod
    def extract_titles(chunks: list[Chunk]) -> list[str]:
        """提取章节标题作为高优先级术语"""
        titles = set()
        for c in chunks:
            if c.chapter and len(c.chapter) >= 2:
                titles.add(c.chapter)
        return sorted(titles)


# ====================================================================
# 2. MedicalDictionaryMatcher
# ====================================================================

class MedicalDictionaryMatcher:
    """71K 词典匹配——主力识别器
    
    内部使用 MedicalEntityRecognizerV2 的 Trie 树，
    对匹配成功的术语直接确认类型，无需 AI。
    """
    
    def __init__(self, session):
        self._recognizer = MedicalEntityRecognizerV2(session)
        self._stats = {"matched": 0, "by_type": Counter(), "unmatched_phrases": []}
    
    @property
    def stats(self) -> dict:
        return dict(self._stats)
    
    def match_candidates(
        self,
        candidates: list[dict],
        types: Optional[list[str]] = None,
    ) -> tuple[list[dict], list[dict]]:
        """对候选进行词典匹配
        
        Returns:
            (matched_entities, unmatched_candidates)
        """
        matched = []
        unmatched = []
        
        for cand in candidates:
            text = cand["text"]
            entities = self._recognizer.recognize(text, types=types)
            
            if entities:
                for e in entities:
                    matched.append({
                        "name": e["normalized"],
                        "type": e["type"],
                        "confidence": e["confidence"],
                        "source": f"dictionary:{e['source']}",
                        "chunk_id": cand["chunk_id"],
                        "chapter": cand["chapter"],
                        "original_text": text,
                    })
                    self._stats["by_type"][e["type"]] += 1
                    self._stats["matched"] += 1
            else:
                unmatched.append(cand)
        
        return matched, unmatched
    
    def match_direct(self, text: str) -> list[dict]:
        """对单段文本做词典匹配"""
        return self._recognizer.recognize(text)


# ====================================================================
# 3. RuleMatcher
# ====================================================================

class RuleMatcher:
    """正则补充——已废弃（V2 词典作为唯一识别引擎）
    
    ！正则疾病识别已移除，该方法不再使用。
    MedicalEntityRecognizerV2 + MedicalConcept 71K 词典作为唯一来源。
    """
    
    def __init__(self):
        self._stats = {"found": 0}
    
    def find_novel_candidates(
        self,
        unmatched: list[dict],
        text: str = "",
    ) -> list[dict]:
        """已废弃：正则疾病识别已移除，返回空列表。
        
        V2 词典（MedicalEntityRecognizerV2）作为唯一疾病识别入口。
        """
        return []
        return candidates


# ====================================================================
# 4. AIValidator
# ====================================================================

class AIValidator:
    """AI 验证——仅验证 RuleMatcher 输出的候选
    
    批量调用 LLM，一次 prompt 验证多个候选。
    如无 LLM 可用，自动降级为低置信度规则匹配。
    """
    
    def __init__(self, llm_service=None):
        self._llm = llm_service
        self._stats = {"api_calls": 0, "validated": 0, "accepted": 0, "rejected": 0}
    
    @property
    def stats(self) -> dict:
        return dict(self._stats)
    
    def validate(self, candidates: list[dict]) -> list[dict]:
        """验证候选实体
        
        Returns:
            [{"text": str, "type": str, "is_valid": bool, "confidence": float, ...}]
        """
        if not candidates:
            return []
        
        if not self._llm:
            logger.info("AIValidator 无 LLM，使用规则降级")
            return self._fallback_validate(candidates)
        
        names = list(set(c["text"] for c in candidates))
        results = self._batch_validate(names)
        self._stats["api_calls"] += 1
        self._stats["validated"] += len(names)
        
        validated = []
        for r in results:
            if r.get("is_valid"):
                self._stats["accepted"] += 1
            else:
                self._stats["rejected"] += 1
            validated.append(r)
        
        return validated
    
    def _batch_validate(self, names: list[str]) -> list[dict]:
        """批量 LLM 验证"""
        prompt = (
            "判断以下每个术语是否为有效医学术语，并给出类型。\n\n"
            + "\n".join(f"{i+1}. {n}" for i, n in enumerate(names)) + "\n\n"
            "对每个术语输出JSON格式：\n"
            '{"text": "术语", "is_valid": true/false, "type": "disease/symptom/anatomy/modality/pathology/imaging_sign", "confidence": 0.0-1.0, "reason": "判断理由"}\n'
            "以JSON数组格式输出。"
        )
        try:
            response = self._llm.extract_structured(prompt=prompt, temperature=0.1)
            if isinstance(response, list):
                return response
            if isinstance(response, dict):
                return [response]
            logger.warning(f"AIValidator 返回格式异常: {type(response)}")
            return self._fallback_validate_names(names)
        except Exception as e:
            logger.warning(f"AIValidator 调用失败: {e}")
            return self._fallback_validate_names(names)
    
    @staticmethod
    def _fallback_validate(candidates: list[dict]) -> list[dict]:
        """无 LLM 时的降级验证——规则判断"""
        results = []
        for c in candidates:
            text = c["text"]
            is_valid = bool(re.search(r"[瘤癌炎症征变死出梗]", text))
            results.append({
                "text": text,
                "is_valid": is_valid,
                "type": "disease" if is_valid else "unknown",
                "confidence": 0.3 if is_valid else 0.1,
                "reason": "rule_fallback",
                "chunk_id": c.get("chunk_id", -1),
                "chapter": c.get("chapter", ""),
            })
        return results
    
    @staticmethod
    def _fallback_validate_names(names: list[str]) -> list[dict]:
        return [{"text": n, "is_valid": True, "type": "disease",
                  "confidence": 0.3, "reason": "llm_fallback"} for n in names]


# ====================================================================
# 5. EntityNormalizer
# ====================================================================

class EntityNormalizer:
    """术语标准化 —— MedicalConcept-backed Canonical Pipeline
    
    使用 MedicalConcept 表的 aliases + normalized_name 构建同义词映射。
    三级标准化：硬编码映射 → MedicalConcept 映射 → 前缀去除。
    类级别缓存，加载一次全局可用。
    """
    
    # 类级别缓存：alias → canonical
    _canonical_map: dict[str, str] = dict(_SYNONYM_MAP)
    _mc_norm_map: dict[str, str] = {}
    _mc_disease_names: set[str] = set()  # 预填硬编码映射
    _loaded: bool = False
    _load_attempted: bool = False
    
    @classmethod
    def load_synonym_map(cls, session):
        """从 MedicalConcept 表加载同义词映射
        
        1. name != normalized_name → name → normalized
        2. aliases 字段 → 每个 alias → normalized
        3. 硬编码映射覆盖
        4. 链式解析：若 canonical 也是别名，递归指向最终 canonical
        """
        if cls._loaded or cls._load_attempted:
            return
        cls._load_attempted = True
        
        try:
            concepts = session.query(MedicalConcept).all()
            if not concepts:
                logger.warning("[EntityNormalizer] MedicalConcept 表为空")
                return
            
            # Phase 0: MC disease name index
            disease_concepts = [c for c in concepts if c.type == "disease"]
            for c in disease_concepts:
                nm = c.name or ""
                if nm and len(nm) >= 2:
                    cls._mc_disease_names.add(nm)
            for c in disease_concepts:
                nm = c.name or ""
                nr = c.normalized_name or ""
                if not nr or nr == nm or len(nr) >= len(nm):
                    continue
                diff = nm[:len(nm)-len(nr)]
                if diff not in _REMOVE_PREFIXES:
                    continue
                exp = nm[len(diff):]
                result_ok = (
                    nr in cls._mc_disease_names
                    or any(nr.endswith(s) for s in ["?","?","?","?","?","?","?","?","?","?","?","?","?","?","?","?","?"])
                    or any(nr.startswith(o) for o in _ORGANS)
                )
                if result_ok and exp == nr:
                    cls._mc_norm_map[nm] = nr
            logger.info(f"[EntityNormalizer] MC index: {len(cls._mc_disease_names)} diseases, {len(cls._mc_norm_map)} norms")
            
            # 1. name → normalized
            for c in concepts:
                name = c.name or ""
                norm = c.normalized_name or name
                if name and name != norm:
                    cls._canonical_map[name] = norm
            
            # 2. aliases → normalized
            for c in concepts:
                norm = c.normalized_name or c.name or ""
                if c.aliases:
                    for alias in c.aliases.split(","):
                        alias = alias.strip()
                        if alias and alias != (c.name or ""):
                            cls._canonical_map[alias] = norm
            
            # 3. 硬编码映射覆盖
            for alias, canonical in _SYNONYM_MAP.items():
                cls._canonical_map[alias] = canonical
            
            # 4. 链式解析：A→B, B→C → A→C
            changed = True
            while changed:
                changed = False
                for alias, canonical in list(cls._canonical_map.items()):
                    if canonical in cls._canonical_map and cls._canonical_map[canonical] != canonical:
                        cls._canonical_map[alias] = cls._canonical_map[canonical]
                        changed = True
            
            # 5. 系统生成：器官+亚型→器官癌（840+ 映射）
            try:
                cls._build_comprehensive_map(session)
            except AttributeError:
                # _build_comprehensive_map is defined inside UnknownEntityPool;
                # call it explicitly with EntityNormalizer as cls
               UnknownEntityPool._build_comprehensive_map.__func__(cls, session)
            
            cls._loaded = True
            logger.info(
                f"[EntityNormalizer] 同义词映射加载完成: "
                f"{len(cls._canonical_map)} 条映射"
            )
        except Exception as e:
            logger.warning(f"[EntityNormalizer] 加载失败: {e}")
            for alias, canonical in _SYNONYM_MAP.items():
                cls._canonical_map[alias] = canonical
            cls._loaded = True
    
    @classmethod
    def normalize_name(cls, name: str) -> str:
        """规范化为标准名称（三级降级）"""
        n = name.strip()
        if not n:
            return ""
        # L1: canonical_map（硬编码 + 系统推断）
        if n in cls._canonical_map:
            mapped = cls._canonical_map[n]
            if len(mapped) >= 2:
                return mapped
        # L2: MedicalConcept normalized_name
        if n in cls._mc_norm_map:
            return cls._mc_norm_map[n]
        # L3: MedicalConcept disease name
        if n in cls._mc_disease_names:
            return n
        # L4: 前缀去除 + 再次检查映射
        for prefix in _REMOVE_PREFIXES:
            if n.startswith(prefix) and len(n) > len(prefix) + 1:
                stripped = n[len(prefix):].strip()
                if stripped in cls._canonical_map:
                    return cls._canonical_map[stripped]
                return stripped
        return n
    
    @staticmethod
    def normalize_entity(entity: dict) -> dict:
        norm_name = EntityNormalizer.normalize_name(entity.get("name", ""))
        entity["normalized_name"] = norm_name or entity["name"]
        if entity.get("aliases"):
            entity["aliases"] = [EntityNormalizer.normalize_name(a) for a in entity["aliases"]]
        return entity
    
    @staticmethod
    def normalize_batch(entities: list[dict]) -> list[dict]:
        return [EntityNormalizer.normalize_entity(e) for e in entities]


# ====================================================================
# 6. UnknownEntityPool
# ====================================================================

class UnknownEntityPool:
    """收集三级管道无法处理的实体，不污染 Disease 表"""
    
    def __init__(self):
        self._entities: dict[str, dict] = {}
    
    def add(self, name: str, source: str = "unknown", chapter: str = ""):
        """添加未匹配实体"""
        if name not in self._entities:
            self._entities[name] = {
                "count": 0, "sources": [], "chapters": [],
                "first_seen": __import__("datetime").datetime.now().isoformat(),
            }
        self._entities[name]["count"] += 1
        if source and source not in self._entities[name]["sources"]:
            self._entities[name]["sources"].append(source)
        if chapter and chapter not in self._entities[name]["chapters"]:
            self._entities[name]["chapters"].append(chapter)
    
    def add_batch(self, names: list[str], source: str = "unknown"):
        for name in names:
            self.add(name, source=source)
    
    @property
    def stats(self) -> dict:
        return {
            "total": len(self._entities),
            "total_occurrences": sum(e["count"] for e in self._entities.values()),
            "by_frequency": {
                "single": sum(1 for e in self._entities.values() if e["count"] == 1),
                "multiple": sum(1 for e in self._entities.values() if e["count"] > 1),
            },
        }
    
    @property
    def entities(self) -> dict:
        return dict(self._entities)
    
    @property
    def unknown_names(self) -> list[str]:
        return sorted(self._entities.keys(), key=lambda x: -self._entities[x]["count"])
    
    def clear(self):
        self._entities.clear()
    
    def generate_report(self) -> str:
        sep = chr(124)
        lines = ["# UnknownEntityPool Report", ""]
        lines.append("## " + sep.join(["", "Total", "Value", ""]))
        for key, val in [("Unknown entities", self.stats["total"]),
                         ("Total occurrences", self.stats["total_occurrences"]),
                         ("Single occurrence", self.stats["by_frequency"]["single"]),
                         ("Multiple occurrences", self.stats["by_frequency"]["multiple"])]:
            lines.append(sep.join(["", key, str(val), ""]))
        lines.append("")
        lines.append("## Top 50 Unknown Entities")
        lines.append(sep.join(["", "Name", "Count", "Source", ""]))
        for name in self.unknown_names[:50]:
            info = self._entities[name]
            src = ",".join(info["sources"][:3])
            lines.append(sep.join(["", name, str(info["count"]), src, ""]))
        return chr(10).join(lines)
    
    @classmethod
    def _build_comprehensive_map(cls, session=None):
        """系统生成器官+亚型→器官癌映射（支持动态扩展）
        
        1. 静态生成：40 器官 x 21 亚型基础组合
        2. 动态发现：从 MedicalConcept/Disease 表挖掘新模式
        3. 链式解析：确保所有 alias 指向最终 canonical
        """
        before = len(cls._canonical_map)
        
        # Phase 1: 静态器官+亚型组合生成
        for organ in _ORGANS:
            for suffix in _SUBTYPE_SUFFIXES:
                name = organ + suffix
                canonical = organ + "癌"
                if name not in cls._canonical_map:
                    cls._canonical_map[name] = canonical
        
        # Phase 2 removed: dynamic discovery created too many false mappings
        
        # Phase 3: 链式解析
        changed = True
        while changed:
            changed = False
            for alias, canonical in list(cls._canonical_map.items()):
                if canonical in cls._canonical_map and cls._canonical_map[canonical] != canonical:
                    cls._canonical_map[alias] = cls._canonical_map[canonical]
                    changed = True
        
        added = len(cls._canonical_map) - before
        if added > 0:
            logger.info(f"[EntityNormalizer] cannonical_map: +{added} 条 (总计{len(cls._canonical_map)})")
    
    
    def generate_normalization_stats(cls, session) -> dict:
        """生成标准化前后统计
        
        比较 Disease 表疾病名标准化前后的去重效果。
        
        Returns:
            {"before": int, "after": int, "reduction_rate": float, "samples": [...]}
        """
        from src.database.models import Disease
        
        diseases = session.query(Disease).filter(Disease.is_noise == False).all()
        if not diseases:
            return {"before": 0, "after": 0, "reduction_rate": 0.0}
        
        before_names = [d.name for d in diseases]
        before_unique = len(set(before_names))
        
        after_map: dict[str, list[str]] = {}
        for d in diseases:
            norm = cls.normalize_name(d.name)
            if norm not in after_map:
                after_map[norm] = []
            after_map[norm].append(d.name)
        
        after_unique = len(after_map)
        reduction = (before_unique - after_unique) / max(before_unique, 1) * 100
        
        samples = []
        for canonical, originals in sorted(after_map.items(), key=lambda x: -len(x[1])):
            if len(originals) > 1:
                samples.append({"canonical": canonical, "originals": originals[:10], "count": len(originals)})
        
        logger.info(
            f"[EntityNormalizer] 标准化统计: "
            f"前 {before_unique} 个唯一名 → 后 {after_unique} 个, "
            f"减少 {reduction:.1f}%, "
            f"合并 {len(samples)} 组"
        )
        
        return {
            "before": before_unique,
            "after": after_unique,
            "reduction_rate": round(reduction, 1),
            "total_diseases": len(before_names),
            "merged_groups": len(samples),
            "samples": samples[:20],
        }


# ====================================================================
# Pipeline Controller
# ====================================================================

class EntityPipeline:
    """实体识别管线编排器
    
    串行运行 5 个阶段：
    CandidateDiscovery → MedicalDictionaryMatcher → RuleMatcher → AIValidator → EntityNormalizer
    """
    
    def __init__(
        self,
        session,
        llm_service=None,
        pdf_document_id: Optional[int] = None,
    ):
        self.session = session
        self._llm = llm_service
        self._pdf_id = pdf_document_id
        
        self.discovery = CandidateDiscovery()
        self.dict_matcher = MedicalDictionaryMatcher(session)
        self.rule_matcher = RuleMatcher()
        self.ai_validator = AIValidator(llm_service=llm_service)
        self.normalizer = EntityNormalizer()
        # 自动加载同义词映射（类级别缓存，全局生效）
        EntityNormalizer.load_synonym_map(session)
        # 未匹配实体池
        self.unknown_pool = UnknownEntityPool()
        
        self._results: dict[str, Any] = {
            "matched": [], "novel": [], "validated": [], "final": [],
            "unknown": [],
        }
    
    def run(self) -> dict[str, Any]:
        """执行完整管线"""
        logger.info("EntityPipeline 开始...")
        
        # 0. 加载 Chunk
        query = self.session.query(Chunk)
        if self._pdf_id is not None:
            query = query.filter(Chunk.pdf_document_id == self._pdf_id)
        chunks = query.all()
        logger.info(f"加载 {len(chunks)} 个 Chunk")
        
        # 1. CandidateDiscovery
        candidates = self.discovery.extract(chunks)
        titles = self.discovery.extract_titles(chunks)
        logger.info(f"Stage1 CandidateDiscovery: {len(candidates)} 候选, {len(titles)} 标题")
        
        # 标题优先加入候选
        for t in titles:
            candidates.insert(0, {"text": t, "chunk_id": -1, "source": "chapter_title", "chapter": t})
        
        # 2. MedicalDictionaryMatcher
        matched, unmatched = self.dict_matcher.match_candidates(candidates)
        logger.info(f"Stage2 DictionaryMatcher: {len(matched)} 匹配, {len(unmatched)} 未匹配")
        self._results["matched"] = matched
        
        # 3. RuleMatcher（仅对未匹配的）
        novel_candidates = self.rule_matcher.find_novel_candidates(unmatched)
        logger.info(f"Stage3 RuleMatcher: {len(novel_candidates)} 新候选")
        self._results["novel"] = novel_candidates
        
        # 4. AIValidator（仅对 RuleMatcher 候选）
        if novel_candidates:
            validated = self.ai_validator.validate(novel_candidates)
            logger.info(f"Stage4 AIValidator: {self.ai_validator.stats}")
            self._results["validated"] = validated
        else:
            validated = []
        
        # 5. EntityNormalizer
        all_entities = matched + validated
        final = self.normalizer.normalize_batch(all_entities)
        self._results["final"] = final
        logger.info(f"Stage5 Normalizer: {len(final)} 最终实体")
        
        # 统计
        by_type = Counter(e.get("type", "unknown") for e in final)
        self._results["by_type"] = dict(by_type)
        
        # 识别未匹配实体
        for e in final:
            name = e.get("normalized_name", "") or e.get("name", "")
            if name:
                # 检查是否被 canonical_map 覆盖
                if name in EntityNormalizer._canonical_map:
                    continue
                # 检查是否被前缀规则覆盖
                has_prefix_match = False
                for prefix in _REMOVE_PREFIXES:
                    if name.startswith(prefix) and name[len(prefix):] in EntityNormalizer._canonical_map:
                        has_prefix_match = True
                        break
                if has_prefix_match:
                    continue
                # 检查是否被亚型推断覆盖
                if any(name.endswith(s) for s in _SUBTYPE_SUFFIXES):
                    continue
                # 未被覆盖，加入未知池
                self.unknown_pool.add(name, "pipeline_stage5", e.get("chapter", ""))
        
        unknown_stats = self.unknown_pool.stats
        self._results["unknown"] = self.unknown_pool.unknown_names[:100]
        logger.info(
            f"EntityPipeline 完成: {dict(by_type)}, "
            f"未匹配: {unknown_stats['total']} 实体"
        )
        
        return self._results
    
    def write_to_database(self) -> dict[str, int]:
        """将结果写入 MedicalConcept + Disease 表"""
        from src.database.models import MedicalConcept
        
        stats = {"medical_concepts": 0, "diseases": 0}
        final = self._results.get("final", [])
        
        for entity in final:
            name = entity.get("normalized_name") or entity.get("name", "")
            etype = entity.get("type", "disease")
            if not name:
                continue
            
            # 写入 MedicalConcept
            existing = self.session.query(MedicalConcept).filter(
                MedicalConcept.name == name, MedicalConcept.type == etype
            ).first()
            if not existing:
                self.session.add(MedicalConcept(
                    name=name,
                    normalized_name=name,
                    type=etype,
                    confidence=entity.get("confidence", 0.5),
                    source=entity.get("source", "pipeline_v2"),
                ))
                stats["medical_concepts"] += 1
        
        self.session.commit()
        logger.info(f"写入完成: {stats}")
        return stats
    
    @property
    def stats(self) -> dict:
        s = {"matched": len(self._results.get("matched", [])),
             "novel": len(self._results.get("novel", [])),
             "validated": len(self._results.get("validated", [])),
             "final": len(self._results.get("final", [])),
             "by_type": self._results.get("by_type", {})}
        s.update(self.dict_matcher.stats)
        s.update(self.ai_validator.stats)
        return s
    
    @staticmethod
    def generate_stats_report(stats: dict) -> str:
        lines = ["# ENTITY_RECOGNITION_STATS.md",
                 f"生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M')}", "",
                 "## 识别统计",
                 f"- 词典匹配: {stats.get('matched', 0)}",
                 f"- 规则发现: {stats.get('novel', 0)}",
                 f"- AI 验证: {stats.get('validated', 0)}",
                 f"- 最终实体: {stats.get('final', 0)}",
                 f"- AI 调用: {stats.get('api_calls', 0)}", "",
                 "## 按类型"]
        for t, c in stats.get("by_type", {}).items():
            lines.append(f"- {t}: {c}")
        return "\n".join(lines)

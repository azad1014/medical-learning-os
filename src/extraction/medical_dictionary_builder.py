"""医学术语词典构建器（V2.05A）

从项目数据库、教材文本、开源数据集构建 MedicalConcept Dictionary，
为 MedicalEntityRecognizerV2 提供术语基础设施。
"""

from __future__ import annotations

import json
import re
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from loguru import logger

from src.database.models import Disease, ImagingSign, ExamPoint, Chunk, MedicalConcept
from src.chunking.detectors import SYSTEM_KEYWORDS


# ── 归一化映射表 ──────────────────────────────

_SYNONYM_MAP = {
    "肺部恶性肿瘤": "肺癌",
    "原发性肺癌": "肺癌",
    "继发性肺癌": "肺癌",
    "支气管肺癌": "肺癌",
    "肝细胞肝癌": "肝癌",
    "原发性肝癌": "肝癌",
}

_REMOVE_PREFIXES = [
    "原发性", "继发性", "转移性", "良性", "恶性",
    "急性", "亚急性", "慢性",
    "左", "右", "双侧",
    "上", "下", "中",
    "上叶", "中叶", "下叶",
    "左上叶", "左中叶", "左下叶",
    "右上叶", "右中叶", "右下叶",
]

_TYPE_KEYWORDS = {
    "imaging_sign": [re.compile(p) for p in [
        r"(.+征)", r"(.+影)", r"(.+像)", r"(.+带)",
        r"(.+症)", r"(.+面)", r"(.+线)",
    ]],
    "pathology": [re.compile(p) for p in [
        r"(.+癌)", r"(.+瘤)", r"(.+细胞瘤)", r"(.+肉瘤)",
        r"(.+增生)", r"(.+化生)", r"(.+变性)",
    ]],
    "anatomy": [re.compile(p) for p in [
        r"(.+叶)", r"(.+段)", r"(.+门)", r"(.+头)",
        r"(.+部)", r"(.+壁)", r"(.+腔)",
    ]],
    "modality": {
        "CT", "MRI", "X线", "DR", "超声", "B超",
        "PET", "PET-CT", "DSA", "血管造影",
        "增强扫描", "平扫", "T1WI", "T2WI", "DWI",
    },
    "symptom": [re.compile(p) for p in [
        r"(.+痛)", r"(.+热)", r"(.+咳)", r"(.+痰)",
        r"(.+晕)", r"(.+血)", r"(.+肿)",
    ]],
}


class MedicalDictionaryBuilder:
    """医学术语词典构建器
    
    多源融合：
    1. 项目数据库（Disease / ImagingSign / ExamPoint / Chunk）
    2. 教材结构（章节 / 小节标题）
    3. 开源医学NLP数据集（CMeEE / Yidu 等）
    4. AI辅助分类（仅边界模糊时）
    """
    
    _EMPTY_VALS = {"None", "text not extracted", "", "?", "?????"}
    
    def __init__(self, session):
        self.session = session
        self._collected: dict[str, dict] = {}  # (name, type) -> concept info
        self._conflicts: list[dict] = []
    
    # ── 主入口 ──────────────────────────────────
    
    def build_dictionary(
        self,
        use_external: bool = False,
        use_ai: bool = False,
        output_dir: Optional[str] = None,
    ) -> dict:
        """执行完整词典构建流程"""
        logger.info("开始构建医学术语词典...")
        
        # 1. 从项目数据库抽取
        db_count = self._source_db()
        logger.info(f"数据库抽取: {db_count} 条概念")
        
        # 2. 从 Chunk 文本抽取
        chunk_count = self._source_chunks()
        logger.info(f"Chunk 文本抽取: {chunk_count} 条概念")
        
        # 3. 从教材结构抽取
        tb_count = self._source_textbook_structure()
        logger.info(f"教材结构抽取: {tb_count} 条概念")
        
        # 4. 外部数据集
        ext_count = 0
        if use_external:
            ext_count = self._source_external()
            logger.info(f"外部数据集: {ext_count} 条概念")
        
        # 5. AI 辅助分类
        if use_ai:
            self._classify_unknowns()
        
        # 6. 归一化
        self._normalize_all()
        
        # 7. 写入数据库
        written = self._save_to_db()
        
        # 8. 报告
        if output_dir:
            self.generate_reports(output_dir)
        
        stats = {
            "total_collected": len(self._collected),
            "db_source": db_count,
            "chunk_source": chunk_count,
            "textbook_source": tb_count,
            "external_source": ext_count,
            "written": written,
            "conflicts": len(self._conflicts),
        }
        logger.info(f"词典构建完成: {stats}")
        return stats
    
    # ── 来源 1: 数据库 ──────────────────────────
    
    def _source_db(self) -> int:
        # 字段是否全空（无 LLM 提取内容）
      _TEXT_FIELDS = [
          "definition", "pathology", "image_techniques",
          "xray_findings", "ct_findings", "mri_findings",
          "enhancement_features", "differential_diagnosis", "high_freq_points",
      ]
      # 文本碎片前缀（出现这些前缀说明是 chunk 文本的残余片段）
      _FRAGMENT_PREFIXES = frozenset({
          "包括", "表现", "特征", "部分", "可见", "显示",
          "信号", "密度", "回声", "强化", "低密度", "高密度",
          "占", "很多", "厚的", "常见", "一般", "多为",
          "通常", "明显", "典型", "主要",
      })
      # 影像学术语后缀（说明这是影像描述词而非疾病名）
      _IMG_DESC_SUFFIXES = frozenset({
          "信号", "密度", "回声", "强化", "病变",
          "影像", "表现", "征象",
      })

      count = 0
      # Disease 表
      for d in self.session.query(Disease).filter(Disease.is_noise == False).all():
          name = d.name.strip()
          if not name or name in self._EMPTY_VALS:
              continue
          # ---- 质量过滤 ----
          # 1. 所有文本字段为空 → 说明是噪声或被误创建的
          all_empty = True
          for f in _TEXT_FIELDS:
              v = getattr(d, f, "") or ""
              if v.strip() not in self._EMPTY_VALS:
                  all_empty = False
                  break
          if all_empty:
              logger.debug(f"[_source_db] 跳过无内容疾病: {name}")
              continue
          # 2. 以文本碎片前缀开头
          if any(name.startswith(p) for p in _FRAGMENT_PREFIXES):
              logger.debug(f"[_source_db] 跳过碎片前缀疾病: {name}")
              continue
          # 3. 以影像描述后缀结尾且长度小于4
          if len(name) <= 4 and any(name.endswith(s) for s in _IMG_DESC_SUFFIXES):
              logger.debug(f"[_source_db] 跳过影像描述短名: {name}")
              continue
          # ---- 过滤结束 ----
          self._add_concept(name, "disease", source="db", confidence=0.7,
                            source_ref=f"disease.id={d.id}")
          count += 1
          # 别名
          if d.aliases:
              try:
                  for a in json.loads(d.aliases):
                      self._add_concept(a.strip(), "disease", source="db",
                                        confidence=0.6, source_ref=f"aliases of disease.id={d.id}")
              except (json.JSONDecodeError, AttributeError):
                  pass
      
      # ImagingSign 表
      for s in self.session.query(ImagingSign).all():
          name = s.name.strip()
          if name:
              self._add_concept(name, "imaging_sign", source="db", confidence=0.8,
                                source_ref=f"imaging_sign.id={s.id}")
              count += 1
      
      # ExamPoint 表（提取疾病名）
      for ep in self.session.query(ExamPoint).all():
          text = ep.content or ""
          # 疾病名提取已迁移至 MedicalEntityRecognizerV2
      
      return count
    
    # ── 来源 2: Chunk 文本 ──────────────────────
    
    def _source_chunks(self) -> int:
        count = 0
        chunks = self.session.query(Chunk).filter(
            Chunk.text_content.isnot(None), Chunk.text_content != ""
        ).limit(500).all()  # 限制处理量避免过慢
        
        for c in chunks:
            text = c.text_content
            if not text:
                continue
            # 疾病名提取已迁移至 MedicalEntityRecognizerV2
        return count
    
    # ── 来源 3: 教材结构 ────────────────────────
    
    def _source_textbook_structure(self) -> int:
        _SKIP_CHAPTER_KEYWORDS = frozenset({
            "第一章", "第二章", "总论", "概述", "复习", "习题",
            "参考文献", "目录", "前言",
        })
        count = 0
        chunks = self.session.query(Chunk).filter(
            Chunk.chapter.isnot(None), Chunk.chapter != ""
        ).all()
        chapters = set()
        for c in chunks:
            if c.chapter and any(kw in c.chapter for kw in _SKIP_CHAPTER_KEYWORDS):
                continue
            chapters.add(c.chapter)
        for ch in chapters:
          # 章节标题不再作为 disease 添加，改为 anatomy（更安全的归类）
            self._add_concept(ch, "anatomy", source="textbook",
                            confidence=0.3, source_ref=f"chapter_title")
            count += 1
      
      # Systems
        for sys_name in SYSTEM_KEYWORDS:
            self._add_concept(sys_name, "anatomy", source="textbook",
                            confidence=0.9, source_ref="system_keywords")
            count += 1
      
        return count
    
    # ── 来源 4: 外部数据集 ──────────────────────
    
    def _source_external(self) -> int:
        count = 0
        count += self._try_download_cmeee()
        count += self._try_download_yidu()
        return count
    
    def _try_download_cmeee(self) -> int:
        """解析 CMeEE 数据集（优先本地文件 → 网络下载）"""
        import urllib.request
        local_path = Path("external_datasets") / "CMeEE-V2" / "CMeEE-V2_train.json"
        url = "https://raw.githubusercontent.com/OucTanXi/CMeEE/master/data/CMeEE_train.json"
        data = None
        if local_path.exists():
            with open(local_path, encoding="utf-8") as f:
                data = json.load(f)
            logger.info(f"CMeEE 从本地文件加载: {local_path}")
        else:
            try:
                resp = urllib.request.urlopen(url, timeout=10)
                data = json.loads(resp.read())
            except Exception as e:
                logger.warning(f"CMeEE 下载失败: {e}")
                return 0
        count = 0
        for item in data:
            for ent in item.get("entities", []):
                name = ent.get("entity") or ent.get("name") or ""
                name = name.strip()
                etype = ent.get("type", "").strip()
                if name and etype:
                    mapped = self._map_cmeee_type(etype)
                    self._add_concept(name, mapped, source="cmeee", confidence=0.8, source_ref=f"cmeee:{etype}")
                    count += 1
        logger.info(f"CMeEE 导入完成: {count} 条")
        return count
    
    def _try_download_yidu(self) -> int:
        """解析 Yidu-S4K 数据集（优先本地文件 → 网络下载）"""
        from pathlib import Path
        local_path = Path("external_datasets") / "yidu_s4k_train.txt"
        url = "https://raw.githubusercontent.com/YiduCloud/Chinese-medical-dataset/master/Yidu-S4K/train.txt"
        text = None
        if local_path.exists():
            text = local_path.read_text(encoding="utf-8")
            logger.info(f"Yidu 从本地文件加载: {local_path}")
        else:
            try:
                import urllib.request
                resp = urllib.request.urlopen(url, timeout=10)
                text = resp.read().decode("utf-8")
            except Exception as e:
                logger.warning(f"Yidu 下载失败: {e}")
                return 0
        count = 0
        for line in text.split("\n")[:5000]:
            parts = line.strip().split("\t")
            if len(parts) >= 2:
                name, etype = parts[0].strip(), parts[1].strip()
                if name and etype:
                    self._add_concept(name, "disease", source="yidu", confidence=0.7, source_ref=f"yidu:{etype}")
                    count += 1
        logger.info(f"Yidu 导入完成: {count} 条")
        return count
    
    @staticmethod
    def _map_cmeee_type(cmeee_type: str) -> str:
        mapping = {
          "dis": "disease", "pro": "procedure",
          "sym": "symptom", "ite": "modality",
          "bod": "anatomy", "mic": "pathology", "dep": "anatomy",
          "dru": "drug", "equ": "equipment",
          "疾病": "disease", "临床表现": "symptom",
          "影像检查": "modality", "手术": "procedure",
          "药物": "drug", "部位": "anatomy",
          "实验室检查": "modality", "症状": "symptom", "科室": "anatomy",
        }
        result = mapping.get(cmeee_type)
        if result is None:
          logger.warning(f"未知CMeEE类型码: {cmeee_type}, 默认disease")
          return "disease"
        return mapping.get(cmeee_type, "disease")
    
    # ── 概念管理 ─────────────────────────────────
    
    def _add_concept(self, name: str, ctype: str, source: str = "",
                     confidence: float = 0.5, source_ref: str = ""):
        """添加一个概念到收集器（去重）"""
        name = name.strip()
        if not name or len(name) < 2:
            return
        key = (name, ctype)
        if key not in self._collected:
            self._collected[key] = {
                "name": name, "type": ctype, "source": source,
                "confidence": confidence, "source_ref": source_ref,
                "aliases": [],
            }
        else:
            existing = self._collected[key]
            # 提升置信度
            if confidence > existing["confidence"]:
                existing["confidence"] = confidence
            if source not in existing["source"]:
                existing["source"] += f",{source}"
    
    def _classify_unknowns(self):
        """AI 辅助分类（预留）"""
        pass
    
    # ── 归一化 ───────────────────────────────────
    
    def _normalize_name(self, name: str) -> str:
        """归一化单个术语名称"""
        n = name.strip()
        # 同义映射
        if n in _SYNONYM_MAP:
            n = _SYNONYM_MAP[n]
        # 去前缀
        for prefix in _REMOVE_PREFIXES:
            if n.startswith(prefix) and len(n) > len(prefix):
                n = n[len(prefix):]
                break
        return n.strip()
    
    def _normalize_all(self):
        """对所有收集的概念执行归一化，并生成真实别名
        
        修复：原逻辑337行将自身 name 追加到 aliases，
        导致4043条 alias 全部是自引用垃圾。
        
        新逻辑（三阶段）：
        Phase 1: 归一化所有名称
        Phase 2: 构建 normalized_name → 原始文本列表 的映射
        Phase 3: 为每个概念填充真实别名（排除标准名和自身）
        """
        # Phase 1 + 2: 归一化并构建映射
        # 使用临时字典收集同一标准名的所有原始文本
        norm_to_originals: dict[str, set[str]] = {}
        for key, info in self._collected.items():
            name = info["name"]
            norm = self._normalize_name(name)
            info["normalized_name"] = norm
            if norm not in norm_to_originals:
                norm_to_originals[norm] = set()
            norm_to_originals[norm].add(name)
        
        # Phase 3: 为每个概念填充真实别名
        # 别名 = 同标准名的其他原始文本（排除标准名本身和自身）
        for key, info in self._collected.items():
            norm = info["normalized_name"]
            name = info["name"]
            originals = norm_to_originals.get(norm, set())
            info["aliases"] = [o for o in originals if o != norm and o != name]
        
        self._detect_conflicts()
    
    def _detect_conflicts(self):
        """检测冲突：同名不同类、同义不同名"""
        # 同名不同类
        by_name: dict[str, list] = {}
        for key, info in self._collected.items():
            name = info["name"]
            if name not in by_name:
                by_name[name] = []
            by_name[name].append(info)
        for name, items in by_name.items():
            types = set(i["type"] for i in items)
            if len(types) > 1:
                self._conflicts.append({
                    "type": "same_name_diff_type",
                    "name": name,
                    "types": list(types),
                    "sources": [i["source"] for i in items],
                })
        # 同义不同名（通过 normalized_name 分组）
        by_norm: dict[str, list] = {}
        for key, info in self._collected.items():
            norm = info.get("normalized_name", info["name"])
            if norm not in by_norm:
                by_norm[norm] = []
            by_norm[norm].append(info)
        for norm, items in by_norm.items():
            unique_names = set(i["name"] for i in items)
            if len(unique_names) > 1:
                self._conflicts.append({
                    "type": "synonym_diff_name",
                    "normalized": norm,
                    "names": list(unique_names),
                })
    
    # ── 持久化 ───────────────────────────────────
    
    def _save_to_db(self) -> int:
        count = 0
        for key, info in self._collected.items():
            existing = self.session.query(MedicalConcept).filter(
                MedicalConcept.name == info["name"],
                MedicalConcept.type == info["type"],
            ).first()
            if existing:
                existing.confidence = max(existing.confidence or 0, info["confidence"])
                existing.updated_time = datetime.now()
            else:
                concept = MedicalConcept(
                    name=info["name"],
                    normalized_name=info.get("normalized_name", info["name"]),
                    type=info["type"],
                    aliases=json.dumps(info["aliases"], ensure_ascii=False) if info["aliases"] else None,
                    source=info["source"],
                    source_ref=info.get("source_ref", ""),
                    confidence=info["confidence"],
                )
                self.session.add(concept)
                count += 1
        self.session.commit()
        return count
    
    # ── 报告生成 ─────────────────────────────────
    
    def generate_reports(self, output_dir: str = "reports") -> dict[str, str]:
        """生成三份质量报告"""
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        
        # 统计各类数量
        type_counts: Counter = Counter()
        source_counts: Counter = Counter()
        for key, info in self._collected.items():
            type_counts[info["type"]] += 1
            src = info["source"].split(",")[0]
            source_counts[src] += 1
        
        # 1. 统计报告
        stats = self._build_stats_report(type_counts, source_counts)
        (out / "ENTITY_DICTIONARY_STATS.md").write_text(stats, encoding="utf-8")
        
        # 2. 来源报告
        sources = self._build_sources_report(source_counts)
        (out / "ENTITY_DICTIONARY_SOURCE_LIST.md").write_text(sources, encoding="utf-8")
        
        # 3. 冲突报告
        conflicts = self._build_conflicts_report()
        (out / "ENTITY_DICTIONARY_CONFLICTS.md").write_text(conflicts, encoding="utf-8")
        
        logger.info(f"报告已生成到 {out.resolve()}")
        return {"stats": stats, "sources": sources, "conflicts": conflicts}
    
    def _build_stats_report(self, type_counts, source_counts) -> str:
        total = sum(type_counts.values())
        lines = ["# ENTITY_DICTIONARY_STATS.md", f"生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M')}", "",
                  "## 总览", f"- 总概念数: {total}"]
        lines.append("")
        lines.append("## 按类型")
        lines.append("| 类型 | 数量 | 占比 |")
        lines.append("|------|------|------|")
        for t in ["disease", "imaging_sign", "pathology", "anatomy", "modality", "symptom"]:
            c = type_counts.get(t, 0)
            pct = f"{c * 100 // total}%" if total else "0%"
            lines.append(f"| {t} | {c} | {pct} |")
        lines.append("")
        lines.append("## 按来源")
        lines.append("| 来源 | 数量 |")
        lines.append("|------|------|")
        for src, c in source_counts.most_common():
            lines.append(f"| {src} | {c} |")
        lines.append("")
        return "\n".join(lines)
    
    def _build_sources_report(self, source_counts) -> str:
        lines = ["# ENTITY_DICTIONARY_SOURCE_LIST.md", f"生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M')}", "",
                  "## 数据来源", "| 来源 | 类型 | 条目数 | 说明 |",
                  "|------|------|--------|------|"]
        src_info = {
            "db": ("项目数据库", "Disease/ImagingSign/ExamPoint"),
            "chunk": ("Chunk文本", "正则抽取"),
            "textbook": ("教材结构", "章节/系统标题"),
            "cmeee": ("CMeEE数据集", "GitHub开源"),
            "yidu": ("Yidu-S4K", "GitHub开源"),
        }
        for src, (name, desc) in src_info.items():
            c = source_counts.get(src, 0)
            lines.append(f"| {src} | {name} | {c} | {desc} |")
        lines.append("")
        return "\n".join(lines)
    
    def _build_conflicts_report(self) -> str:
        lines = ["# ENTITY_DICTIONARY_CONFLICTS.md", f"生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M')}", "",
                  "## 冲突列表"]
        if not self._conflicts:
            lines.append("无冲突。")
        else:
            lines.append(f"总冲突数: {len(self._conflicts)}")
            lines.append("")
            lines.append("### 同名不同类")
            for c in self._conflicts:
                if c["type"] == "same_name_diff_type":
                    lines.append(f"- {c['name']}: types={c['types']}, sources={c['sources']}")
            lines.append("")
            lines.append("### 同义不同名")
            for c in self._conflicts:
                if c["type"] == "synonym_diff_name":
                    lines.append(f"- {c['normalized']}: names={c['names']}")
        lines.append("")
        return "\n".join(lines)
    
    @staticmethod
    def get_entity_count_by_type(session) -> dict:
        """便捷查询：各类概念数量"""
        from sqlalchemy import func
        rows = session.query(MedicalConcept.type, func.count(MedicalConcept.id)).group_by(MedicalConcept.type).all()
        return {r[0]: r[1] for r in rows}
    
    @staticmethod
    def export_csv(session, output_path: str = "medical_dictionary.csv") -> str:
        """导出词典为 CSV"""
        import csv
        concepts = session.query(MedicalConcept).order_by(MedicalConcept.type, MedicalConcept.name).all()
        path = Path(output_path)
        with open(path, "w", encoding="utf-8-sig", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["id", "name", "normalized_name", "type", "aliases", "source", "confidence"])
            for c in concepts:
                writer.writerow([c.id, c.name, c.normalized_name, c.type, c.aliases, c.source, c.confidence])
        return str(path)

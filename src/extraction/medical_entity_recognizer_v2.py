"""基于医学词典的实体识别器 V2

使用 MedicalConcept Dictionary（71,293 条术语）做正向匹配，
替代纯正则的疾病检测，零噪声，带类型和置信度。
"""

from __future__ import annotations

from typing import Any, Optional

from loguru import logger


class _TrieNode:
    """Trie 树节点"""
    __slots__ = ("children", "concept")
    
    def __init__(self):
        self.children: dict[str, _TrieNode] = {}
        self.concept: Optional[tuple] = None  # (name, type, normalized, confidence, source)


class MedicalEntityRecognizerV2:
    """基于 71K 医学术语词典的实体识别器
    
    用法:
        recognizer = MedicalEntityRecognizerV2(session)
        entities = recognizer.recognize("患者出现咳嗽、发热，CT示肺部磨玻璃影")
        # [{"text": "咳嗽", "type": "symptom", ...}, {"text": "CT", "type": "modality", ...}]
    """
    
    def __init__(self, session=None):
        self._root = _TrieNode()
        self._loaded = False
        self._concept_count = 0
        self._loaded_types: set[str] = set()
        if session:
            self.load(session)
    
    def load(self, session) -> int:
        """从 medical_concepts 表加载词典并构建 Trie"""
        from src.database.models import MedicalConcept
        concepts = session.query(MedicalConcept).all()
        self._root = _TrieNode()
        self._concept_count = 0
        self._loaded_types.clear()
        
        for c in concepts:
            name = (c.name or "").strip()
            if not name or len(name) < 2:
                continue
            self._add_to_trie(
                name=name,
                ctype=c.type or "disease",
                normalized=c.normalized_name or name,
                confidence=c.confidence or 0.5,
                source=c.source or "",
            )
            self._loaded_types.add(c.type or "disease")
            self._concept_count += 1
        
        self._loaded = True
        logger.info(f"词典加载完成: {self._concept_count} 条, 类型: {sorted(self._loaded_types)}")
        return self._concept_count
    
    def _add_to_trie(
        self, name: str, ctype: str, normalized: str,
        confidence: float, source: str,
    ):
        """向 Trie 中添加一个概念"""
        node = self._root
        for char in name:
            if char not in node.children:
                node.children[char] = _TrieNode()
            node = node.children[char]
        node.concept = (name, ctype, normalized, confidence, source)
    
    def recognize(
        self,
        text: str,
        types: Optional[list[str]] = None,
        min_confidence: float = 0.0,
    ) -> list[dict[str, Any]]:
        """从文本中识别医学实体
        
        Args:
            text: 输入文本
            types: 可选，只识别指定类型 (e.g. ["disease", "symptom"])
            min_confidence: 最低置信度阈值
        
        Returns:
            [{"text", "type", "normalized", "confidence", "source", "start", "end"}, ...]
        """
        if not text or not self._loaded:
            return []
        
        raw_matches = []
        text_len = len(text)
        
        for start_pos in range(text_len):
            node = self._root
            for offset, char in enumerate(text[start_pos:], start=1):
                if char not in node.children:
                    break
                node = node.children[char]
                if node.concept:
                    name, ctype, normalized, confidence, source = node.concept
                    if confidence < min_confidence:
                        continue
                    if types and ctype not in types:
                        continue
                    raw_matches.append({
                        "text": name,
                        "type": ctype,
                        "normalized": normalized,
                        "confidence": confidence,
                        "source": source,
                        "start": start_pos,
                        "end": start_pos + offset,
                    })
        
        # 去重 + 最长匹配优先（重叠时取最长的）
        if not raw_matches:
            return []
        raw_matches.sort(key=lambda m: (m["start"], -m["end"]))
        resolved = [raw_matches[0]]
        for m in raw_matches[1:]:
            if m["start"] >= resolved[-1]["end"]:
                resolved.append(m)
        
        return resolved
    
    def recognize_chunk(self, chunk) -> list[dict[str, Any]]:
        """识别单个 Chunk 中的实体"""
        text = ""
        if hasattr(chunk, "text_content"):
            text = chunk.text_content or ""
        elif isinstance(chunk, dict):
            text = chunk.get("text_content", "") or chunk.get("text", "")
        return self.recognize(text)
    
    def get_disease_names(self, text: str) -> list[str]:
        """从文本中提取疾病名（兼容旧接口）"""
        entities = self.recognize(text, types=["disease"])
        seen = set()
        result = []
        for e in entities:
            name = e["normalized"]
            if name not in seen:
                seen.add(name)
                result.append(name)
        return result
    
    def get_entity_types(self, text: str) -> dict[str, list[str]]:
        """按类型分组返回实体名"""
        result: dict[str, list[str]] = {}
        for e in self.recognize(text):
            t = e["type"]
            if t not in result:
                result[t] = []
            result[t].append(e["text"])
        return result
    
    @property
    def stats(self) -> dict:
        return {
            "loaded": self._loaded,
            "concepts": self._concept_count,
            "types": sorted(self._loaded_types),
        }
    
    def benchmark(self, texts: list[str], verbose: bool = False) -> dict:
        """对一批文本执行识别并统计性能"""
        import time
        total_entities = 0
        start = time.time()
        for t in texts:
            entities = self.recognize(t)
            total_entities += len(entities)
            if verbose and entities:
                print(f"  [{t[:40]}...] -> {len(entities)} entities")
        elapsed = time.time() - start
        return {
            "texts": len(texts),
            "entities": total_entities,
            "time": round(elapsed, 3),
            "entities_per_sec": round(total_entities / elapsed, 1) if elapsed > 0 else 0,
            "texts_per_sec": round(len(texts) / elapsed, 1) if elapsed > 0 else 0,
        }

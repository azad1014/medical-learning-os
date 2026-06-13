# -*- coding: utf-8 -*-
"""Disease Hierarchy Builder

Builds Disease -> Subtype hierarchy using _SUBTYPE_PARENT_MAP.

??
?? ???
?? ???
?? ?????
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from loguru import logger

from src.database.models import Disease
from src.database.connection import get_session


class DiseaseHierarchyBuilder:
    """????????
    
    ?? _SUBTYPE_PARENT_MAP ?? Disease -> Subtype ?????
    ????????????
    
    Usage:
        builder = DiseaseHierarchyBuilder(session)
        builder.build_hierarchy()
        stats = builder.validate_hierarchy()
    """
    
    def __init__(self, session):
        self.session = session
        self._subtype_map = self._load_subtype_map()
    
    @staticmethod
    def _load_subtype_map() -> dict[str, str]:
        """? EntityNormalizer ??????"""
        try:
            from src.extraction.entity_pipeline import _SUBTYPE_PARENT_MAP
            return dict(_SUBTYPE_PARENT_MAP)
        except ImportError:
            logger.warning("[DiseaseHierarchy] _SUBTYPE_PARENT_MAP ?????????")
            return {}
        except Exception as e:
            logger.warning(f"[DiseaseHierarchy] ??????: {e}")
            return {}
    
    # ?? ???? ?????????????????????????????????
    
    def build_hierarchy(self, dry_run: bool = False) -> dict:
        """????????
        
        ?? _SUBTYPE_PARENT_MAP?????????????
        1. ????????
        2. ????????
        3. ?? parent_disease_id?disease_level?hierarchy_path
        
        Args:
            dry_run: True ???????? DB
            
        Returns:
            ????
        """
        stats = {
            "total_mappings": len(self._subtype_map),
            "parents_found": 0,
            "parents_created": 0,
            "subtypes_linked": 0,
            "subtypes_orphaned": 0,
            "errors": [],
        }
        
        for subtype_name, parent_name in self._subtype_map.items():
            try:
                # 1. ????????
                parent = self._find_or_create_disease(parent_name, dry_run)
                if parent is None:
                    stats["subtypes_orphaned"] += 1
                    continue
                
                if parent.get("created"):
                    stats["parents_created"] += 1
                stats["parents_found"] += 1
                
                # 2. ????????
                subtype = self._find_or_create_disease(subtype_name, dry_run)
                if subtype is None:
                    stats["errors"].append(f"???????: {subtype_name}")
                    continue
                
                # 3. ????
                parent_id = parent["disease"].id
                subtype_id = subtype["disease"].id
                
                if not dry_run:
                    self._link_disease(
                        disease=subtype["disease"],
                        parent_id=parent_id,
                        level="subtype",
                        path=f"/{parent_id}/{subtype_id}",
                    )
                    self._link_disease(
                        disease=parent["disease"],
                        parent_id=None,
                        level="parent",
                        path=f"/{parent_id}",
                    )
                
                stats["subtypes_linked"] += 1
                
            except Exception as e:
                stats["errors"].append(f"[{subtype_name}->{parent_name}]: {e}")
        
        if not dry_run:
            self.session.commit()
        
        logger.info(
            f"[DiseaseHierarchy] build_hierarchy: "
            f"? {stats['parents_found']}(??{stats['parents_created']}), "
            f"? {stats['subtypes_linked']}, "
            f"?? {stats['subtypes_orphaned']}"
        )
        
        return stats
    
    def _find_or_create_disease(self, name: str, dry_run: bool) -> Optional[dict]:
        """?????????"""
        if not name or len(name) < 2:
            return None
        
        disease = self.session.query(Disease).filter(
            Disease.name == name
        ).first()
        
        created = False
        if not disease:
            if dry_run:
                return {"disease": None, "created": False}
            disease = Disease(
                name=name,
                created_time=datetime.now(),
                updated_time=datetime.now(),
                is_noise=False,
                clean_status="clean",
            )
            self.session.add(disease)
            self.session.flush()
            created = True
            logger.debug(f"[DiseaseHierarchy] ?????: {name} (id={disease.id})")
        
        return {"disease": disease, "created": created}
    
    @staticmethod
    def _link_disease(disease: Disease, parent_id: Optional[int], level: str, path: str):
        """????????"""
        disease.parent_disease_id = parent_id
        disease.disease_level = level
        disease.hierarchy_path = path
        disease.updated_time = datetime.now()
    
    # ?? ???? ?????????????????????????????????
    
    def rebuild_hierarchy(self, dry_run: bool = False) -> dict:
        """??????
        
        1. ????????
        2. ????
        """
        clear_stats = self.clear_hierarchy(dry_run=dry_run)
        build_stats = self.build_hierarchy(dry_run=dry_run)
        
        combined = {**clear_stats, **build_stats}
        combined["cleared"] = clear_stats.get("reset_count", 0)
        
        logger.info(f"[DiseaseHierarchy] rebuild_hierarchy: {combined}")
        return combined
    
    def clear_hierarchy(self, dry_run: bool = False) -> dict:
        """????????"""
        count = self.session.query(Disease).filter(
            Disease.parent_disease_id.isnot(None)
            | Disease.disease_level.isnot(None)
            | Disease.hierarchy_path.isnot(None)
        ).count()
        
        if not dry_run:
            self.session.query(Disease).update({
                Disease.parent_disease_id: None,
                Disease.disease_level: None,
                Disease.hierarchy_path: None,
            })
            self.session.commit()
        
        logger.info(f"[DiseaseHierarchy] ????: {count} ?")
        return {"reset_count": count}
    
    # ?? ?? ?????????????????????????????????????
    
    def validate_hierarchy(self) -> dict:
        """???????
        
        Returns:
            ????
        """
        total = self.session.query(Disease).filter(Disease.is_noise == False).count()
        
        parents = self.session.query(Disease).filter(
            Disease.is_noise == False,
            Disease.disease_level == "parent",
        ).count()
        
        subtypes = self.session.query(Disease).filter(
            Disease.is_noise == False,
            Disease.disease_level == "subtype",
        ).count()
        
        orphans = self.session.query(Disease).filter(
            Disease.is_noise == False,
            Disease.parent_disease_id.is_(None),
            Disease.disease_level.is_(None),
        ).count()
        
        # ?????
        broken = self.session.query(Disease).filter(
            Disease.is_noise == False,
            Disease.parent_disease_id.isnot(None),
        ).all()
        broken_refs = 0
        broken_names = []
        for d in broken:
            parent = self.session.query(Disease).get(d.parent_disease_id)
            if parent is None:
                broken_refs += 1
                broken_names.append(d.name)
        
        # ????????? Top 10
        top_parents = self.session.query(
            Disease.name,
            Disease.id,
        ).filter(
            Disease.is_noise == False,
            Disease.disease_level == "parent",
        ).order_by(Disease.name).limit(10).all()
        
        top_details = []
        for name, pid in top_parents:
            child_count = self.session.query(Disease).filter(
                Disease.parent_disease_id == pid
            ).count()
            if child_count > 0:
                top_details.append({"parent": name, "children": child_count})
        
        top_details.sort(key=lambda x: -x["children"])
        
        # ???? Top 50
        orphan_names = [
            d.name for d in self.session.query(Disease).filter(
                Disease.is_noise == False,
                Disease.parent_disease_id.is_(None),
                Disease.disease_level.is_(None),
            ).order_by(Disease.name).limit(50).all()
        ]
        
        stats = {
            "total_diseases": total,
            "parent_diseases": parents,
            "subtype_diseases": subtypes,
            "orphans": orphans,
            "broken_references": broken_refs,
            "broken_names": broken_names[:20],
            "orphan_names": orphan_names[:50],
            "top_parents": top_details[:10],
            "hierarchy_well_formed": (broken_refs == 0),
        }
        
        covered = parents + subtypes
        coverage_pct = round(covered / max(total, 1) * 100, 1)
        stats["hierarchy_coverage"] = coverage_pct
        
        logger.info(
            f"[DiseaseHierarchy] validate: "
            f"?{total}, ?{parents}, ?{subtypes}, "
            f"??{orphans}, ??{coverage_pct}%, "
            f"????{broken_refs}"
        )
        
        return stats
    
    # ?? ???? ?????????????????????????????????
    

    # ── 亚型检测 ─────────────────────────────────
    
    @staticmethod
    def _detect_parent(disease_name: str) -> tuple:
        """检测疾病名的父疾病
        Returns: (parent_name, method)
        method: subtype_map | organ_suffix | none
        """
        from src.extraction.entity_pipeline import _SUBTYPE_PARENT_MAP, _ORGANS, _SUBTYPE_SUFFIXES, _REMOVE_PREFIXES
        
        if disease_name in _SUBTYPE_PARENT_MAP:
            return _SUBTYPE_PARENT_MAP[disease_name], 'subtype_map'
        
        for suffix in sorted(_SUBTYPE_SUFFIXES, key=len, reverse=True):
            if disease_name.endswith(suffix):
                organ = disease_name[:-len(suffix)]
                if organ in _ORGANS:
                    return organ + '\u764c', 'organ_suffix'
                for prefix in _REMOVE_PREFIXES:
                    if organ.startswith(prefix) and len(organ) > len(prefix):
                        cleaned = organ[len(prefix):].strip()
                        if cleaned in _ORGANS:
                            return cleaned + '\u764c', 'organ_suffix'
                break
        return None, 'none'
    
    # ── 全量层级构建 ──────────────────────────────
    
    def build_full_hierarchy(self, dry_run=False) -> dict:
        """构建完整疾病层级
        1. 通过 _detect_parent 检测父疾病
        2. 有父疾病: 建立 subtype-parent 链接
        3. 无父疾病: 标记为 parent 顶层疾病
        4. 父疾病不存在时自动创建
        """
        diseases = self.session.query(Disease).filter(Disease.is_noise == False).all()
        stats = {
            'total': len(diseases),
            'parent_marked': 0,
            'subtype_linked': 0,
            'orphans': 0,
            'parents_created': 0,
            'errors': [],
        }
        
        for disease in diseases:
            try:
                parent_name, method = self._detect_parent(disease.name)
                if parent_name and method != 'none':
                    parent = self._find_or_create_disease(parent_name, dry_run)
                    if parent is None:
                        stats['orphans'] += 1
                        continue
                    if parent.get('created'):
                        stats['parents_created'] += 1
                    if not dry_run:
                        pid = parent['disease'].id
                        self._link_disease(disease, pid, 'subtype', f'/{pid}/{disease.id}')
                        self._link_disease(parent['disease'], None, 'parent', f'/{pid}')
                    stats['subtype_linked'] += 1
                else:
                    if not dry_run:
                        self._link_disease(disease, None, 'parent', f'/{disease.id}')
                    stats['parent_marked'] += 1
            except Exception as e:
                stats['errors'].append(f'[{disease.name}]: {e}')
        
        if not dry_run:
            self.session.commit()
        return stats
    
    # ── 层级报告 ─────────────────────────────────
    
    def generate_hierarchy_report(self) -> dict:
        """生成层级统计报告"""
        from collections import Counter
        validate = self.validate_hierarchy()
        tree = self.get_hierarchy_tree()
        subtype_counts = Counter()
        for p in tree:
            subtype_counts[p['name']] = len(p['children'])
        return {
            'total_diseases': validate['total_diseases'],
            'parent_diseases': validate['parent_diseases'],
            'subtype_diseases': validate['subtype_diseases'],
            'orphans': validate['orphans'],
            'coverage_pct': validate['hierarchy_coverage'],
            'well_formed': validate['hierarchy_well_formed'],
            'top_parents': subtype_counts.most_common(10),
            'hierarchy': [
                {'name': p['name'], 'path': p['path'],
                 'subtypes': [c['name'] for c in p['children']]}
                for p in tree[:50]
            ],
        }
    def get_subtypes(self, disease_name: str) -> list[dict]:
        """????????????"""
        disease = self.session.query(Disease).filter(
            Disease.name == disease_name,
            Disease.is_noise == False,
        ).first()
        
        if not disease:
            return []
        
        children = self.session.query(Disease).filter(
            Disease.parent_disease_id == disease.id,
            Disease.is_noise == False,
        ).order_by(Disease.name).all()
        
        return [
            {"id": c.id, "name": c.name, "level": c.disease_level}
            for c in children
        ]
    
    def get_parent(self, disease_name: str) -> Optional[dict]:
        """??????????"""
        disease = self.session.query(Disease).filter(
            Disease.name == disease_name,
            Disease.is_noise == False,
        ).first()
        
        if not disease or not disease.parent_disease_id:
            return None
        
        parent = self.session.query(Disease).get(disease.parent_disease_id)
        if not parent:
            return None
        
        return {"id": parent.id, "name": parent.name, "level": parent.disease_level}
    
    def get_hierarchy_tree(self) -> list[dict]:
        """???????"""
        parents = self.session.query(Disease).filter(
            Disease.is_noise == False,
            Disease.disease_level == "parent",
        ).order_by(Disease.name).all()
        
        tree = []
        for p in parents:
            children = self.session.query(Disease).filter(
                Disease.parent_disease_id == p.id,
                Disease.is_noise == False,
            ).order_by(Disease.name).all()
            
            tree.append({
                "id": p.id,
                "name": p.name,
                "level": p.disease_level,
                "path": p.hierarchy_path,
                "children": [
                    {"id": c.id, "name": c.name, "level": c.disease_level, "path": c.hierarchy_path}
                    for c in children
                ],
            })
        
        return tree

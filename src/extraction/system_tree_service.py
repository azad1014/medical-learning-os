"""系统树服务（V2.3）

System → Organ → Disease → DiseaseSummary
从现有的 Disease.system_name / organ_name 字段构建系统树。
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from loguru import logger
from sqlalchemy import inspect, text

from src.database.disease_repository import DiseaseRepository
from src.database.models import System, ChunkDisease, Chunk, PDFDocument
from sqlalchemy import text


class SystemTreeService:
    """系统树构建服务
    
    职责：
    1. 从 Disease.system_name / organ_name 自动填充 systems / organs 表
    2. 构建 System → Organ → Disease 树状 JSON
    3. 提供导航查询接口
    """
    
    @staticmethod
    def migrate_schema(session):
        """确保系统树表已存在（幂等）"""
        engine = session.get_bind()
        from src.database.models import Base
        session.execute(text("CREATE TABLE IF NOT EXISTS systems (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE, description TEXT DEFAULT '')"))
        session.execute(text("CREATE TABLE IF NOT EXISTS organs (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, system_id INTEGER)"))
        session.commit()
        logger.info("系统树 schema 确保完成")
    
    @staticmethod
    def populate_from_diseases(session) -> dict:
        """从现有 Disease.system_name/organ_name 填充 systems/organs 表"""
        # 1. 收集所有唯一的系统名和器官名
        diseases = session.query(Disease).filter(
            Disease.is_noise == False,
            Disease.system_name.isnot(None),
            Disease.system_name != "",
        ).all()
        
        stats = {"systems_created": 0, "organs_created": 0, "diseases_linked": 0, "orphans": 0}
        system_cache: dict[str, System] = {}
        organ_cache: dict[tuple[str, str], Organ] = {}
        
        for d in diseases:
            sys_name = d.system_name.strip()
            if not sys_name:
                continue
            
            # 创建或获取 System
            if sys_name not in system_cache:
                system = session.query(System).filter(System.name == sys_name).first()
                if not system:
                    system = System(name=sys_name)
                    session.add(system)
                    session.flush()
                    stats["systems_created"] += 1
                system_cache[sys_name] = system
            system = system_cache[sys_name]
            
            # 创建或获取 Organ
            org_name = d.organ_name.strip() if d.organ_name else ""
            if org_name:
                key = (sys_name, org_name)
                if key not in organ_cache:
                    organ = session.query(Organ).filter(
                        Organ.system_id == system.id,
                        Organ.name == org_name,
                    ).first()
                    if not organ:
                        organ = Organ(system_id=system.id, name=org_name)
                        session.add(organ)
                        session.flush()
                        stats["organs_created"] += 1
                    organ_cache[key] = organ
                organ = organ_cache[key]
                # 更新 Disease 的 FK
                if d.system_id != system.id or d.organ_id != organ.id:
                    d.system_id = system.id
                    d.organ_id = organ.id
                    stats["diseases_linked"] += 1
            else:
                # 有系统但没有器官
                if d.system_id != system.id:
                    d.system_id = system.id
                    stats["diseases_linked"] += 1
        
        # 统计孤立疾病
        orphans = session.execute(text("SELECT COUNT(*) FROM disease_v2 WHERE system_name IS NULL OR system_name = ''")).scalar() or 0
        stats["orphans"] = orphans
        
        session.commit()
        logger.info(f"系统树填充完成: {stats}")
        return stats
    
    @staticmethod
    def build_tree(session) -> list[dict]:
        """构建系统树 JSON"""
        systems = session.query(System).order_by(System.name).all()
        tree = []
        for sys_obj in systems:
            organs = session.query(Organ).filter(
                Organ.system_id == sys_obj.id
            ).order_by(Organ.name).all()
            organ_list = []
            for org in organs:
                diseases = session.query(Disease).filter(
                    Disease.organ_id == org.id,
                    Disease.is_noise == False,
                ).order_by(Disease.name).all()
                organ_list.append({
                    "id": org.id,
                    "name": org.name,
                    "disease_count": len(diseases),
                    "diseases": [
                        {"id": d.id, "name": d.name}
                        for d in diseases
                    ],
                })
            tree.append({
                "id": sys_obj.id,
                "name": sys_obj.name,
                "organ_count": len(organs),
                "disease_count": sum(o["disease_count"] for o in organ_list),
                "organs": organ_list,
            })
        
        # 孤立疾病
        orphans = session.query(Disease).filter(
            Disease.is_noise == False,
            Disease.system_id.is_(None),
        ).order_by(Disease.name).all()
        if orphans:
            tree.append({
                "id": -1,
                "name": "未归类",
                "organ_count": 0,
                "disease_count": len(orphans),
                "organs": [{
                    "id": -1,
                    "name": "（未归类）",
                    "disease_count": len(orphans),
                    "diseases": [{"id": d.id, "name": d.name} for d in orphans],
                }],
            })
        
        return tree
    
    @staticmethod
    def get_tree_stats(session) -> dict:
        """获取系统树统计"""
        systems = session.execute(text("SELECT COUNT(*) FROM systems")).scalar() or 0
        organs = session.execute(text("SELECT COUNT(*) FROM organs")).scalar() or 0
        linked = session.execute(text("SELECT COUNT(*) FROM disease_v2 WHERE system_name IS NOT NULL AND system_name != ''")).scalar() or 0
        orphans = session.execute(text("SELECT COUNT(*) FROM disease_v2 WHERE system_name IS NULL OR system_name = ''")).scalar() or 0
        return {
            "systems": systems,
            "organs": organs,
            "diseases_linked": linked,
            "diseases_orphan": orphans,
            "total_diseases": linked + orphans,
        }
    
    @staticmethod
    def get_disease_detail(session, disease_id: int) -> Optional[dict]:
        """获取疾病完整信息"""
        d = session.query(Disease).get(disease_id)
        if not d:
            return None
        return {
            "id": d.id,
            "name": d.name,
            "system_name": d.system_name or "",
            "organ_name": d.organ_name or "",
            "definition": d.definition or "",
            "pathology": d.pathology or "",
            "xray_findings": d.xray_findings or "",
            "ct_findings": d.ct_findings or "",
            "mri_findings": d.mri_findings or "",
            "enhancement_features": d.enhancement_features or "",
            "differential_diagnosis": d.differential_diagnosis or "",
            "high_freq_points": d.high_freq_points or "",
            "is_noise": d.is_noise,
            "clean_status": d.clean_status or "",
        }

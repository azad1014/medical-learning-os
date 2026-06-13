"""知识图谱测试"""
import json, pathlib
import pytest
from sqlalchemy import create_engine; from sqlalchemy.orm import Session
from src.database.models import Base, Disease, ImagingSign, DiseaseFeature
from src.graph.knowledge_graph import GraphService, GraphStats, NODE_COLORS

@pytest.fixture
def db():
    e = create_engine("sqlite:///:memory:",connect_args={"check_same_thread":False})
    Base.metadata.create_all(e); s = Session(bind=e)
    d = Disease(name="肺癌",definition="恶性肿瘤",ct_findings="分叶状肿块",xray_findings="肺门肿块",mri_findings="低信号",image_techniques="CT、MRI、X线")
    s.add(d); s.flush()
    s.add(ImagingSign(disease_id=d.id,name="分叶征",description="分叶状"))
    s.add(ImagingSign(disease_id=d.id,name="毛刺征",description="毛刺状"))
    s.add(DiseaseFeature(disease_id=d.id,modality="CT",description="分叶状肿块"))
    s.add(DiseaseFeature(disease_id=d.id,modality="MRI",description="低信号"))
    d2 = Disease(name="脑梗死",definition="缺血",mri_findings="DWI高信号",image_techniques="MRI、CT")
    s.add(d2); s.flush()
    s.add(ImagingSign(disease_id=d2.id,name="脑回样强化",description="脑回状"))
    s.commit(); yield s; s.close()

class TestGraphService:
    def test_build_from_db(self, db):
        gs = GraphService()
        G = gs.build_from_db(db, systems=["呼吸系统","神经系统"])
        assert G.number_of_nodes() > 5
    def test_get_system_graph(self, db):
        gs = GraphService()
        G = gs.get_system_graph(db, "呼吸系统")
        assert G.number_of_nodes() > 3
    def test_export_json(self, db):
        gs = GraphService()
        G = gs.get_system_graph(db, "呼吸系统")
        data = gs.export_json(G)
        assert "nodes" in data; assert "edges" in data
        assert len(data["nodes"]) > 0
    def test_json_node_structure(self, db):
        gs = GraphService()
        G = gs.get_system_graph(db, "呼吸系统")
        data = gs.export_json(G)
        node = data["nodes"][0]
        assert "id" in node; assert "label" in node; assert "type" in node
    def test_export_graphml(self, db, tmp_path):
        gs = GraphService()
        G = gs.get_system_graph(db, "呼吸系统")
        fp = gs.export_graphml(G, tmp_path/"test.graphml")
        assert fp.exists()
    def test_generate_html(self, db, tmp_path):
        gs = GraphService()
        fp = gs.generate_html(db, "呼吸系统", output_dir=tmp_path)
        assert fp.exists()
        assert "vis" in fp.read_text(encoding="utf-8")
    def test_html_contains_system(self, db, tmp_path):
        gs = GraphService()
        fp = gs.generate_html(db, "呼吸系统", output_dir=tmp_path)
        html = fp.read_text(encoding="utf-8")
        assert "呼吸系统" in html
    def test_get_stats(self, db):
        gs = GraphService()
        G = gs.get_system_graph(db, "呼吸系统")
        stats = gs.get_stats(G)
        assert stats.total_nodes > 0
        assert stats.total_edges > 0
    def test_stats_has_diseases(self, db):
        gs = GraphService()
        G = gs.get_system_graph(db, "呼吸系统")
        stats = gs.get_stats(G)
        assert stats.diseases >= 1

class TestGraphStats:
    def test_default(self):
        s = GraphStats()
        assert s.total_nodes == 0; assert s.total_edges == 0
    def test_custom(self):
        s = GraphStats(total_nodes=10,total_edges=5,systems=2,diseases=3)
        assert s.total_nodes == 10; assert s.diseases == 3

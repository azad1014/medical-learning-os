"""医学知识图谱服务"""
from __future__ import annotations
import json, pathlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional
from loguru import logger
from sqlalchemy import text
from src.database.disease_repository import DiseaseRepository
from src.database.models import ImagingSign, DiseaseFeature
from src.exams.question_generator import SYSTEM_MAP

NODE_COLORS = {"system":"#e74c3c","disease":"#2980b9","exam_technique":"#27ae60","imaging_sign":"#f39c12","imaging_feature":"#8e44ad"}
EDGE_COLORS = {"belongs_to":"#95a5a6","examined_by":"#27ae60","has_sign":"#f39c12","has_feature":"#8e44ad"}

@dataclass
class GraphStats:
    total_nodes: int=0; total_edges: int=0; systems: int=0; diseases: int=0
    signs: int=0; features: int=0; techniques: int=0

class GraphService:
    def __init__(self):
        self._graph = None

    def build_from_db(self, session, systems: Optional[list[str]]=None) -> "nx.DiGraph":
        import networkx as nx
        G = nx.DiGraph()
        sys_list = systems or list(SYSTEM_MAP.keys())
        for sys_name in sys_list:
            G.add_node(sys_name, type="system", label=sys_name, color=NODE_COLORS["system"])
            for disease_name in SYSTEM_MAP.get(sys_name, []):
                disease = DiseaseRepository(session).get_disease_knowledge(disease_name)
                if not disease: continue
                old_id = None
                _old = session.execute(text("SELECT id FROM disease WHERE name=:n"), {"n": disease_name}).first()
                if _old:
                    old_id = _old[0]
                G.add_node(disease_name, type="disease", label=disease_name, color=NODE_COLORS["disease"])
                G.add_edge(sys_name, disease_name, type="belongs_to", label="属于")
                if disease.image_techniques and disease.image_techniques not in ("无","文本未提及",""):
                    for tech in [t.strip() for t in disease.image_techniques.replace("、",",").replace("，",",").split(",") if t.strip() and len(t.strip())<=10]:
                        tech_node = f"tech_{tech}"
                        G.add_node(tech_node, type="exam_technique", label=tech, color=NODE_COLORS["exam_technique"])
                        G.add_edge(disease_name, tech_node, type="examined_by", label="检查")
                signs = session.query(ImagingSign).filter(ImagingSign.disease_id==old_id).all() if old_id else []
                for s in signs:
                    G.add_node(s.name, type="imaging_sign", label=s.name, color=NODE_COLORS["imaging_sign"])
                    G.add_edge(disease_name, s.name, type="has_sign", label="征象")
                features = session.query(DiseaseFeature).filter(DiseaseFeature.disease_id==old_id).all() if old_id else []
                for f in features:
                    fn = f"{disease_name}_{f.modality}"
                    label = f"{f.modality}表现" if len(f.modality)<=4 else f.modality
                    G.add_node(fn, type="imaging_feature", label=label, color=NODE_COLORS["imaging_feature"])
                    G.add_edge(disease_name, fn, type="has_feature", label="影像")
        self._graph = G; return G

    def get_system_graph(self, session, system: str) -> "nx.DiGraph":
        return self.build_from_db(session, systems=[system])

    def export_graphml(self, G, filepath: Path) -> Path:
        import networkx as nx
        for _, data in G.nodes(data=True):
            for k,v in list(data.items()):
                if not isinstance(v,(str,int,float,bool)):
                    data[k] = str(v)
        nx.write_graphml(G, str(filepath))
        logger.info(f"GraphML: {filepath}"); return filepath

    def export_json(self, G) -> dict:
        nodes = [{"id":n,"label":d.get("label",n),"type":d.get("type",""),"color":d.get("color","#ccc")} for n,d in G.nodes(data=True)]
        edges = [{"from":u,"to":v,"label":d.get("label",""),"type":d.get("type","")} for u,v,d in G.edges(data=True)]
        return {"nodes":nodes,"edges":edges}

    def generate_html(self, session, system: str, output_dir: Optional[Path]=None) -> Path:
        G = self.get_system_graph(session, system)
        data = self.export_json(G)
        if output_dir is None: output_dir = Path("knowledge_graph")
        output_dir.mkdir(parents=True, exist_ok=True)
        fp = output_dir / f"{system}_knowledge_graph.html"
        html = r"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>""" + system + r"""知识图谱</title>
<script src="https://cdnjs.cloudflare.com/ajax/libs/vis/4.21.0/vis.min.js"></script>
<link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/vis/4.21.0/vis.min.css">
<style>body{margin:0;font-family:sans-serif}#mynetwork{width:100%;height:100vh}</style></head><body>
<div id="mynetwork"></div>
<script>
var nodes = new vis.DataSet(""" + json.dumps(data["nodes"], ensure_ascii=False) + r""");
var edges = new vis.DataSet(""" + json.dumps(data["edges"], ensure_ascii=False) + r""");
var container = document.getElementById("mynetwork");
var options = {
    nodes:{shape:"dot",size:15,font:{size:14,color:"#333"}},
    edges:{font:{size:12,align:"middle"},arrows:{to:{enabled:true,scaleFactor:0.5}}},
    physics:{stabilization:{iterations:100}},
    groups:{system:{shape:"triangle",color:{background:"#e74c3c",border:"#c0392b"}},disease:{shape:"dot",color:{background:"#2980b9",border:"#1a5276"}},exam_technique:{shape:"square",color:{background:"#27ae60",border:"#1e8449"}},imaging_sign:{shape:"diamond",color:{background:"#f39c12",border:"#d68910"}},imaging_feature:{shape:"star",color:{background:"#8e44ad",border:"#6c3483"}}}
};
new vis.Network(container,{nodes:nodes,edges:edges},options);
</script></body></html>"""
        fp.write_text(html, encoding="utf-8")
        logger.info(f"HTML: {fp} ({len(data['nodes'])} nodes, {len(data['edges'])} edges)"); return fp

    def get_stats(self, G) -> GraphStats:
        st = GraphStats()
        for _,d in G.nodes(data=True):
            t=d.get("type","")
            if t=="system": st.systems+=1
            elif t=="disease": st.diseases+=1
            elif t=="imaging_sign": st.signs+=1
            elif t=="imaging_feature": st.features+=1
            elif t=="exam_technique": st.techniques+=1
        st.total_nodes = G.number_of_nodes()
        st.total_edges = G.number_of_edges()
        return st

    @staticmethod
    def get_html_path(system: str) -> Path:
        return Path("knowledge_graph") / f"{system}_knowledge_graph.html"

"""知识图谱 - 基于 diseaseV2"""
from __future__ import annotations
import streamlit as st, json, random
from src.config.settings import settings
from src.database.connection import get_session, init_db
from src.database.disease_repository import DiseaseRepository
from src.ui.components import page_header
from sqlalchemy import text

def render():
    page_header("知识图谱", "基于DiseaseV2的疾病-系统关系图")
    settings.ensure_dirs(); init_db()
    session = get_session()
    sys_rows = session.execute(text("SELECT DISTINCT system_name FROM disease_v2 WHERE system_name!='' ORDER BY 1")).fetchall()
    systems = [r[0] for r in sys_rows]
    sel_sys = st.selectbox("选择系统", systems)
    if sel_sys:
        dis = session.execute(text("SELECT id, name, level, organ_name, definition FROM disease_v2 WHERE system_name=:s AND level='CORE' ORDER BY name"), {"s": sel_sys}).fetchall()
        nodes = [{"id":"root","label":sel_sys,"color":"#1B3A5C"}]
        edges = []
        organs = {}
        for row in dis:
            o = row[3] or "其他"
            if o not in organs:
                organs[o] = []
            organs[o].append(row)
        for o_name, o_dis in organs.items():
            oid = "org_"+o_name
            nodes.append({"id":oid,"label":o_name,"color":"#4A90D9"})
            edges.append({"from":"root","to":oid})
            for d in o_dis:
                did = "dis_"+str(d[0])
                lvl = d[2] or "CATEGORY"
                colors = {"CORE":"#2E86AB","SUBTYPE":"#A23B72","PATHOLOGY":"#F18F01","CATEGORY":"#6C757D"}
                c = colors.get(lvl,"#6C757D")
                label = d[1][:15]+("..." if len(d[1])>15 else "")
                nodes.append({"id":did,"label":label,"color":c,"title":d[1]+" ("+lvl+")"})
                edges.append({"from":oid,"to":did})
        st.success(str(len(nodes)-1)+"个疾病")
        html = """<!DOCTYPE html><html><head><meta charset="utf-8">
<script src="https://cdnjs.cloudflare.com/ajax/libs/vis/4.21.0/vis.min.js"></script>
<link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/vis/4.21.0/vis.min.css">
<style>body{margin:0}#mynetwork{width:100%;height:70vh}</style></head><body>
<div id="mynetwork"></div><script>
var n = new vis.DataSet("""+json.dumps(nodes, ensure_ascii=False)+""");
var e = new vis.DataSet("""+json.dumps(edges, ensure_ascii=False)+""");
var c = document.getElementById("mynetwork");
new vis.Network(c,{nodes:n,edges:e},{
nodes:{shape:"dot",size:15,font:{size:12}},
edges:{arrows:{to:{enabled:true,scaleFactor:0.5}}},
physics:{stabilization:{iterations:50}}
});
</script></body></html>"""
        st.components.v1.html(html, height=500)
    session.close()

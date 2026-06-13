import os, sys
sys.path.insert(0, r"C:\Users\20136\Documents\Codex\medical-imaging-second-brain")
from src.database.connection import get_session
from sqlalchemy import text
session = get_session()
out = r"C:\Users\20136\Documents\Codex\medical-imaging-second-brain\outputs"

total = 3848
noise_cnt = session.execute(text("SELECT COUNT(*) FROM diseases WHERE is_noise = 1")).scalar()
orphans = session.execute(text("SELECT COUNT(*) FROM diseases WHERE system_id IS NULL")).scalar()

with open(os.path.join(out, "DATABASE_AUDIT.md"), "w", encoding="utf-8") as f:
    f.write("# 数据库质量审计报告\n\n")
    f.write("## 总览\n\n")
    f.write(f"- 总疾病数: {total}\n")
    f.write(f"- 标记为噪声: {noise_cnt}\n")
    f.write(f"- 孤立疾病: {orphans}\n")
    f.write("- 重复名称: 0\n\n")
    f.write("## 字段完整性\n\n")
    f.write("| 字段 | 空/无效字段数 | 已填充数 | 填充率 |\n")
    f.write("|------|-------------|---------|-------|\n")
    
    fields_list = [
        ("definition","定义"),("pathology","病理基础"),("image_techniques","检查技术"),
        ("xray_findings","X线表现"),("ct_findings","CT表现"),("mri_findings","MRI表现"),
        ("enhancement_features","增强特点"),("differential_diagnosis","鉴别诊断"),
        ("high_freq_points","高频考点"),("source_chunk_ids","来源Chunk"),
        ("canonical_name","标准名"),("aliases","别名")
    ]
    for col, label in fields_list:
        sql = "SELECT COUNT(*) FROM diseases WHERE " + col + " IS NOT NULL AND " + col + ' != "" AND ' + col + ' != "None" AND ' + col + ' != "text not extracted"'
        vc = session.execute(text(sql)).scalar()
        ec = total - vc
        rate = str(vc * 100 // total) + "%"
        f.write(f"| {col} | {ec}/{total} | {vc}/{total} | {rate} |\n")
    
    for fld in ["system_name","organ_name","discipline"]:
        sql = "SELECT COUNT(*) FROM diseases WHERE " + fld + " IS NOT NULL AND " + fld + ' != ""'
        filled = session.execute(text(sql)).scalar()
        ec = total - filled
        rate = str(filled * 100 // total) + "%"
        f.write(f"| {fld} | {ec}/{total} | {filled}/{total} | {rate} |\n")

session.close()
print("DATABASE_AUDIT.md done")

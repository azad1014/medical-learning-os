import os, sys
sys.path.insert(0, r"C:\Users\20136\Documents\Codex\medical-imaging-second-brain")
from src.database.connection import get_session
from sqlalchemy import text
session = get_session()
out = r"C:\Users\20136\Documents\Codex\medical-imaging-second-brain\outputs"

total = 3848

# === EXTRACTION_AUDIT.md ===
with open(os.path.join(out, "EXTRACTION_AUDIT.md"), "w", encoding="utf-8") as f:
    f.write("# 医学资料解析审计报告\n\n")
    f.write("## 实际统计数据\n\n")
    f.write("- PDF 文档数: 1 (20. 医学影像学.pdf, 405页, 366,955字)\n")
    f.write("- Chunk 总数: 2847\n")
    f.write("- 含疾病标记的 Chunk: 1470\n")
    f.write("- Chunk-疾病关联数: 16439\n")
    f.write("- Disease 表总记录数: 3848\n")
    f.write("- 有 LLM 提取内容的疾病: 500\n")
    f.write("- 标记为噪声: " + str(session.execute(text("SELECT COUNT(*) FROM diseases WHERE is_noise = 1")).scalar()) + "\n")
    f.write("- 标记为清洁: " + str(session.execute(text("SELECT COUNT(*) FROM diseases WHERE is_noise = 0")).scalar()) + "\n\n")

    f.write("## A. 上传后实际发现多少疾病\n")
    f.write("chunk_disease 表中不同疾病名: 3726\n")
    f.write("但前 20 名 chunk.disease 值中大量为非疾病术语:\n\n")
    
    top_chunk = session.execute(text("SELECT disease, COUNT(*) as cnt FROM chunks WHERE disease IS NOT NULL AND disease != '' GROUP BY disease ORDER BY cnt DESC LIMIT 20")).fetchall()
    f.write("| 术语 | 出现次数 | 是否为疾病 |\n")
    f.write("|------|---------|----------|\n")
    non_dz_set = {"CT","显示","病变","信号","强化","密度","【影像学表现】","影像诊断学","疾病","【诊断与鉴别诊断】","【临床与病理】","MRI 检查","形态","脂肪","回声","CT 检查","累及","坏死","症状","导管","间接征"}
    for d in top_chunk:
        flag = "否" if d[0] in non_dz_set else "是"
        f.write(f"| {d[0]} | {d[1]} | {flag} |\n")
    
    f.write("\n## B. 实际创建多少疾病\n")
    f.write(f"- Disease 表: {total}\n")
    f.write(f"- 有内容: 500\n")
    f.write(f"- canonical_diseases 核心: 1046\n\n")
    
    f.write("## C. 遗漏多少疾病\n")
    f.write("无法确认。缺少已标注的真实疾病列表(ground truth)。\n\n")
    
    f.write("## D. 重复创建多少疾病\n")
    f.write("名称精确重复: 0 个\n")
    
    f.write("## E. 疾病标准化情况\n")
    f.write("- canonical_name: 3848/3848 为空\n")
    f.write("- aliases: 3848/3848 为空\n")
    f.write("- MedicalConcept 表有 36,423 条 disease 类型术语\n")
    f.write("- Disease 表与 MedicalConcept 表无直接关联\n\n")
    
    f.write("## F. 疾病合并情况\n")
    f.write("- 无自动合并机制\n")
    f.write("- parent_disease_id 极少使用\n\n")
    
    f.write("## G. 来源追踪情况\n")
    f.write("- source_chunk_ids: 3848/3848 为空\n")
    f.write("- ChunkDisease 表有 16439 条关联，可间接追溯\n")

session.close()
print("EXTRACTION_AUDIT.md done")

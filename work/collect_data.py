import os, sys, json
sys.path.insert(0, r"C:\Users\20136\Documents\Codex\medical-imaging-second-brain")
from src.database.connection import get_session
from sqlalchemy import text

session = get_session()
out = r"C:\Users\20136\Documents\Codex\medical-imaging-second-brain\outputs"

data = {}

# Basic counts
data["total_diseases"] = session.execute(text("SELECT COUNT(*) FROM diseases")).scalar()
data["noise"] = session.execute(text("SELECT COUNT(*) FROM diseases WHERE is_noise = 1")).scalar()
data["clean"] = session.execute(text("SELECT COUNT(*) FROM diseases WHERE is_noise = 0")).scalar()
data["orphans"] = session.execute(text("SELECT COUNT(*) FROM diseases WHERE system_id IS NULL")).scalar()
data["chunks"] = session.execute(text("SELECT COUNT(*) FROM chunks")).scalar()
data["chunk_disease"] = session.execute(text("SELECT COUNT(*) FROM chunk_disease")).scalar()
data["disease_features"] = session.execute(text("SELECT COUNT(*) FROM disease_features")).scalar()
data["imaging_signs"] = session.execute(text("SELECT COUNT(*) FROM imaging_signs")).scalar()
data["exam_points"] = session.execute(text("SELECT COUNT(*) FROM exam_points")).scalar()
data["flashcards"] = session.execute(text("SELECT COUNT(*) FROM flashcards")).scalar()
data["exam_questions"] = session.execute(text("SELECT COUNT(*) FROM exam_questions")).scalar()
data["wrong_questions"] = session.execute(text("SELECT COUNT(*) FROM wrong_questions")).scalar()
data["review_schedule"] = session.execute(text("SELECT COUNT(*) FROM review_schedule")).scalar()
data["favorites"] = session.execute(text("SELECT COUNT(*) FROM favorites")).scalar()
data["medical_concepts"] = session.execute(text("SELECT COUNT(*) FROM medical_concepts")).scalar()
data["canonical_diseases"] = session.execute(text("SELECT COUNT(*) FROM canonical_diseases")).scalar()
data["core_canonical"] = session.execute(text("SELECT COUNT(*) FROM canonical_diseases WHERE is_core = 1")).scalar()
data["systems"] = session.execute(text("SELECT COUNT(*) FROM systems")).scalar()
data["organs"] = session.execute(text("SELECT COUNT(*) FROM organs")).scalar()

# Disease content quality
fields = ["definition","pathology","image_techniques","xray_findings","ct_findings","mri_findings","enhancement_features","differential_diagnosis","high_freq_points","source_chunk_ids","canonical_name","aliases"]
for col in fields:
    vc = session.execute(text("SELECT COUNT(*) FROM diseases WHERE " + col + " IS NOT NULL AND " + col + " != '' AND " + col + " != 'None' AND " + col + " != 'text not extracted'")).scalar()
    data["valid_" + col] = vc
    data["empty_" + col] = data["total_diseases"] - vc

for fld in ["system_name","organ_name","discipline"]:
    filled = session.execute(text("SELECT COUNT(*) FROM diseases WHERE " + fld + " IS NOT NULL AND " + fld + " != ''")).scalar()
    data["filled_" + fld] = filled
    data["empty_" + fld] = data["total_diseases"] - filled

# Top 20 chunk.disease values
rows = session.execute(text("SELECT disease, COUNT(*) as cnt FROM chunks WHERE disease IS NOT NULL AND disease != '' GROUP BY disease ORDER BY cnt DESC LIMIT 30")).fetchall()
data["top_chunk_diseases"] = [[d[0], d[1]] for d in rows]

# Totally empty diseases
empty_cnt = session.execute(text("SELECT COUNT(*) FROM diseases WHERE (definition IS NULL OR definition = '' OR definition = 'None' OR definition = 'text not extracted') AND (ct_findings IS NULL OR ct_findings = '' OR ct_findings = 'None' OR ct_findings = 'text not extracted') AND (mri_findings IS NULL OR mri_findings = '' OR mri_findings = 'None' OR mri_findings = 'text not extracted') AND is_noise = 0")).scalar()
data["empty_diseases"] = empty_cnt

# Noise samples
rows = session.execute(text("SELECT name FROM diseases WHERE is_noise = 1 LIMIT 20")).fetchall()
data["noise_samples"] = [r[0] for r in rows]

# Grammar noise
rows = session.execute(text("SELECT name FROM diseases WHERE is_noise = 0 AND (name LIKE '%的%' OR name LIKE '%和%' OR name LIKE '%为%' OR name LIKE '%或%' OR name LIKE '%有%' OR name LIKE '%是%' OR name LIKE '%其%' OR name LIKE '%与%') LIMIT 30")).fetchall()
data["grammar_noise"] = [r[0] for r in rows]

# Diseases with text not extracted
rows = session.execute(text("SELECT name FROM diseases WHERE definition = 'text not extracted' LIMIT 10")).fetchall()
data["text_not_extracted"] = [r[0] for r in rows]

# False positives (noise=1 but has content)
rows = session.execute(text("SELECT id, name FROM diseases WHERE is_noise = 1 AND definition IS NOT NULL AND definition != '' AND definition != 'None' AND definition != 'text not extracted' LIMIT 10")).fetchall()
data["false_positives"] = [{"id": r[0], "name": r[1]} for r in rows]

# PDF doc info
rows = session.execute(text("SELECT filename, page_count, word_count, book_name FROM pdf_documents")).fetchall()
data["pdfs"] = [{"filename": r[0], "pages": r[1], "words": r[2], "book": r[3]} for r in rows]

with open(os.path.join(out, "audit_data.json"), "w", encoding="utf-8") as f:
    json.dump(data, f, ensure_ascii=False, indent=2)

print("Data saved to audit_data.json")
for k, v in data.items():
    if not isinstance(v, list):
        print(f"  {k}: {v}")

session.close()

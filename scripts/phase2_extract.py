import sys, re
sys.path.insert(0, "C:/Users/20136/Documents/Codex/medical-imaging-second-brain")
from src.database.connection import get_session
from sqlalchemy import text

s = get_session()
EMPTY = {"None","text not extracted","文本未提取","文本未提及","?","?????"}
CORE_SFX = {"癌","瘤","肿","炎","症","病","骨折","梗死","栓塞","狭窄","畸形","综合征"}
SUB_SFX = ("细胞癌","腺癌","鳞癌","肉瘤","淋巴瘤","母细胞瘤","细胞瘤","纤维瘤","脂肪瘤")
PATH_KW = ("坏死","增生","化生","变性","纤维化","钙化","水肿","出血","感染","硬化")
ORGANS = {"肺","肝","肾","胃","肠","脑","心","骨","胆","胰","脾","乳","宫","卵","脊","胸","腹","睾","甲"}

def classify(name):
    n=name.strip()
    if any(n.endswith(s) for s in SUB_SFX): return "SUBTYPE"
    if any(k in n for k in PATH_KW) and len(n)<=12: return "PATHOLOGY"
    if any(o in n for o in ORGANS) and any(n.endswith(s) for s in CORE_SFX): return "CORE"
    if any(n.endswith(s) for s in CORE_SFX) or any(o in n for o in ORGANS): return "CATEGORY"
    return "CATEGORY"

def extract_def(text, name):
    """Extract definition sentence from chunk text"""
    sens = re.split('[。！？…\n]', text)
    for s in sens:
        if name not in s: continue
        s=s.strip()
        if len(s)<=len(name)+5: continue
        if '\u662f\u6307' in s: return s  # 是指 (strongest)
        if s.startswith(name) and '\u662f' in s: return s  # XX是
    for s in sens:
        if name in s and len(s.strip())>len(name)+10:
            return s.strip()
    return ""

def extract_field(text, name, kw):
    for s in re.split('[。！？…\n]', text):
        if name in s and kw in s:
            return s.strip()
    return ""

# Phase 0: Pre-check
print("Phase 0: Pre-check")
dv2 = s.execute(text("SELECT COUNT(*) FROM disease_v2")).scalar()
ck = s.execute(text("SELECT COUNT(*) FROM chunks")).scalar()
with_cids = s.execute(text("SELECT COUNT(*) FROM disease_v2 WHERE source_chunk_ids IS NOT NULL AND source_chunk_ids != ''")).scalar()
print(f"DiseaseV2: {dv2}, Chunks: {ck}, With chunk IDs: {with_cids}")

# Phase 2: Extract from chunks
print("\nPhase 2: Chunk extraction")
rows = s.execute(text("SELECT name, source_chunk_ids FROM disease_v2")).fetchall()
total=0; updated_def=0; updated_ct=0; updated_mri=0; updated_xray=0
for r in rows:
    name=r[0]; cids_str=r[1] or ""
    if not cids_str: continue
    cls=classify(name)
    if cls=="CATEGORY": continue
    cids=[x.strip() for x in cids_str.split(",") if x.strip()]
    for cid in cids[:5]:
        chunk=s.execute(text(f"SELECT text_content FROM chunks WHERE id={cid}")).first()
        if not chunk or not chunk[0]: continue
        txt=chunk[0]
        # Extract definition
        if not s.execute(text(f"SELECT definition FROM disease_v2 WHERE name='{name.replace(chr(39),chr(39)+chr(39))}'")).first()[0]:
            defs=extract_def(txt, name)
            if defs:
                s.execute(text(f"UPDATE disease_v2 SET definition='{defs.replace(chr(39),chr(39)+chr(39))}' WHERE name='{name.replace(chr(39),chr(39)+chr(39))}'"))
                updated_def+=1
        # Extract imaging fields
        for kw,field in [("CT","ct_findings"),("MRI","mri_findings"),("X线","xray_findings")]:
            if not s.execute(text(f"SELECT {field} FROM disease_v2 WHERE name='{name.replace(chr(39),chr(39)+chr(39))}'")).first()[0]:
                v=extract_field(txt, name, kw)
                if v:
                    s.execute(text(f"UPDATE disease_v2 SET {field}='{v.replace(chr(39),chr(39)+chr(39))}' WHERE name='{name.replace(chr(39),chr(39)+chr(39))}'"))
                    if kw=="CT": updated_ct+=1
                    elif kw=="MRI": updated_mri+=1
                    elif kw=="X线": updated_xray+=1
    total+=1
s.commit()
print(f"Processed CORE/SUBTYPE/PATHOLOGY: {total}")
print(f"Definitions extracted: {updated_def}")
print(f"CT findings extracted: {updated_ct}")
print(f"MRI findings extracted: {updated_mri}")
print(f"Xray findings extracted: {updated_xray}")

# Final audit
print("\nFinal field coverage:")
FIELDS=["definition","pathology","ct_findings","mri_findings","xray_findings","high_freq_points"]
for f in FIELDS:
    c=s.execute(text(f"SELECT COUNT(*) FROM disease_v2 WHERE {f} IS NOT NULL AND {f} != ''")).scalar()
    print(f"  {f:<25} {c:>4}/{dv2} ({c/dv2*100:.1f}%)")

s.close()

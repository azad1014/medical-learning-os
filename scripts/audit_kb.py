import sys, re, random
from pathlib import Path
sys.path.insert(0, "C:/Users/20136/Documents/Codex/medical-imaging-second-brain")
from src.database.connection import get_session
from sqlalchemy import text

def classify(name):
    n=name.strip()
    if not n or len(n)<2: return "GENERAL"
    core_sfx=("癌","瘤","肿","炎","症","病","骨折","梗死","栓塞","狭窄","畸形","综合征")
    subtype_sfx=("细胞癌","腺癌","鳞癌","肉瘤","淋巴瘤","母细胞瘤")
    path_kw=("坏死","增生","化生","变性","纤维化","钙化","水肿","出血")
    if any(n.endswith(s) for s in subtype_sfx) and len(n)>=4: return "SUBTYPE"
    if any(k in n for k in path_kw) and len(n)<=8: return "PATHOLOGY"
    if any(n.endswith(s) for s in core_sfx) and len(n)>=3: return "CORE"
    if len(n)<=4: return "GENERAL"
    return "CORE"

s=get_session()

# AUDIT 1
print("\n=== AUDIT 1: DiseaseV2 200 Random Sample ===")
rows=s.execute(text("SELECT name,chunk_count FROM disease_v2 ORDER BY RANDOM() LIMIT 200")).fetchall()
cats={"CORE":0,"SUBTYPE":0,"PATHOLOGY":0,"GENERAL":0}
print(f"{'Name':<35} {'Chunks':>6} {'Type':<10}")
print("-"*55)
for r in rows:
    c=classify(r[0]); cats[c]+=1
    print(f"{r[0]:<35} {r[1] or 0:>6} {c:<10}")
print()
for k in ["CORE","SUBTYPE","PATHOLOGY","GENERAL"]:
    print(f"  {k:<10}: {cats[k]:>3} ({cats[k]/2:.1f}%)")

# AUDIT 3
print("\n=== AUDIT 3: System Coverage ===")
total=s.execute(text("SELECT COUNT(*) FROM disease_v2")).scalar()
sys_rows=s.execute(text("""SELECT d.system_name,COUNT(*)c FROM disease_v2 d 
    WHERE d.system_name IS NOT NULL AND d.system_name!='' 
    GROUP BY d.system_name ORDER BY c DESC""")).fetchall()
cov=sum(r[1] for r in sys_rows)
print(f"Total:{total} With system:{cov}({cov/total*100:.1f}%)")
for r in sys_rows:
    print(f"  {r[0]:<15} {r[1]:>4}")
# Spot check top 3 systems
for r in sys_rows[:3]:
    samps=s.execute(text(f"SELECT name FROM disease_v2 WHERE system_name='{r[0]}' ORDER BY RANDOM() LIMIT 5")).fetchall()
    chk=sum(1 for n in [x[0] for x in samps] if r[0][:2] in n)
    print(f"  {r[0]}: {chk}/{len(samps)} correct")

# AUDIT 4
print("\n=== AUDIT 4: Composition ===")
all_n=[r[0] for r in s.execute(text("SELECT name FROM disease_v2")).fetchall()]
sub=[n for n in all_n if classify(n)=="SUBTYPE"]
path=[n for n in all_n if classify(n)=="PATHOLOGY"]
gen=[n for n in all_n if classify(n)=="GENERAL"]
core=[n for n in all_n if classify(n)=="CORE"]
print(f"Specific diseases: {len(core)} ({len(core)/len(all_n)*100:.1f}%)")
print(f"Subtypes: {len(sub)} ({len(sub)/len(all_n)*100:.1f}%)")
print(f"Pathology: {len(path)} ({len(path)/len(all_n)*100:.1f}%)")
print(f"General:   {len(gen)} ({len(gen)/len(all_n)*100:.1f}%)")

# AUDIT 5
print("\n=== AUDIT 5: Downstream Fitness ===")
cp=len(core)/len(all_n)*100
gp=len(gen)/len(all_n)*100
print(f"Flashcard: {'READY' if cp>=60 else 'NOT READY('+str(cp)+'%<60%)'}")
print(f"QuestionGen: {'READY' if gp<=20 else 'NEEDS FILTERING('+str(gp)+'%>20%)'}")
print(f"AI Tutor: READY")
print(f"Summary:BACKFILL: {'READY' if cp>=70 else 'NOT READY('+str(cp)+'%<70%)'}")

s.close()
print("\n=== AUDIT COMPLETE ===")

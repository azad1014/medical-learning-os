import sys
sys.path.insert(0, "C:/Users/20136/Documents/Codex/medical-imaging-second-brain")
from src.database.connection import get_session
from sqlalchemy import text
s = get_session()

CORE = {"癌","瘤","肿","炎","症","病","骨折","梗死","栓塞","狭窄","畸形","综合征"}
PATH = ["坏死","增生","化生","变性","纤维化","钙化","水肿","出血","感染"]
SUBT = ("细胞癌","腺癌","鳞癌","肉瘤","淋巴瘤","母细胞瘤")

def cls(name):
    if any(name.endswith(s) for s in SUBT) and len(name)>=4: return "SUBTYPE"
    if any(k in name for k in PATH) and len(name)<=10: return "PATHOLOGY"
    if any(name.endswith(s) for s in CORE) and len(name)>=2: return "CORE"
    if len(name)<=4: return "GENERAL"
    return "CORE"

total = s.execute(text("SELECT count(1) FROM disease_v2")).scalar()
print("=== PHASE 3: 重建后验收 ===")
print(f"DiseaseV2 总数: {total}")

# Check 41 trauma entries removed
trauma = ["外伤","损伤","创伤","挫伤","灼伤","脊髓损伤","胸部外伤","腹部外伤","喉外伤","面部外伤",
          "严重外伤","眼外伤","脊柱外伤","救死扶伤","神经损伤","血管损伤","组织损伤","软组织损伤","轻微外伤"]
still_in = [n for n in trauma if s.execute(text(f"SELECT count(1) FROM disease_v2 WHERE name='{n}'")).scalar()]
print(f"创伤条目残留: {len(still_in)}/{len(trauma)}")
for n in still_in: print(f"  ⚠️ {n}")

# Check 17 organ+trauma entries preserved
organ_trauma = ["脑外伤","肝损伤","肺挫伤","肺撕裂伤","肾损伤","颅脑损伤","脑挫伤","脑挫裂伤",
                "脑损伤","骨挫伤","关节软骨损伤","子宫缺血性损伤","弥漫性肺泡损伤","颅脑外伤",
                "距腓前韧带损伤","肺挫伤与肺撕裂伤","骨骼创伤"]
missing = [n for n in organ_trauma if not s.execute(text(f"SELECT count(1) FROM disease_v2 WHERE name='{n}'")).scalar()]
print(f"\n器官伤类保留: {len(organ_trauma)-len(missing)}/{len(organ_trauma)}")
for n in missing: print(f"  ⚠️ 缺失: {n}")

# Random 100 sample
print(f"\n随机100条抽样分类:")
rows = s.execute(text("SELECT name FROM disease_v2 ORDER BY RANDOM() LIMIT 100")).fetchall()
cnt = {"CORE":0,"SUBTYPE":0,"PATHOLOGY":0,"GENERAL":0}
for r in rows:
    c = cls(r[0]); cnt[c] += 1
for k,v in cnt.items():
    print(f"  {k}: {v} ({v}%)")

# PHASE 4: System coverage
print("\n=== PHASE 4: 系统树验证 ===")
with_sys = s.execute(text("SELECT count(1) FROM disease_v2 WHERE system_name IS NOT NULL AND system_name != ''")).scalar()
with_org = s.execute(text("SELECT count(1) FROM disease_v2 WHERE organ_name IS NOT NULL AND organ_name != ''")).scalar()
print(f"system覆盖率: {with_sys}/{total} ({with_sys/total*100:.1f}%)")
print(f"organ覆盖率:  {with_org}/{total} ({with_org/total*100:.1f}%)")

# PHASE 5: Downstream check
print("\n=== PHASE 5: 下游兼容性检查 ===")
checks = [
    ("FlashcardGenerator", "src/flashcards/generator.py"),
    ("QuestionGenerator", "src/exams/question_generator.py"),
]
import pathlib
for name, fpath in checks:
    f = pathlib.Path("C:/Users/20136/Documents/Codex/medical-imaging-second-brain") / fpath
    if f.exists():
        code = f.read_text(encoding="utf-8")
        reads_v2 = "disease_v2" in code or "DiseaseV2" in code
        reads_old = "Disease" in code and "disease" in code and not reads_v2
        print(f"{name}: {'兼容 DiseaseV2' if reads_v2 else '仅兼容旧 Disease 表' if reads_old else '未识别'}")
    else:
        print(f"{name}: 文件不存在")

s.close()

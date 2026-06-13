import sys
sys.path.insert(0, "C:/Users/20136/Documents/Codex/medical-imaging-second-brain")
from src.database.connection import get_session
from sqlalchemy import text
s = get_session()

CORE_SFX = {"癌","瘤","肿","炎","症","病","骨折","梗死","栓塞","狭窄","畸形","综合征"}
SUB_SFX = ("细胞癌","腺癌","鳞癌","肉瘤","淋巴瘤","母细胞瘤","细胞瘤","纤维瘤","脂肪瘤")
PATH_KW = ("坏死","增生","化生","变性","纤维化","钙化","水肿","出血","感染","硬化")
ORGANS = {"肺":"呼吸","肝":"消化","肾":"泌尿","胃":"消化","肠":"消化","脑":"神经","心":"循环",
           "骨":"运动","胆":"消化","胰":"消化","脾":"消化","乳":"生殖","宫":"生殖","卵":"生殖",
           "脊":"运动","胸":"呼吸","腹":"消化","睾":"生殖","甲":"内分泌","肾上":"内分泌"}
FRAGMENT_PREFIXES = ("一些","不能","以进","之间","也有","也已","也已用","二维","也要","也用于",
                      "也可","也有利","于器","仍需要","代表它们","以明","例如","像上","了肝",
                      "对于","备引","当对","组标本","入手","的多","化不","当腹","用于","见于",
                      "提示","像上","了肝","侵入","这些","是更","的软","及其","者视")
FRAGMENT_SUFFIXES = ("的病","的疾","的方法","的标","的肿","的囊","的影","的狭","的梗")
FRAGMENT_FULL = frozenset({"为肿瘤","在肿瘤","一些疾病","一些病","与癌","与恶性肿",
    "不能误认为是病","之间或组织与病","且肿","诊为","为肿瘤","自觉症","于疾病",
    "一些症状","两性畸形为异常","从腹部肿","复旦大学附属肿","多能明确脑动脉瘤"})

rows = s.execute(text("SELECT name FROM disease_v2")).fetchall()
results = {}
for r in rows:
    n = r[0]
    # SUBTYPE
    if any(n.endswith(s) for s in SUB_SFX):
        results[n] = "SUBTYPE"
        continue
    # PATHOLOGY
    if any(k in n for k in PATH_KW) and len(n) <= 12:
        results[n] = "PATHOLOGY"
        continue
    # CORE: has organ
    has_organ = any(o in n for o in ORGANS)
    has_sfx = any(n.endswith(s) for s in CORE_SFX)
    if has_organ and has_sfx:
        results[n] = "CORE"
        continue
    if has_organ and len(n) <= 6:
        results[n] = "CORE"
        continue
    # CATEGORY: suffix but no organ
    if has_sfx or has_organ:
        results[n] = "CATEGORY"
        continue
    results[n] = "CATEGORY"

# Refine CATEGORY into VALID_CATEGORY vs TEXT_FRAGMENT
for n in list(results.keys()):
    if results[n] != "CATEGORY":
        continue
    is_fragment = False
    if n in FRAGMENT_FULL:
        is_fragment = True
    if any(n.startswith(p) for p in FRAGMENT_PREFIXES):
        is_fragment = True
    if any(n.endswith(s) for s in FRAGMENT_SUFFIXES):
        is_fragment = True
    results[n] = "TEXT_FRAGMENT" if is_fragment else "VALID_CATEGORY"

# Print report
from collections import Counter
cnt = Counter(results.values())
total = len(results)

order = ["CORE","SUBTYPE","PATHOLOGY","VALID_CATEGORY","TEXT_FRAGMENT"]
print("# DiseaseV2 最终分类报告")
print(f"\n## 总体统计")
print(f"| 分类 | 数量 | 占比 | 说明 |")
print(f"|------|------|------|------|")
for k in order:
    pct = cnt[k]/total*100
    desc = {"CORE":"核心疾病，含器官名","SUBTYPE":"病理亚型","PATHOLOGY":"病理过程",
            "VALID_CATEGORY":"有学术价值的泛化概念","TEXT_FRAGMENT":"无意义文本碎片"}[k]
    print(f"| {k} | {cnt[k]} | {pct:.1f}% | {desc} |")
print(f"| **总** | **{total}** | 100% | |")

for cat in order:
    items = [n for n,c in results.items() if c==cat]
    print(f"\n## {cat} 示例（10 条）")
    for n in sorted(items)[:10]:
        print(f"- {n}")
    if len(items) > 10:
        print(f"  ...共 {len(items)} 条")

# VALID_CATEGORY analysis
vc = [n for n,c in results.items() if c=="VALID_CATEGORY"]
print(f"\n## VALID_CATEGORY 详细分析")
print(f"总数: {len(vc)}")
for n in sorted(vc)[:40]:
    print(f"- {n}")

# TEXT_FRAGMENT analysis  
tf = [n for n,c in results.items() if c=="TEXT_FRAGMENT"]
print(f"\n## TEXT_FRAGMENT 详细分析")
print(f"总数: {len(tf)}")
for n in sorted(tf):
    print(f"- {n}")

s.close()

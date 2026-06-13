import sys; sys.path.insert(0,".")
from src.database.connection import get_session, init_db
from sqlalchemy import text
init_db(); s=get_session()
# Check if level field exists
cols = s.execute(text("PRAGMA table_info(disease_v2)")).fetchall()
for c in cols:
    print(f"  {c[1]} ({c[2]})")
print()

# Check level values
levels = s.execute(text("SELECT DISTINCT level FROM disease_v2")).fetchall()
print("Level values:", [r[0] for r in levels])

# Count per level
for r in levels:
    cnt = s.execute(text(f"SELECT COUNT(*) FROM disease_v2 WHERE level='{r[0]}'")).scalar()
    print(f"  {r[0]}: {cnt}")

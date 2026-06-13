"""清理数据库：删除个人用户数据，保留系统数据用于分享"""
import sqlite3, os, shutil
from pathlib import Path
db_path = Path("data/medical_imaging.db")
if not db_path.exists():
    print(f"数据库未找到: {db_path}")
    print("请确认路径，或直接运行 streamlit run app.py 后重试")
    exit(1)
clean_path = db_path.parent / "medical_imaging_clean.db"
shutil.copy2(db_path, clean_path)
print(f"已拷贝数据库到: {clean_path}")
conn = sqlite3.connect(str(clean_path))
c = conn.cursor()
tables = [
    ("wrong_questions", "DELETE FROM wrong_questions"),
    ("review_schedule", "DELETE FROM review_schedule"),
]
for table, sql in tables:
    try:
        c.execute(sql)
        print(f"  已清理 {table}")
    except Exception as e:
        print(f"  跳过 {table}: {e}")
conn.commit()
conn.close()
print("\n清理完成！系统数据（疾病库/闪卡/试题/系统树）已保留")
print(f"\n分享用数据库: {clean_path}")
print("将 clean.db 改为 medical_imaging.db 覆盖原文件即可交给他人使用")

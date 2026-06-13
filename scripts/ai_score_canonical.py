"""AI 批量评分经典疾病

用法: D:\python.exe scripts\ai_score_canonical.py
"""
import sys, os
sys.path.insert(0, "C:/Users/20136/Documents/Codex/medical-imaging-second-brain")
os.chdir("C:/Users/20136/Documents/Codex/medical-imaging-second-brain")
from src.database.connection import init_db, get_session
from src.extraction import CanonicalDiseaseFilter
from src.llm.service import LLMService
from src.llm.deepseek import DeepSeekProvider
from src.config.settings import settings
from loguru import logger
import argparse

parser = argparse.ArgumentParser()
parser.add_argument("--batch-size", type=int, default=50, help="每批数量")
args = parser.parse_args()

logger.info("=== AI 经典疾病评分 ===")
init_db()
session = get_session()
llm = LLMService(provider=DeepSeekProvider(api_key=settings.deepseek_api_key))
filter_svc = CanonicalDiseaseFilter(session)
stats = filter_svc.ai_score_batch(llm_service=llm, batch_size=args.batch_size)
print(f"AI评分完成: {stats['total']} 条, {stats['api_calls']} 次API调用, {stats['promoted']} 条提升为核心")
session.close()

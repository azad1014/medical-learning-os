"""UI状态持久化 - 跨重启保持闪卡/试题进度"""
import json
from src.database.models import WrongQuestion

def save_state(session, key: str, value):
    """保存状态到WrongQuestion表"""
    try:
        entry = session.query(WrongQuestion).filter(
            WrongQuestion.question_source == "__ui_state__",
            WrongQuestion.user_answer == key
        ).first()
        if entry:
            entry.correct_answer = json.dumps(value, ensure_ascii=False)
        else:
            session.add(WrongQuestion(
                question_text="__ui_state__",
                correct_answer=json.dumps(value, ensure_ascii=False),
                user_answer=key,
                question_source="__ui_state__",
                disease=""
            ))
        session.commit()
    except Exception as e:
        print(f"save_state error: {e}")

def load_state(session, key: str, default=None):
    """从WrongQuestion读取状态"""
    try:
        entry = session.query(WrongQuestion).filter(
            WrongQuestion.question_source == "__ui_state__",
            WrongQuestion.user_answer == key
        ).first()
        if entry:
            return json.loads(entry.correct_answer)
    except:
        pass
    return default

"""数据库连接与会话管理"""

from __future__ import annotations

from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from src.config.settings import settings
from src.database.models import Base


def get_engine():
    """创建并返回数据库引擎"""
    engine = create_engine(
        settings.db_url,
        echo=False,  # 生产环境关闭SQL日志
        connect_args={"check_same_thread": False} if "sqlite" in settings.db_url else {},
    )

    # SQLite 性能优化
    if "sqlite" in settings.db_url:
        @event.listens_for(engine, "connect")
        def set_sqlite_pragma(dbapi_connection, connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA synchronous=NORMAL")
            cursor.execute("PRAGMA cache_size=-64000")  # 64MB
            cursor.close()

    return engine


def init_db(engine=None):
    """初始化数据库：创建所有表"""
    if engine is None:
        engine = get_engine()
    Base.metadata.create_all(engine)


def get_session(engine=None) -> Session:
    """获取一个新的数据库会话"""
    if engine is None:
        engine = get_engine()
    session_factory = sessionmaker(bind=engine)
    return session_factory()

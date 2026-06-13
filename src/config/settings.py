"""应用配置管理模块

基于 pydantic-settings，支持从 .env 文件和环境变量读取配置。
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """应用全局配置"""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # ----- 路径配置 -----
    project_root: Path = Path(__file__).resolve().parent.parent.parent
    upload_dir: Path = project_root / "uploads"
    database_dir: Path = project_root / "database"
    log_dir: Path = project_root / "logs"
    export_dir: Path = project_root / "exports"

    # ----- DeepSeek API -----
    deepseek_api_key: str = ""
    deepseek_base_url: str = "https://api.deepseek.com"
    deepseek_chat_model: str = "deepseek-v4-flash"
    deepseek_reasoning_model: str = "deepseek-v4-pro"

    # ----- 数据库 -----
    database_url: str = ""

    @property
    def db_url(self) -> str:
        """获取数据库连接URL"""
        if self.database_url:
            return self.database_url
        self.database_dir.mkdir(parents=True, exist_ok=True)
        db_path = self.database_dir / "medical_brain.db"
        return f"sqlite:///{db_path.as_posix()}"

    def ensure_dirs(self) -> None:
        """确保所有数据目录存在"""
        for dir_path in [self.upload_dir, self.database_dir, self.log_dir, self.export_dir]:
            dir_path.mkdir(parents=True, exist_ok=True)


# 全局单例
settings = Settings()

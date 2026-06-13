"""Embedding 服务

使用 BGE-M3 模型生成文本向量。
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Optional

from loguru import logger

from src.config.settings import settings


DEFAULT_MODEL = "BAAI/bge-m3"
DEFAULT_DIMENSION = 1024


@dataclass
class EmbeddingResult:
    """嵌入结果"""
    text_count: int = 0
    dimension: int = DEFAULT_DIMENSION
    model_name: str = DEFAULT_MODEL
    processing_time_ms: float = 0.0
    success: bool = False
    error_message: str = ""


class EmbeddingService:
    """文本嵌入服务

    使用 sentence-transformers 加载 BGE-M3 模型生成 Embedding。
    模型在首次使用时自动下载。
    """

    def __init__(self, model_name: str = DEFAULT_MODEL):
        self._model_name = model_name
        self._model = None
        self._dimension = DEFAULT_DIMENSION

    @property
    def model_name(self) -> str:
        return self._model_name

    @property
    def dimension(self) -> int:
        return self._dimension

    def _load_model(self):
        """加载 Embedding 模型（延迟加载）"""
        if self._model is not None:
            return

        try:
            from sentence_transformers import SentenceTransformer
            logger.info(f"正在加载 Embedding 模型: {self._model_name}")
            self._model = SentenceTransformer(self._model_name, trust_remote_code=True)
            # BGE-M3 维度为 1024
            self._dimension = self._model.get_sentence_embedding_dimension()
            logger.info(f"模型加载完成，维度: {self._dimension}")
        except ImportError:
            raise ImportError(
                "sentence-transformers 未安装。请运行: "
                "pip install sentence-transformers"
            )
        except Exception as e:
            logger.error(f"模型加载失败: {e}")
            raise

    def embed(self, texts: list[str]) -> list[list[float]]:
        """批量生成文本 Embedding"""
        start_time = time.time()
        self._load_model()

        if not texts:
            logger.warning("输入文本列表为空")
            return []

        try:
            embeddings = self._model.encode(
                texts,
                normalize_embeddings=True,
                show_progress_bar=False,
                batch_size=32,
            )
            elapsed = (time.time() - start_time) * 1000
            logger.info(f"生成 {len(texts)} 个 Embedding，耗时 {elapsed:.0f}ms")
            return embeddings.tolist()
        except Exception as e:
            logger.error(f"Embedding 生成失败: {e}")
            raise

    def embed_one(self, text: str) -> list[float]:
        """生成单个文本的 Embedding"""
        embeddings = self.embed([text])
        return embeddings[0] if embeddings else []

    def compute_embedding_result(
        self, texts: list[str]
    ) -> EmbeddingResult:
        """生成 Embedding 并返回结果对象"""
        start_time = time.time()
        result = EmbeddingResult(
            text_count=len(texts),
            model_name=self._model_name,
        )

        try:
            self.embed(texts)
            result.success = True
        except Exception as e:
            result.success = False
            result.error_message = str(e)

        result.processing_time_ms = (time.time() - start_time) * 1000
        return result

    @staticmethod
    def is_model_available() -> bool:
        """检查模型是否可用（不实际加载）"""
        try:
            from sentence_transformers import SentenceTransformer
            return True
        except ImportError:
            return False

    @staticmethod
    def get_mock_embedding(dimension: int = DEFAULT_DIMENSION) -> list[float]:
        """生成模拟 Embedding（用于测试）"""
        import random
        random.seed(42)
        vec = [random.uniform(-0.1, 0.1) for _ in range(dimension)]
        norm = sum(x * x for x in vec) ** 0.5
        return [x / norm for x in vec]

    @staticmethod
    def get_mock_embeddings(
        count: int, dimension: int = DEFAULT_DIMENSION
    ) -> list[list[float]]:
        """生成批量模拟 Embedding"""
        import random
        random.seed(42)
        embeddings = []
        for _ in range(count):
            vec = [random.uniform(-0.1, 0.1) for _ in range(dimension)]
            norm = sum(x * x for x in vec) ** 0.5
            embeddings.append([x / norm for x in vec])
        return embeddings

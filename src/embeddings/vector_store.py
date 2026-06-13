"""向量数据库服务

基于 ChromaDB 的持久化向量存储。
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

from loguru import logger

from src.config.settings import settings
from src.embeddings.embedding_service import EmbeddingService, DEFAULT_MODEL


COLLECTION_NAME = "medical_chunks"


@dataclass
class VectorStoreStats:
    """向量库统计"""
    total_vectors: int = 0
    collection_name: str = COLLECTION_NAME
    embedding_model: str = DEFAULT_MODEL
    embedding_dimension: int = 1024
    db_size_mb: float = 0.0
    db_path: str = ""


@dataclass
class SearchResult:
    """检索结果"""
    chunks: list[dict[str, Any]] = field(default_factory=list)
    query_text: str = ""
    total_results: int = 0
    search_time_ms: float = 0.0


class VectorStoreService:
    """向量数据库服务"""

    def __init__(
        self,
        persist_dir: Optional[Path] = None,
        collection_name: str = COLLECTION_NAME,
        embedding_service: Optional[EmbeddingService] = None,
    ):
        self._persist_dir = Path(persist_dir) if persist_dir else settings.project_root / "vector_db"
        self._persist_dir.mkdir(parents=True, exist_ok=True)
        self._collection_name = collection_name
        self._embedding_service = embedding_service or EmbeddingService()
        self._client = None
        self._collection = None

    def _init_client(self):
        """初始化 ChromaDB 客户端"""
        try:
            import chromadb
            self._client = chromadb.PersistentClient(path=str(self._persist_dir))
            self._collection = self._client.get_or_create_collection(
                name=self._collection_name,
                metadata={"hnsw:space": "cosine"},
            )
            count = self._collection.count()
            logger.info(f"ChromaDB: {self._collection_name} ({count} 向量)")
        except ImportError:
            raise ImportError("chromadb 未安装")
        except Exception as e:
            logger.error(f"ChromaDB 初始化失败: {e}")
            raise

    @property
    def collection(self):
        if self._collection is None:
            self._init_client()
        return self._collection

    # ── 添加 ──

    def add_chunks(self, chunks, embeddings=None):
        if not chunks:
            return 0
        if embeddings is None:
            texts = [c["text"] for c in chunks]
            embeddings = self._embedding_service.embed(texts)
        ids = [c["id"] for c in chunks]
        docs = [c["text"] for c in chunks]
        metas = [c.get("metadata", {}) for c in chunks]
        self.collection.add(ids=ids, embeddings=embeddings, documents=docs, metadatas=metas)
        return len(chunks)

    def add_chunk_from_db(self, chunk_record, embedding=None):
        chunk_id = f"chunk_{chunk_record.id}"
        text = chunk_record.text_content or ""
        if not text.strip():
            return ""
        if embedding is None:
            embedding = self._embedding_service.embed_one(text)
        metadata = {
            "chunk_id": chunk_record.chunk_id,
            "pdf_document_id": chunk_record.pdf_document_id,
            "chapter": chunk_record.chapter or "",
            "system": chunk_record.system or "",
            "disease": chunk_record.disease or "",
            "page_start": chunk_record.page_start,
            "page_end": chunk_record.page_end,
            "source_pdf": chunk_record.pdf_document.filename
            if chunk_record.pdf_document else "",
        }
        self.collection.add(ids=[chunk_id], embeddings=[embedding], documents=[text], metadatas=[metadata])
        return chunk_id

    def add_all_chunks_from_db(self, session):
        from src.database.models import Chunk
        chunks = session.query(Chunk).all()
        total = 0
        for i in range(0, len(chunks), 50):
            batch = chunks[i : i + 50]
            texts = [c.text_content or "" for c in batch]
            if not any(t.strip() for t in texts):
                continue
            embeddings = self._embedding_service.embed(texts)
            records = []
            for j, c in enumerate(batch):
                src = c.pdf_document.filename if c.pdf_document else ""
                records.append({
                    "id": f"chunk_{c.id}",
                    "text": c.text_content or "",
                    "metadata": {
                        "chunk_id": c.chunk_id,
                        "pdf_document_id": c.pdf_document_id,
                        "chapter": c.chapter or "",
                        "system": c.system or "",
                        "disease": c.disease or "",
                        "page_start": c.page_start,
                        "page_end": c.page_end,
                        "source_pdf": src,
                    },
                })
            self.collection.add(
                ids=[r["id"] for r in records],
                embeddings=embeddings,
                documents=[r["text"] for r in records],
                metadatas=[r["metadata"] for r in records],
            )
            total += len(records)
        logger.info(f"已添加 {total} 个向量")
        return total

    # ── 检索 ──

    def search(self, query, k=10, where=None):
        start = time.time()
        result = SearchResult(query_text=query)
        qe = self._embedding_service.embed_one(query)
        try:
            resp = self.collection.query(query_embeddings=[qe], n_results=min(k, self.count()), where=where)
            if resp.get("ids") and resp["ids"][0]:
                for i in range(len(resp["ids"][0])):
                    result.chunks.append({
                        "id": resp["ids"][0][i],
                        "text": (resp.get("documents") or [None])[0][i] if resp.get("documents") else "",
                        "metadata": (resp.get("metadatas") or [None])[0][i] if resp.get("metadatas") else {},
                        "distance": (resp.get("distances") or [None])[0][i] if resp.get("distances") else 0.0,
                    })
            result.total_results = len(result.chunks)
        except Exception as e:
            logger.error(f"检索失败: {e}")
            raise
        result.search_time_ms = (time.time() - start) * 1000
        return result

    def search_random(self, k=5):
        total = self.count()
        if total == 0:
            return SearchResult()
        resp = self.collection.get(limit=k)
        result = SearchResult(query_text="随机样本", total_results=len(resp["ids"]))
        for i in range(len(resp["ids"])):
            result.chunks.append({
                "id": resp["ids"][i],
                "text": (resp.get("documents") or [""])[i] if resp.get("documents") else "",
                "metadata": (resp.get("metadatas") or [{}])[i] if resp.get("metadatas") else {},
                "distance": 0.0,
            })
        return result

    # ── 管理 ──

    def count(self):
        try:
            return self.collection.count()
        except Exception:
            return 0

    def get_stats(self):
        total = self.count()
        db_size = 0.0
        if self._persist_dir.exists():
            for f in self._persist_dir.rglob("*"):
                if f.is_file():
                    db_size += f.stat().st_size
        return VectorStoreStats(
            total_vectors=total,
            db_size_mb=round(db_size / (1024 * 1024), 2),
            db_path=str(self._persist_dir),
        )

    def rebuild(self, session):
        self.reset()
        return self.add_all_chunks_from_db(session)

    def reset(self):
        try:
            self._client.delete_collection(self._collection_name)
        except Exception:
            pass
        self._collection = None

    def close(self):
        self._client = None
        self._collection = None

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

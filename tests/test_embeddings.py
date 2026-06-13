"""Embedding 和 VectorStore 测试"""

from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

import pytest

from src.embeddings.embedding_service import EmbeddingService
from src.embeddings.vector_store import VectorStoreService, SearchResult, VectorStoreStats


class TestEmbeddingService:
    """Embedding 服务测试（使用 mock）"""

    def test_mock_embedding_dimension(self):
        vec = EmbeddingService.get_mock_embedding(1024)
        assert len(vec) == 1024

    def test_mock_embedding_normalized(self):
        vec = EmbeddingService.get_mock_embedding(1024)
        norm = sum(x * x for x in vec) ** 0.5
        assert abs(norm - 1.0) < 0.001

    def test_mock_embeddings_count(self):
        vecs = EmbeddingService.get_mock_embeddings(5)
        assert len(vecs) == 5
        for v in vecs:
            assert len(v) == 1024

    def test_mock_deterministic(self):
        v1 = EmbeddingService.get_mock_embedding(1024)
        v2 = EmbeddingService.get_mock_embedding(1024)
        assert v1 == v2  # Same seed = same result

    def test_is_model_available(self):
        # Should return True if sentence-transformers is installed
        result = EmbeddingService.is_model_available()
        assert isinstance(result, bool)

    def test_embed_one_constant(self):
        vec = EmbeddingService.get_mock_embedding(64)
        assert len(vec) == 64


class TestVectorStoreService:
    """VectorStore 服务测试（mock ChromaDB）"""

    @pytest.fixture
    def mock_chromadb(self):
        """Mock ChromaDB 客户端"""
        with patch("chromadb.PersistentClient") as mock:
            mock_collection = MagicMock()
            mock_collection.count.return_value = 42
            mock_collection.get.return_value = {
                "ids": ["chunk_1", "chunk_2"],
                "documents": ["doc1", "doc2"],
                "metadatas": [{"disease": "肺癌"}, {"disease": "肺炎"}],
            }
            mock_collection.query.return_value = {
                "ids": [["chunk_5", "chunk_3"]],
                "documents": [["result text 1", "result text 2"]],
                "metadatas": [[{"disease": "脑梗死"}, {"disease": "肺癌"}]],
                "distances": [[0.15, 0.32]],
            }
            mock_instance = MagicMock()
            mock_instance.get_or_create_collection.return_value = mock_collection
            mock.return_value = mock_instance
            yield mock_collection

    def test_initialization(self, mock_chromadb):
        vs = VectorStoreService(persist_dir="/tmp/test_vec")
        vs._client = MagicMock()
        vs._collection = mock_chromadb
        assert vs.count() == 42

    def test_get_stats(self, mock_chromadb):
        vs = VectorStoreService(persist_dir="/tmp/test_vec")
        vs._client = MagicMock()
        vs._collection = mock_chromadb
        stats = vs.get_stats()
        assert stats.total_vectors == 42

    def test_search(self, mock_chromadb):
        vs = VectorStoreService(persist_dir="/tmp/test_vec")
        vs._client = MagicMock()
        vs._collection = mock_chromadb
        vs._embedding_service = MagicMock()
        vs._embedding_service.embed_one.return_value = [0.1] * 1024

        result = vs.search("肺癌CT表现")
        assert result.total_results == 2
        assert "脑梗死" in str(result.chunks[0])
        assert "肺癌" in str(result.chunks[1])

    def test_search_random(self, mock_chromadb):
        vs = VectorStoreService(persist_dir="/tmp/test_vec")
        vs._client = MagicMock()
        vs._collection = mock_chromadb

        result = vs.search_random(k=2)
        assert result.total_results == 2
        assert result.chunks[0]["id"] == "chunk_1"

    def test_add_chunks(self, mock_chromadb):
        vs = VectorStoreService(persist_dir="/tmp/test_vec")
        vs._client = MagicMock()
        vs._collection = mock_chromadb
        vs._embedding_service = MagicMock()
        vs._embedding_service.embed.return_value = [[0.1] * 1024, [0.2] * 1024]

        chunks = [
            {"id": "c1", "text": "肺癌CT表现", "metadata": {"disease": "肺癌"}},
            {"id": "c2", "text": "肺炎X线表现", "metadata": {"disease": "肺炎"}},
        ]
        count = vs.add_chunks(chunks)
        assert count == 2
        mock_chromadb.add.assert_called_once()

    def test_reset(self, mock_chromadb):
        vs = VectorStoreService(persist_dir="/tmp/test_vec")
        mock_client = MagicMock()
        vs._client = mock_client
        vs._collection = mock_chromadb
        vs.reset()
        mock_client.delete_collection.assert_called_once_with("medical_chunks")
        assert vs._collection is None

    def test_empty_search(self, mock_chromadb):
        vs = VectorStoreService(persist_dir="/tmp/test_vec")
        vs._client = MagicMock()
        mock_empty = MagicMock()
        mock_empty.count.return_value = 0
        vs._collection = mock_empty

        result = vs.search_random(k=5)
        assert result.total_results == 0


class TestVectorStoreStats:
    """统计数据测试"""

    def test_default_stats(self):
        stats = VectorStoreStats()
        assert stats.total_vectors == 0
        assert stats.db_size_mb == 0.0

    def test_custom_stats(self):
        stats = VectorStoreStats(total_vectors=100, db_size_mb=2.5, embedding_model="bge-m3")
        assert stats.total_vectors == 100
        assert stats.db_size_mb == 2.5
        assert "bge-m3" in stats.embedding_model


class TestSearchResult:
    """检索结果测试"""

    def test_empty_result(self):
        r = SearchResult()
        assert r.total_results == 0
        assert len(r.chunks) == 0

    def test_result_with_data(self):
        r = SearchResult(
            query_text="肺癌", total_results=1,
            chunks=[{"id": "c1", "text": "肺癌CT表现", "metadata": {"disease": "肺癌"}}],
        )
        assert r.total_results == 1
        assert r.chunks[0]["id"] == "c1"
        assert "CT" in r.chunks[0]["text"]

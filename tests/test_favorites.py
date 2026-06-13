"""收藏夹测试"""
import json, pathlib, tempfile
import pytest
from sqlalchemy import create_engine; from sqlalchemy.orm import Session
from src.database.models import Base, Favorite
from src.favorites.favorites_service import FavoritesService, FAVORITE_TAGS, AIRecommendation

@pytest.fixture
def db():
    e = create_engine("sqlite:///:memory:",connect_args={"check_same_thread":False})
    Base.metadata.create_all(e); s = Session(bind=e); yield s; s.close()

class TestFavoritesService:
    def test_add_favorite(self, db):
        f = FavoritesService.add(db, "disease", "肺癌", tag="必考")
        assert f.favorite_id > 0; assert f.tag == "必考"
    def test_delete_favorite(self, db):
        f = FavoritesService.add(db, "disease", "test")
        assert FavoritesService.delete(db, f.favorite_id)
        assert len(FavoritesService.get_all(db)) == 0
    def test_get_all(self, db):
        FavoritesService.add(db, "disease", "A"); FavoritesService.add(db, "sign", "B")
        assert len(FavoritesService.get_all(db)) == 2
    def test_filter_by_tag(self, db):
        FavoritesService.add(db, "disease", "A", tag="必考")
        FavoritesService.add(db, "sign", "B", tag="易混淆")
        assert len(FavoritesService.get_all(db, tag="必考")) == 1
    def test_filter_by_type(self, db):
        FavoritesService.add(db, "disease", "A"); FavoritesService.add(db, "sign", "B")
        assert len(FavoritesService.get_all(db, ftype="disease")) == 1
    def test_search(self, db):
        FavoritesService.add(db, "disease", "肺癌CT表现"); FavoritesService.add(db, "sign", "肺炎X线")
        assert len(FavoritesService.search(db, "肺癌")) >= 1
    def test_search_returns_empty(self, db):
        assert len(FavoritesService.search(db, "不存在")) == 0
    def test_get_stats(self, db):
        FavoritesService.add(db, "disease", "A", tag="必考")
        FavoritesService.add(db, "sign", "B", tag="易混淆")
        stats = FavoritesService.get_stats(db)
        assert stats["total"] == 2; assert stats["by_tag"]["必考"] == 1
    def test_export_csv(self, db, tmp_path):
        FavoritesService.add(db, "disease", "肺癌")
        fp = FavoritesService.export_csv(db, tmp_path/"test.csv")
        assert fp.exists(); assert "肺癌" in fp.read_text(encoding="utf-8-sig")
    def test_export_json(self, db, tmp_path):
        FavoritesService.add(db, "disease", "脑梗死")
        fp = FavoritesService.export_json(db, tmp_path/"test.json")
        data = json.loads(fp.read_text(encoding="utf-8"))
        assert len(data) == 1; assert data[0]["title"] == "脑梗死"
    def test_mock_favorites(self):
        mocks = FavoritesService.get_mock_favorites()
        assert len(mocks) >= 5
    def test_load_mock(self, db):
        cnt = FavoritesService.load_mock_to_db(db)
        assert db.query(Favorite).count() == cnt
    def test_get_sprint_review(self, db):
        FavoritesService.add(db, "disease", "A", tag="必考")
        FavoritesService.add(db, "sign", "B", tag="易混淆")
        sprint = FavoritesService.get_sprint_review(db)
        assert len(sprint) >= 1
    def test_ai_recommendations_format(self, db):
        recs = FavoritesService.get_ai_recommendations(db)
        assert isinstance(recs, list)
    def test_favorite_tags(self):
        assert "必考" in FAVORITE_TAGS; assert "易混淆" in FAVORITE_TAGS

class TestAIRecommendation:
    def test_default(self):
        r = AIRecommendation(); assert r.priority == 0.0
    def test_with_data(self):
        r = AIRecommendation(title="肺癌", reason="高频", priority=0.9)
        assert r.title == "肺癌"; assert r.priority == 0.9

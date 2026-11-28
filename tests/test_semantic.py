import sqlite3
from zivra.memory.knowledge import Knowledge


class FixtureVectors:
    key = "synthetic-v1"

    def embed(self, texts):
        themes = [("botany", "plants"), ("finance", "money"), ("astronomy", "stars")]
        return [[float(any(t in text for t in theme)) for theme in themes] for text in texts]


def test_cross_document_synonyms_and_reindex(tmp_path):
    store = Knowledge(tmp_path)
    provider = FixtureVectors()
    for term in ("botany", "finance", "astronomy"):
        path = tmp_path / f"{term}.json"
        path.write_text('{"topic":"' + term + '"}')
        doc = store.import_file(path)
        assert store.index_batch(doc, provider) == 1
        assert store.index_batch(doc, provider) == 0
    for query, expected in (("plants", "botany"), ("money", "finance"), ("stars", "astronomy")):
        assert not store.ranked(None, query)
        assert store.ranked(None, query, provider=provider)[0].document == expected + ".json"
    store.import_file(path, doc)
    assert not store.ranked(doc, "stars", provider=provider)


def test_existing_fts_migration(tmp_path):
    store = Knowledge(tmp_path)
    path = tmp_path / "old.md"
    path.write_text("retained")
    doc = store.import_file(path)
    with sqlite3.connect(store.path) as db:
        db.execute("DROP TABLE vector")
        db.execute("PRAGMA user_version=1")
    assert store.ranked(doc, "retained")[0].document == path.name

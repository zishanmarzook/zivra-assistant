import json
import pytest
from zivra.memory.personal import PersonalMemory, Record, extract


def test_consent_review_relevance_and_reset(tmp_path):
    store = PersonalMemory(tmp_path)
    proposal = extract("I prefer Rust.")
    assert not store.state()
    with pytest.raises(PermissionError):
        store.save([proposal])
    store.enable(True)
    store.save([proposal, Record("Note", "Recipes", "Bread uses yeast")])
    assert store.records("Rust")[0][1] == proposal
    with pytest.raises(ValueError):
        store.save([proposal])
    key, _ = store.records("Rust")[0]
    store.save([Record("Project", "App", "Qt desktop", "python")], key)
    assert not store.records("Rust")
    path = tmp_path / "out.json"
    store.export_data(path)
    store.reset()
    assert not store.state()
    store.enable(True)
    assert not store.records()
    store.import_data(path)
    assert len(store.records()) == 2
    store.remove(store.records("Qt")[0][0])
    assert not store.records("Qt")


def test_checkpoint_import_atomic_and_credentials(tmp_path):
    store = PersonalMemory(tmp_path)
    store.enable(True)
    chat = Record("Conversation", "Study", json.dumps([["Topic?", "Geometry"]]))
    with pytest.raises(ValueError):
        store.save([chat, Record("Fact", "Hidden", "password: secret")])
    assert not store.records()
    store.save([chat])
    assert PersonalMemory(tmp_path).records()[0][1] == chat


def test_empty_archive_round_trip_and_database_export_protection(tmp_path):
    store = PersonalMemory(tmp_path)
    store.enable(True)
    path = tmp_path / "empty.json"
    store.export_data(path)
    store.import_data(path)
    with pytest.raises(ValueError):
        store.export_data(store.path)
    assert store.state() and not store.records()

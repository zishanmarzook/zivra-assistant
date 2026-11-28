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


def test_docx_bounded_xml_and_pdf_text(tmp_path):
    from zipfile import ZipFile
    from PySide6.QtGui import QPainter, QPdfWriter
    from PySide6.QtWidgets import QApplication
    import pytest
    app = QApplication.instance() or QApplication([])
    store = Knowledge(tmp_path)
    docx = tmp_path / "example.docx"
    with ZipFile(docx, "w") as file:
        file.writestr("word/document.xml", '<w:t xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">geometry</w:t>')
    doc = store.import_file(docx)
    assert store.search(doc, "geometry")
    with ZipFile(docx, "w") as file:
        file.writestr("word/document.xml", b"<!DOCTYPE bad><bad/>")
    with pytest.raises(ValueError):
        store.import_file(docx, doc)
    assert store.search(doc, "geometry")
    pdf = tmp_path / "example.pdf"
    writer = QPdfWriter(str(pdf))
    painter = QPainter(writer)
    painter.drawText(200, 300, "Geometry with triangles")
    painter.end()
    del writer
    assert store.search(store.import_file(pdf), "triangles")


def test_loopback_embedding_protocol_and_invalid_batch():
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    import json
    from threading import Thread
    import pytest
    from zivra.memory.embeddings import OllamaEmbeddings, pack
    requests = []
    class Handler(BaseHTTPRequestHandler):
        def reply(self, obj):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps(obj).encode())

        def do_GET(self):
            assert self.path == "/api/tags"
            self.reply({"models":[{"name":"local:latest","digest":"test"},
                                  {"name":"alias","digest":"x","remote_host":"remote"}]})

        def do_POST(self):
            assert self.path == "/api/embed"
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            requests.append(body)
            self.reply({"embeddings":[[1, 0]]})

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        provider = OllamaEmbeddings("local:latest", port=server.server_port)
        assert provider.embed(["one"]) == [[1, 0]]
        assert requests[-1] == {"model":"local:latest","input":["one"],"truncate":False}
        with pytest.raises(ValueError):
            provider.embed(["one","two"])
        with pytest.raises(ValueError):
            OllamaEmbeddings("alias", port=server.server_port)
        for bad in ([float("nan")], [0,0], ["secret"]):
            with pytest.raises(ValueError):
                pack(bad)
    finally:
        server.shutdown()
        server.server_close()
        thread.join()

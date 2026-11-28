from pathlib import Path
from time import monotonic
from zivra.memory.embeddings import OllamaEmbeddings
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QFileDialog, QHBoxLayout, QLabel, QLineEdit,
                               QMessageBox, QPlainTextEdit, QPushButton, QSpinBox, QVBoxLayout, QWidget)

from zivra.memory.knowledge import Knowledge


class KnowledgePage(QWidget):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.store = Knowledge(window.settings.directory)
        self.search_target = None
        self.loaded = False
        layout = QVBoxLayout(self)
        self.docs = QComboBox()
        layout.addWidget(self.docs)
        row = QHBoxLayout()
        layout.addLayout(row)
        self.add = QPushButton("Import document")
        self.remove = QPushButton("Remove")
        for button in (self.add, self.remove):
            row.addWidget(button)
        self.reindex = QPushButton("Replace from file")
        row.addWidget(self.reindex)
        self.reindex.clicked.connect(lambda: self.choose(True))
        options = QHBoxLayout()
        layout.addLayout(options)
        self.model = QLineEdit(placeholderText="Optional installed Ollama embedding model")
        options.addWidget(self.model)
        self.index = QPushButton("Embed next 12 passages")
        options.addWidget(self.index)
        self.index.clicked.connect(self.embed)
        self.limit = QSpinBox()
        self.limit.setRange(1, 8)
        self.limit.setValue(2)
        self.limit.setPrefix("Passages ")
        options.addWidget(self.limit)
        self.query = QLineEdit(placeholderText="Question or search terms for the selected document")
        self.query.setMaxLength(512)
        layout.addWidget(self.query)
        row = QHBoxLayout()
        layout.addLayout(row)
        self.search = QPushButton("Find passages")
        self.ask = QPushButton("Ask local model in new chat")
        row.addWidget(self.search)
        row.addWidget(self.ask)
        self.status = QLabel()
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.preview = QPlainTextEdit(readOnly=True)
        layout.addWidget(self.preview)
        self.add.clicked.connect(self.choose)
        self.remove.clicked.connect(self.delete)
        self.search.clicked.connect(lambda: self.retrieve(False))
        self.ask.clicked.connect(lambda: self.retrieve(True))
        self.docs.currentIndexChanged.connect(self.preview.clear)
        self.query.returnPressed.connect(lambda: self.retrieve(False))

    def showEvent(self, event):
        super().showEvent(event)
        if self.search_target is not None:
            self.refresh(self.search_target)
            self.search_target = None
        elif not self.loaded:
            self.loaded = True
            self.refresh()

    def job(self, func, done):
        self.setEnabled(False)
        self.status.setText("Working locally…")
        def finish(value, error):
            self.setEnabled(True)
            if error:
                self.status.setText("Knowledge operation failed: " + error)
            else:
                self.status.setText("")
                done(value)
        self.window.start_job(func, finish)

    def refresh(self, select=None):
        def listed(rows):
            self.docs.clear()
            self.docs.addItem("All imported documents", None)
            for doc, name in rows:
                self.docs.addItem(name, doc)
            if select is not None:
                self.docs.setCurrentIndex(self.docs.findData(select))
            self.status.setText(f"{len(rows)} imported documents · 512 KiB per file")
        self.job(self.store.documents, listed)

    def embed(self):
        doc, model = self.docs.currentData(), self.model.text().strip()
        if doc is None or not model:
            self.status.setText("Select one document and enter the installed embedding model name.")
            return
        self.job(lambda: self.store.index_batch(doc, OllamaEmbeddings(model)),
                 lambda n: self.status.setText(f"Added {n} passages." if n else "Index is current."))

    def choose(self, replace=False):
        doc = self.docs.currentData() if replace else None
        if replace and (doc is None or not self.window.confirm("Replace the selected indexed document?")):
            return
        path, _ = QFileDialog.getOpenFileName(self, "Import a copy into local knowledge", "",
                                              "Documents (*.txt *.md *.csv *.json *.pdf *.docx *.py *.js *.ts *.rs *.c *.cpp *.h *.java *.cs *.go)")
        if path:
            self.job(lambda: self.store.import_file(Path(path), doc), self.refresh)

    def delete(self):
        doc = self.docs.currentData()
        if doc is not None and QMessageBox.question(self, "Remove document",
                "Remove this indexed copy? The original file stays on disk.") == QMessageBox.StandardButton.Yes:
            self.job(lambda: self.store.remove(doc), lambda _: self.refresh())

    def retrieve(self, ask):
        doc = self.docs.currentData()
        query = self.query.text().strip()
        if not query:
            self.status.setText("Select an imported document and enter a question.")
            return
        model, limit = self.model.text().strip(), self.limit.value()
        def search():
            start = monotonic()
            mode = "Keyword"
            if model:
                try:
                    rows = self.store.ranked(doc, query, limit, OllamaEmbeddings(model))
                    mode = "Keyword + available vectors"
                    return rows, mode, monotonic() - start
                except (ValueError, OSError) as error:
                    mode = f"Keyword fallback ({error})"
            return self.store.ranked(doc, query, limit), mode, monotonic() - start
        def found(result):
            rows, mode, elapsed = result
            self.window.lab.record("Retrieval", passages=len(rows), seconds=round(elapsed, 3),
                                   mode="keyword fallback" if mode.startswith("Keyword fallback") else mode)
            self.status.setText(f"{mode} · {elapsed:.3f} s")
            evidence = "\n\n".join(f"{hit.document} [Passage {hit.number}] · score {hit.score:.4f}\n{hit.text}" for hit in rows)
            self.preview.setPlainText(evidence)
            if not rows:
                self.status.setText("No matching passages. Try a term from the document.")
            elif ask:
                chat = self.window.ai
                if chat.busy or not chat.models.currentText() or not chat.new.isEnabled():
                    self.status.setText("Select a model in AI Chat and ensure a new chat is available, then retry.")
                    return
                chat.new_chat()
                chat.entry.setPlainText(query)
                self.window.pages.setCurrentWidget(self.window.layouts["AI Chat"].parentWidget())
                self.window.navigation.setCurrentRow(self.window.pages.currentIndex())
                # Share the remaining byte budget across citations, including multibyte text.
                room = 2900 - len((chat.prompt.text() + query).encode()) - 200
                per_hit = max(0, room // len(rows))
                excerpts = []
                for hit in rows:
                    label = f"{hit.document} [Passage {hit.number}]\n"
                    size = max(0, per_hit - len(label.encode()) - 2)
                    excerpts.append(label + hit.text.encode()[:size].decode(errors="ignore"))
                chat.generate(evidence="\n\n".join(excerpts))
        self.job(search, found)

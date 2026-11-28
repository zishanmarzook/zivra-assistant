"""Extract selected document text without running scripts, macros or external links."""
from io import BytesIO
from xml.etree import ElementTree
from zipfile import ZipFile

TEXT = {".txt", ".md", ".csv", ".json", ".py", ".js", ".ts", ".rs", ".c", ".cpp", ".h", ".java", ".cs", ".go"}


def extract(suffix, raw):
    if suffix in TEXT:
        return raw.decode("utf-8-sig")
    if suffix == ".docx":
        with ZipFile(BytesIO(raw)) as archive:
            with archive.open("word/document.xml") as stream:
                xml = stream.read(1024 * 1024 + 1)
        if len(xml) > 1024 * 1024 or b"<!" in xml.replace(b"\x00", b""):
            raise ValueError("Unsupported or oversized DOCX XML.")
        root = ElementTree.fromstring(xml)
        return "\n".join(t.text or "" for t in root.iter("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}t"))
    if suffix == ".pdf":
        from PySide6.QtCore import QBuffer, QByteArray, QIODevice
        from PySide6.QtPdf import QPdfDocument
        buffer = QBuffer()
        buffer.setData(QByteArray(raw))
        buffer.open(QIODevice.OpenModeFlag.ReadOnly)
        pdf = QPdfDocument()
        pdf.load(buffer)
        if pdf.status() != QPdfDocument.Status.Ready or not 1 <= pdf.pageCount() <= 64:
            raise ValueError("Choose a readable PDF of up to 64 pages.")
        parts = []
        size = 0
        for page in range(pdf.pageCount()):
            text = pdf.getAllText(page).text()
            size += len(text)
            if size > 512 * 1024:
                raise ValueError("Extracted text exceeds limit.")
            parts.append(text)
        return "\n".join(parts)
    raise ValueError("Unsupported document type.")

"""Bounded worker-side access to a local Ollama embedding model."""
from contextlib import closing
from http.client import HTTPConnection, HTTPException
import json
import math
import struct
from typing import Protocol


class Embedder(Protocol):
    key: str

    def embed(self, texts: list[str]) -> list[list[float]]: ...


def pack(vector):
    if not isinstance(vector, list) or not 1 <= len(vector) <= 8192 or any(
            type(v) not in (int, float) or not math.isfinite(v) for v in vector):
        raise ValueError("Invalid embedding vector.")
    norm = math.hypot(*vector)
    if not math.isfinite(norm) or not norm:
        raise ValueError("Invalid embedding norm.")
    return struct.pack(f"<{len(vector)}f", *(v / norm for v in vector))


def unpack(blob):
    return struct.unpack(f"<{len(blob)//4}f", blob)


class OllamaEmbeddings:
    def __init__(self, name, *, port=11434):
        self.name = name.strip()
        self.port = port
        catalog = self.request("/api/tags", None)
        rows = catalog.get("models")
        if not isinstance(rows, list):
            raise ValueError("Invalid local model catalog.")
        for row in rows:
            if (isinstance(row, dict) and row.get("name") == self.name and row.get("digest")
                    and not row.get("remote_model") and not row.get("remote_host") and "cloud" not in self.name.lower()):
                self.key = self.name + "@" + str(row["digest"])
                break
        else:
            raise ValueError("Choose an installed local embedding model by its exact name.")

    def request(self, path, payload):
        try:
            with closing(HTTPConnection("127.0.0.1", self.port, timeout=10)) as http:
                http.request("GET" if payload is None else "POST", path,
                             body=None if payload is None else json.dumps(payload),
                             headers={"Content-Type": "application/json"})
                response = http.getresponse()
                if response.status != 200:
                    raise ValueError(f"Local embedding service returned HTTP {response.status}.")
                raw = response.read(2_000_001)
                if len(raw) > 2_000_000:
                    raise ValueError("Embedding response exceeded limit.")
                result = json.loads(raw)
                if not isinstance(result, dict):
                    raise ValueError("Invalid embedding response.")
                return result
        except (HTTPException, OSError) as exc:
            raise ValueError("Local embedding service unavailable.") from exc

    def embed(self, texts):
        vectors = self.request("/api/embed", {"model": self.name, "input": texts, "truncate": False}).get("embeddings")
        if not isinstance(vectors, list) or len(vectors) != len(texts):
            raise ValueError("Invalid embedding batch.")
        return vectors

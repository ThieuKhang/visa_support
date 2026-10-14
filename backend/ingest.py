import hashlib
import json
import os
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import chromadb
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent / ".env")

DEFAULT_VECTOR_STORE = Path(__file__).resolve().parent / "chroma_db"
DEFAULT_COLLECTION = "english_visa_knowledge"
DEFAULT_INPUT_FILE = Path(__file__).resolve().parent / "knowledge.jsonl"
CHUNK_WORDS = 220
CHUNK_OVERLAP_WORDS = 35


def _read_records(input_file: Path) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    with input_file.open(encoding="utf-8") as source_file:
        for line_number, line in enumerate(source_file, start=1):
            if not line.strip():
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSON on line {line_number}.") from exc
            if not isinstance(record, dict):
                raise ValueError(f"Line {line_number} must contain a JSON object.")

            text = record.get("text")
            section = record.get("section")
            url = record.get("url")
            last_updated = record.get("last_updated")
            parsed_url = urlsplit(url) if isinstance(url, str) else None
            if (
                not isinstance(text, str)
                or not text.strip()
                or not isinstance(section, str)
                or not section.strip()
                or not isinstance(last_updated, str)
                or not last_updated.strip()
                or parsed_url is None
                or parsed_url.scheme not in {"http", "https"}
                or not parsed_url.netloc
            ):
                raise ValueError(
                    f"Line {line_number} must include non-empty text, section, "
                    "last_updated, and an HTTP(S) url."
                )
            if str(record.get("language", "en")).lower() not in {"en", "english"}:
                raise ValueError(f"Line {line_number} is not marked as English.")
            records.append(record)

    if not records:
        raise ValueError(f"No English source records found in {input_file}.")
    return records


def _split_into_chunks(text: str) -> list[str]:
    words = text.split()
    chunks: list[str] = []
    start = 0
    stride = CHUNK_WORDS - CHUNK_OVERLAP_WORDS
    while start < len(words):
        chunk = " ".join(words[start : start + CHUNK_WORDS])
        if chunk:
            chunks.append(chunk)
        start += stride
    return chunks


def ingest(input_file: Path = DEFAULT_INPUT_FILE) -> int:
    records = _read_records(input_file)
    documents: list[str] = []
    metadatas: list[dict[str, str]] = []
    identifiers: list[str] = []

    for record in records:
        for chunk_index, chunk in enumerate(_split_into_chunks(record["text"])):
            metadata = {
                "language": "en",
                "section": record["section"].strip(),
                "url": record["url"].strip(),
                "last_updated": record["last_updated"].strip(),
            }
            country_code = record.get("country_code")
            if isinstance(country_code, str) and country_code.strip():
                metadata["country_code"] = country_code.strip().upper()
            digest = hashlib.sha256(
                f"{metadata['url']}\n{metadata['section']}\n{chunk_index}\n{chunk}".encode("utf-8")
            ).hexdigest()
            documents.append(chunk)
            metadatas.append(metadata)
            identifiers.append(digest)

    vector_store = Path(os.getenv("CHROMA_PERSIST_DIRECTORY", str(DEFAULT_VECTOR_STORE)))
    collection_name = os.getenv("CHROMA_COLLECTION_NAME", DEFAULT_COLLECTION)
    client = chromadb.PersistentClient(path=str(vector_store))
    collection = client.get_or_create_collection(name=collection_name)
    collection.upsert(ids=identifiers, documents=documents, metadatas=metadatas)
    return len(documents)


if __name__ == "__main__":
    count = ingest(Path(os.getenv("KNOWLEDGE_JSONL", str(DEFAULT_INPUT_FILE))))
    print(f"Ingested {count} English chunks.")

import hashlib
import json
import os
import re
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
SUPPORTED_LANGUAGES = {"en", "english"}


def _normalize_text(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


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
                or not _normalize_text(text)
                or not isinstance(section, str)
                or not _normalize_text(section)
                or not isinstance(last_updated, str)
                or not _normalize_text(last_updated)
                or parsed_url is None
                or parsed_url.scheme not in {"http", "https"}
                or not parsed_url.netloc
            ):
                raise ValueError(
                    f"Line {line_number} must include non-empty text, section, "
                    "last_updated, and an HTTP(S) url."
                )
            language = str(record.get("language", "en")).strip().lower()
            if language not in SUPPORTED_LANGUAGES:
                raise ValueError(f"Line {line_number} is not marked as English.")

            country_code = record.get("country_code")
            normalized_record = {
                "language": "en",
                "text": _normalize_text(text),
                "section": _normalize_text(section),
                "url": url.strip(),
                "last_updated": _normalize_text(last_updated),
            }
            if country_code is not None:
                if (
                    not isinstance(country_code, str)
                    or not re.fullmatch(r"[A-Za-z]{2}", country_code.strip())
                ):
                    raise ValueError(
                        f"Line {line_number} country_code must be a two-letter code."
                    )
                normalized_record["country_code"] = country_code.strip().upper()
            records.append(normalized_record)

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


def _build_chunks(
    records: list[dict[str, Any]],
) -> tuple[list[str], list[dict[str, str]], list[str]]:
    documents: list[str] = []
    metadatas: list[dict[str, str]] = []
    identifiers: list[str] = []
    seen_record_keys: set[tuple[str, str]] = set()

    for record in records:
        record_key = (record["url"], record["section"])
        if record_key in seen_record_keys:
            raise ValueError(
                "Duplicate source records found for "
                f"{record['url']} and section {record['section']}."
            )
        seen_record_keys.add(record_key)

        for chunk_index, chunk in enumerate(_split_into_chunks(record["text"])):
            metadata = {
                "language": "en",
                "section": record["section"],
                "url": record["url"],
                "last_updated": record["last_updated"],
                "chunk_index": str(chunk_index),
            }
            if "country_code" in record:
                metadata["country_code"] = record["country_code"]
            digest = hashlib.sha256(
                f"{metadata['url']}\n{metadata['section']}\n"
                f"{metadata['chunk_index']}\n{chunk}".encode("utf-8")
            ).hexdigest()
            documents.append(chunk)
            metadatas.append(metadata)
            identifiers.append(digest)

    return documents, metadatas, identifiers


def ingest(input_file: Path = DEFAULT_INPUT_FILE) -> int:
    records = _read_records(input_file)
    documents, metadatas, identifiers = _build_chunks(records)

    vector_store = Path(os.getenv("CHROMA_PERSIST_DIRECTORY", str(DEFAULT_VECTOR_STORE)))
    collection_name = os.getenv("CHROMA_COLLECTION_NAME", DEFAULT_COLLECTION)
    client = chromadb.PersistentClient(path=str(vector_store))
    collection = client.get_or_create_collection(name=collection_name)

    existing = collection.get(include=[])
    existing_ids = set(existing.get("ids") or [])
    stale_ids = existing_ids - set(identifiers)
    if stale_ids:
        collection.delete(ids=list(stale_ids))
    collection.upsert(ids=identifiers, documents=documents, metadatas=metadatas)
    return len(documents)


if __name__ == "__main__":
    count = ingest(Path(os.getenv("KNOWLEDGE_JSONL", str(DEFAULT_INPUT_FILE))))
    print(f"Ingested {count} English chunks.")

"""On-demand loader for SciFact-PL (BEIR-PL). Its licence is recorded in ADR 0001."""

import csv
import gzip
import hashlib
import json
import time
from collections import defaultdict
from datetime import date
from pathlib import Path

import httpx

from evals.dataset import CorpusPage, CorpusSection, Dataset, GoldenQuery, Grade
from evals.metrics import RELEVANT_FROM

CACHE = Path(__file__).parent / ".cache" / "scifact-pl"
SITE = "https://scifact-pl.test/"
RETRIEVED = date(2026, 12, 28)
ATTEMPTS = 4

_HUB = "https://huggingface.co/datasets/clarin-knext"
_DATA = f"{_HUB}/scifact-pl/resolve/47932a35f045ef8ed01ba82bf9ff67f6e109207e"
_QRELS = f"{_HUB}/scifact-pl-qrels/resolve/30f5306540f0a98880ade230109d0ca0ec6b5f57"
FILES = {
    f"{_DATA}/corpus.jsonl.gz": "d4e46c8eb1f944970d9dc0d1f9fe04735eb2cef20eeb8249734aa39d8fd5e32e",
    f"{_DATA}/queries.jsonl.gz": "125e0784a0cf9502d0a4169fb6aaca704cb044c3123a066b04b9d7bddd0c36b7",
    f"{_QRELS}/test.tsv": "0864bb985e0ca2367ba217977e72004d549054b2b06666ed9d4825ac7c21284c",
}


def load_benchmark() -> Dataset:
    corpus, queries, qrels = (_fetch(url, digest) for url, digest in FILES.items())
    grades: defaultdict[str, dict[str, Grade]] = defaultdict(dict)
    for row in csv.DictReader(qrels.decode().splitlines(), delimiter="\t"):
        if int(row["score"]) > 0:
            grades[row["query-id"]][f"/{row['corpus-id']}"] = Grade(
                grade=RELEVANT_FROM, graded_by="benchmark"
            )
    return Dataset(
        name="scifact-pl",
        pages=[
            CorpusPage(
                url=f"{SITE}{row['_id']}",
                site=SITE,
                title=row["title"],
                fetched_at=RETRIEVED,
                sections=(CorpusSection(heading_path=(row["title"],), text=row["text"]),),
            )
            for row in map(json.loads, gzip.decompress(corpus).splitlines())
        ],
        queries=[
            GoldenQuery(
                id=row["_id"],
                query=row["text"],
                stratum="benchmark",
                site=SITE,
                grades=grades[row["_id"]],
                provenance="BEIR-PL SciFact-PL, test split",
                graded_at=RETRIEVED,
            )
            for row in map(json.loads, gzip.decompress(queries).splitlines())
            if row["_id"] in grades
        ],
        fingerprint=hashlib.sha256("".join(FILES.values()).encode()).hexdigest(),
    )


def _fetch(url: str, digest: str) -> bytes:
    path = CACHE / url.rsplit("/", 1)[-1]
    if path.exists() and hashlib.sha256(path.read_bytes()).hexdigest() == digest:
        return path.read_bytes()
    body = _download(url)
    if (actual := hashlib.sha256(body).hexdigest()) != digest:
        raise ValueError(f"{url}: expected sha256 {digest}, got {actual}")
    CACHE.mkdir(parents=True, exist_ok=True)
    path.write_bytes(body)
    return body


def _download(url: str) -> bytes:
    for attempt in range(1, ATTEMPTS + 1):
        try:
            return httpx.get(url, follow_redirects=True, timeout=60).raise_for_status().content
        except httpx.TransportError:
            if attempt == ATTEMPTS:
                raise
            time.sleep(attempt)
    raise AssertionError("unreachable")

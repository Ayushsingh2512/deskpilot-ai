from pathlib import Path

from backend.app.config import ROOT
from backend.app.rag import chunk_policy, load_policy


def test_twelve_versioned_fictional_policies():
    paths = sorted((ROOT / "data" / "policies").glob("*.md"))
    assert len(paths) == 12
    documents = [load_policy(path) for path in paths]
    assert len({document.id for document in documents}) == 12
    assert all("Fictional NovaTech" in document.body for document in documents)
    assert {document.department for document in documents} == {"HR", "IT"}


def test_overlap_sections_and_hash(tmp_path: Path):
    path = tmp_path / "sample.md"
    header = (
        '{"id":"TEST","title":"A","version":"1","department":"IT","effective_date":"2026-02-01"}'
    )
    body = "\n\n## 1. Access\n\na b c d e f g\n\n## 2. Removal\n\nh i j"
    path.write_text(header + body, encoding="utf-8")
    document = load_policy(path)
    assert chunk_policy(document, 4, 1) == [
        ("1. Access", "a b c d"),
        ("1. Access", "d e f g"),
        ("2. Removal", "h i j"),
    ]
    path.write_text(header.replace('"1"', '"2"') + body, encoding="utf-8")
    assert load_policy(path).content_hash != document.content_hash

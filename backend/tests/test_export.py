import json
from pathlib import Path

import pytest

from pipeline import export, panels
from pipeline.errors import StageError

ARTICLE_ID = "3f2b8c1e-7d4a-4e6b-9a1f-2c5d8e0b4a71"
HEADERS = {
    "article_id": ARTICLE_ID,
    "headers": {
        "part_1": [{"title": "One A"}, {"title": "One B"}, {"title": "One C"}],
        "part_2": [{"title": "Two A"}, {"title": "Two B"}, {"title": "Two C"}],
    },
}


@pytest.fixture
def data_dir(tmp_path: Path, monkeypatch) -> Path:
    path = tmp_path / "data"
    monkeypatch.setattr(export, "data_dir", path)

    return path


@pytest.fixture
def article(tmp_path: Path) -> Path:
    """An article folder as the pipeline leaves it before export."""

    folder = tmp_path / "output" / "test-article"

    for name in ("images", "parts", "rewritten"):
        (folder / name).mkdir(parents=True)

    (folder / "article-id.txt").write_text(ARTICLE_ID + "\n")
    (folder / "test-article.pdf").write_bytes(b"%PDF-1.7")
    (folder / "images" / "x.png").write_bytes(b"png")
    (folder / "metadata.json").write_text(
        json.dumps(
            {
                "id": ARTICLE_ID,
                "title": "Title",
                "authors": ["Author"],
                "affiliations": ["University"],
                "topic": "Topic",
                "particle_count": 2,
            }
        )
    )
    (folder / "headers.json").write_text(json.dumps(HEADERS, indent=2) + "\n")

    for part_no in (1, 2):
        (folder / "parts" / f"part_{part_no}.md").write_text(f"Part {part_no}\n")
        (folder / "rewritten" / f"part_{part_no}.md").write_text(f"Particle {part_no}\n\n![](images/x.png)\n")

    panels.write(folder)

    return folder


def test_export_copies_headers(article, data_dir):
    export.export(article)
    export.check(article)

    exported = data_dir / "articles" / ARTICLE_ID / "headers.json"

    assert exported.read_bytes() == (article / "headers.json").read_bytes()
    assert json.loads(exported.read_text()) == HEADERS


def test_export_without_headers_fails_and_writes_nothing(article, data_dir):
    (article / "headers.json").unlink()

    with pytest.raises(StageError, match="run headlines first"):
        export.export(article)

    assert not (data_dir / "articles" / ARTICLE_ID).exists()


@pytest.mark.parametrize("change", ["delete", "edit"])
def test_check_rejects_missing_or_stale_headers(article, data_dir, change):
    export.export(article)
    exported = data_dir / "articles" / ARTICLE_ID / "headers.json"

    if change == "delete":
        exported.unlink()
    else:
        exported.write_text("{}")

    with pytest.raises(StageError, match="headers.json is missing or differs"):
        export.check(article)

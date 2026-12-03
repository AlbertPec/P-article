import base64
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from p_article_server.api import create_app
from pipeline import export, panels
from pipeline.errors import StageError
from pipeline.stages import STAGES

from test_export import ARTICLE_ID, HEADERS, article, data_dir  # noqa: F401


def read_panels(folder: Path) -> dict:
    return json.loads((folder / "panels.json").read_text(encoding="utf-8"))


def write_headers(folder: Path, headers: dict) -> None:
    (folder / "headers.json").write_text(json.dumps({"article_id": ARTICLE_ID, "headers": headers}))


def test_pool_is_ten_different_images():
    images = panels.pool()

    assert len(images) == 10
    assert len({image.read_bytes() for image in images}) == 10


def test_panels_have_the_documented_format(article):
    written = read_panels(article)

    assert list(written) == ["1", "2"]

    for part_no, entries in written.items():
        assert [entry["header"] for entry in entries] == [
            title["title"] for title in HEADERS["headers"][f"part_{part_no}"]
        ]

        for entry in entries:
            assert set(entry) == {"header", "image"}
            assert (panels.POOL_DIR.parent / entry["image"]).is_file()


def test_parts_are_keyed_by_number_past_nine(article):
    numbers = range(1, 12)

    for number in numbers:
        (article / "rewritten" / f"part_{number}.md").write_text("Text\n")

    write_headers(article, {f"part_{n}": [{"title": f"{n} {x}"} for x in "abc"] for n in reversed(numbers)})
    panels.write(article)
    panels.check(article)

    written = read_panels(article)
    assert list(written) == [str(number) for number in numbers]
    assert [entry["header"] for entry in written["11"]] == ["11 a", "11 b", "11 c"]


def test_rerun_picks_the_same_images(article):
    before = (article / "panels.json").read_bytes()
    panels.write(article)

    assert (article / "panels.json").read_bytes() == before


def test_images_repeat_only_after_the_whole_pool():
    images = panels.choose_images(ARTICLE_ID, 30)

    assert all(len(set(images[start : start + 10])) == 10 for start in (0, 10, 20))


def test_other_article_gets_another_order():
    assert panels.choose_images(ARTICLE_ID, 10) != panels.choose_images("9c7e1a2d-5b3f-4c8e-a6d0-1f4b7e9c2a35", 10)


def test_panels_run_between_headlines_and_export():
    names = [stage.name for stage in STAGES]

    assert names.index("headlines") < names.index("panels") < names.index("export")


def test_admin_page_lists_every_stage():
    page = (Path(__file__).parent.parent / "admin" / "static" / "index.html").read_text(encoding="utf-8")
    stages = json.dumps(["parse", *(stage.name for stage in STAGES)])

    assert f"const STAGES = {stages};" in page


def test_headers_that_do_not_match_rewritten_are_rejected(article):
    write_headers(article, {"part_1": HEADERS["headers"]["part_1"]})

    with pytest.raises(StageError, match="doesn't match rewritten/"):
        panels.write(article)


@pytest.mark.parametrize(
    "change, message",
    [
        (lambda data: data.pop("2"), "exactly the keys"),
        (lambda data: data["1"].pop(), "doesn't have the headlines"),
        (lambda data: data["1"].reverse(), "doesn't have the headlines"),
        (lambda data: data["1"][0].update(image="panel_images/none.png"), "not in the pool"),
        (lambda data: data["1"][0].update(image="../secret.png"), "not in the pool"),
        (lambda data: data["1"][0].pop("image"), "must be a list"),
    ],
)
def test_check_rejects_bad_panels(article, change, message):
    data = read_panels(article)
    change(data)
    (article / "panels.json").write_text(json.dumps(data))

    with pytest.raises(StageError, match=message):
        panels.check(article)


@pytest.mark.parametrize("content", [None, b"not a png", (600, 401)])
def test_bad_pool_is_rejected(tmp_path, monkeypatch, content):
    if isinstance(content, tuple):
        size = b"".join(value.to_bytes(4, "big") for value in content)
        content = panels.PNG_SIGNATURE + b"\0\0\0\rIHDR" + size

    if content is not None:
        (tmp_path / "bad.png").write_bytes(content)

    monkeypatch.setattr(panels, "POOL_DIR", tmp_path)

    with pytest.raises(StageError, match="no PNG images|must be a 600x400 PNG"):
        panels.pool()


def test_server_serves_exported_panels(article, data_dir):
    export.export(article)
    export.check(article)

    client = TestClient(create_app(data_dir))

    for part_no, entries in read_panels(article).items():
        response = client.get(f"/articles/{ARTICLE_ID}/particles/{part_no}/panels")

        assert response.status_code == 200
        assert [panel["header"] for panel in response.json()] == [entry["header"] for entry in entries]

        for panel, entry in zip(response.json(), entries, strict=True):
            assert base64.b64decode(panel["image"]) == (panels.POOL_DIR.parent / entry["image"]).read_bytes()


def test_export_keeps_other_panel_images(article, data_dir):
    other = data_dir / "panel_images" / "other.png"
    other.parent.mkdir(parents=True)
    other.write_bytes(b"other")

    export.export(article)

    assert other.read_bytes() == b"other"
    assert len(list(other.parent.iterdir())) == 11


def test_export_without_panels_fails_and_writes_nothing(article, data_dir):
    (article / "panels.json").unlink()

    with pytest.raises(StageError, match="run panels first"):
        export.export(article)

    assert not data_dir.exists()


def test_check_rejects_missing_panel_image(article, data_dir):
    export.export(article)
    (data_dir / read_panels(article)["2"][0]["image"]).unlink()

    with pytest.raises(StageError, match="the server can't read"):
        export.check(article)

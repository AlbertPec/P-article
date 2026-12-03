"""The stage that pairs every headline with a panel image. Python only.

It writes panels.json in the format from high-level-architecture-v2.md, keyed by part_no:

    {"1": [{"header": "Catchy header A", "image": "panel_images/blue.png"}, ...], "2": [...]}

Panel images aren't made per article. They're a fixed pool in backend/panel_images/, shared by all
articles, and this stage only picks from it. Export copies the pool to panel_images/ in the server's
data folder. To change the pool, add or replace 600x400 PNG files in backend/panel_images/.
"""

import json
import random
from pathlib import Path

from . import metadata, rewrite
from .errors import StageError
from .parse import BACKEND_DIR
from .parts import numbered_parts

HEADERS = "headers.json"
PANELS = "panels.json"

# The folder's name in the server's data folder, which every image path in panels.json starts with.
PANEL_IMAGES = "panel_images"
IMAGE_SIZE = (600, 400)

POOL_DIR = BACKEND_DIR / PANEL_IMAGES

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def png_size(path: Path) -> tuple[int, int] | None:
    """Returns the width and height of a PNG, or None if the file isn't one."""

    with path.open("rb") as file:
        start = file.read(24)

    # A PNG starts with its signature, then the IHDR chunk: length, type, width, height.
    if len(start) < 24 or not start.startswith(PNG_SIGNATURE) or start[12:16] != b"IHDR":
        return None

    return int.from_bytes(start[16:20], "big"), int.from_bytes(start[20:24], "big")


def pool() -> list[Path]:
    """Returns the images in the pool, sorted by name."""

    images = sorted(POOL_DIR.glob("*.png"))

    if not images:
        raise StageError(f"{POOL_DIR} has no PNG images")

    for image in images:
        if png_size(image) != IMAGE_SIZE:
            raise StageError(f"{PANEL_IMAGES}/{image.name} must be a {IMAGE_SIZE[0]}x{IMAGE_SIZE[1]} PNG")

    return images


def headlines(article: Path) -> dict[str, list[str]]:
    """Reads headers.json. Returns each part's headlines, keyed by part_no, in order."""

    path = article / HEADERS

    try:
        headers = json.loads(path.read_text(encoding="utf-8"))["headers"]

        return {
            str(number): [title["title"].strip() for title in headers[part.stem]]
            for number, part in enumerate(numbered_parts(article / rewrite.REWRITTEN), 1)
        }
    except FileNotFoundError:
        raise StageError(f"{HEADERS} doesn't exist; run headlines first") from None
    except (json.JSONDecodeError, KeyError, TypeError, AttributeError):
        raise StageError(f"{HEADERS} is invalid or doesn't match rewritten/; run headlines first") from None


def choose_images(article_id: str, count: int) -> list[str]:
    """Picks count images from the pool.

    The order is random but seeded with the article's id, so a rerun picks the same images. Images
    repeat only after the whole pool was used, so the panels next to each other always differ.
    """

    names = [image.name for image in pool()]
    random.Random(article_id).shuffle(names)

    return [names[index % len(names)] for index in range(count)]


def write(article: Path) -> list[str]:
    """Writes panels.json. Returns lines to print."""

    by_part = headlines(article)
    count = sum(len(titles) for titles in by_part.values())
    images = iter(choose_images(metadata.article_id(article), count))

    panels = {
        part_no: [{"header": title, "image": f"{PANEL_IMAGES}/{next(images)}"} for title in titles]
        for part_no, titles in by_part.items()
    }

    (article / PANELS).write_text(json.dumps(panels, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    return [f"{count} panels for {len(panels)} parts"]


def check(article: Path) -> None:
    """Checks panels.json has every headline of headers.json, each with an image from the pool."""

    expected = headlines(article)

    try:
        panels = json.loads((article / PANELS).read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise StageError(f"{PANELS} doesn't exist; run panels first") from None
    except json.JSONDecodeError as exc:
        raise StageError(f"{PANELS} is not valid JSON: {exc}") from None

    if not isinstance(panels, dict) or set(panels) != set(expected):
        raise StageError(f"{PANELS} must have exactly the keys {', '.join(expected)}; rerun panels")

    allowed = {f"{PANEL_IMAGES}/{image.name}" for image in pool()}

    for part_no, titles in expected.items():
        entries = panels[part_no]

        if not isinstance(entries, list) or not all(
            isinstance(entry, dict) and set(entry) == {"header", "image"} for entry in entries
        ):
            raise StageError(f'{PANELS} {part_no} must be a list of {{"header": "...", "image": "..."}}')

        if [entry["header"] for entry in entries] != titles:
            raise StageError(f"{PANELS} {part_no} doesn't have the headlines of {HEADERS}; rerun panels")

        for entry in entries:
            if entry["image"] not in allowed:
                raise StageError(f"{PANELS} {part_no}: {entry['image']!r} is not in the pool; rerun panels")

"""The last stage, Python only: copies the finished article into the server's data folder.

data/articles/<article id>/ gets the layout from high-level-architecture-v2.md:

    images/                every image the parser extracted
    parts/                 the parts as split cut them
    particles/             the rewritten parts
    metadata.json
    headers.json           the final headlines, 3 per part, as the headlines stage wrote them
    panels.json            each headline paired with a panel image, as the panels stage wrote it
    original_article.pdf

The pool of panel images, which all articles share, is copied to data/panel_images/. Images are only
added or updated there, never deleted, because articles exported earlier may still use them.

The server finds a particle's images by bare file name in images/, so image links `images/x.png`
become `x.png` in parts/ and particles/. Nothing else in the text changes. An earlier export of
the same article is replaced.
"""

import re
import shutil
import tempfile
from pathlib import Path

from p_article_server.storage import Storage, StorageError

from . import metadata, panels, rewrite, split
from .errors import StageError
from .parse import BACKEND_DIR
from .parts import numbered_parts

DEFAULT_DATA_DIR = BACKEND_DIR / "data"
# The server's data folder. python -m pipeline sets it from --data-dir.
data_dir = DEFAULT_DATA_DIR

IMAGES = "images"
PARTICLES = "particles"
ORIGINAL_PDF = "original_article.pdf"

IMAGE_LINK_PREFIX = re.compile(r"(!\[[^\]]*\]\()images/")


def destination(article: Path) -> Path:
    return data_dir / "articles" / metadata.article_id(article)


def copy_parts(source: Path, target: Path) -> None:
    target.mkdir()

    for part in numbered_parts(source):
        # Bytes, not text, so line endings stay exactly as they are.
        text = part.read_bytes().decode("utf-8")
        (target / part.name).write_bytes(IMAGE_LINK_PREFIX.sub(r"\1", text).encode("utf-8"))


def original_pdf(article: Path) -> Path:
    # Parse copies the PDF into the article folder as <name>.pdf.
    pdfs = sorted(article.glob("*.pdf"))

    if len(pdfs) != 1:
        raise StageError(f"expected one PDF in {article.name}/, found {len(pdfs)}")

    return pdfs[0]


def copy_panel_images() -> None:
    target = data_dir / panels.PANEL_IMAGES
    target.mkdir(parents=True, exist_ok=True)

    for image in panels.pool():
        shutil.copyfile(image, target / image.name)


def export(article: Path) -> list[str]:
    """Writes data/articles/<article id>/. Returns lines to print."""

    pdf = original_pdf(article)
    # Also fails when headers.json or panels.json is missing, or when they don't match each other.
    panels.check(article)

    target = destination(article)
    target.parent.mkdir(parents=True, exist_ok=True)

    # Build the folder under a hidden name, so a failed export leaves nothing the server would list.
    work = Path(tempfile.mkdtemp(dir=target.parent, prefix=".tmp-"))

    try:
        if (article / IMAGES).is_dir():
            shutil.copytree(article / IMAGES, work / IMAGES)
        else:
            (work / IMAGES).mkdir()

        copy_parts(article / rewrite.PARTS, work / rewrite.PARTS)
        copy_parts(article / rewrite.REWRITTEN, work / PARTICLES)
        shutil.copyfile(article / split.METADATA, work / split.METADATA)
        shutil.copyfile(article / panels.HEADERS, work / panels.HEADERS)
        shutil.copyfile(article / panels.PANELS, work / panels.PANELS)
        shutil.copyfile(pdf, work / ORIGINAL_PDF)

        # Before the article is listed, so its panels never link to images that aren't there yet.
        copy_panel_images()

        if target.exists():
            shutil.rmtree(target)

        work.rename(target)
    finally:
        shutil.rmtree(work, ignore_errors=True)

    return [f"exported to {target}"]


def check(article: Path) -> None:
    """Reads the export back the way the server does."""

    target = destination(article)
    article_id = target.name
    storage = Storage(data_dir)

    if article_id not in storage.article_ids():
        raise StageError(f"the server doesn't list {target}")

    count = len(numbered_parts(target / PARTICLES))
    headlines = panels.headlines(article)

    try:
        meta = storage.read_metadata(article_id)

        for part_no in range(1, count + 1):
            storage.read_particle(article_id, part_no)

            # Reading the panels reads their images too.
            if [panel.header for panel in storage.read_panels(article_id, part_no)] != headlines[str(part_no)]:
                raise StageError(f"{target.name}/{panels.PANELS} {part_no} doesn't have the headlines of {panels.HEADERS}")
    except StorageError as exc:
        raise StageError(f"the server can't read {target}: {exc}") from None

    if meta.particle_count != count:
        raise StageError(f"{target.name}/{split.METADATA} says {meta.particle_count} particles, but there are {count}")

    # The server doesn't read headers.json yet, so the copy is compared with the one headlines checked.
    exported = target / panels.HEADERS

    if not exported.is_file() or exported.read_bytes() != (article / panels.HEADERS).read_bytes():
        raise StageError(f"{target.name}/{panels.HEADERS} is missing or differs from {article.name}/{panels.HEADERS}")

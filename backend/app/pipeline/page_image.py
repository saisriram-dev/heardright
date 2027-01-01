"""One page of a PDF, or one uploaded picture, becomes one clean PNG about 1600 pixels tall.

The hidden text inside our PDFs is broken (letters are split apart), so nothing here ever reads it.
Docs: https://pymupdf.readthedocs.io/en/latest/page.html
"""
import threading
from functools import wraps
from pathlib import Path

import pymupdf

HEIGHT = 1600
MAX_WIDTH = 3200  # a very wide page is made less tall, so one odd file cannot fill the memory
MAX_MB = 10
STARTS = {b"%PDF": "pdf", b"\x89PNG": "png", b"\xff\xd8": "jpeg"}


_lock = threading.RLock()


def _one_at_a_time(work):
    """PyMuPDF must not be used by two threads at once, and the server does two runs at the same time.

    https://pymupdf.readthedocs.io/en/latest/recipes-multiprocessing.html
    """
    @wraps(work)
    def wait_for_my_turn(*values, **named):
        with _lock:
            return work(*values, **named)
    return wait_for_my_turn


class PageError(Exception):
    """The file or the page cannot be used. The message is in plain words and safe to show."""


def uploaded_page(data: bytes, page: int = 1) -> bytes:
    """For files that somebody uploads. page counts from 1."""
    if len(data) > MAX_MB * 1_000_000:
        raise PageError(f"This file is {len(data) / 1_000_000:.1f} MB. The limit is {MAX_MB} MB. "
                        "Please upload a smaller file, or just the page you need.")
    return _draw(data, page)


def book_page(path: Path, page: int) -> bytes:
    """For our own books in data/lessons. No size limit: we put those files there ourselves."""
    if not path.exists():
        raise PageError(f"There is no book called {path.name} in {path.parent}.")
    return _draw(path.read_bytes(), page)


@_one_at_a_time
def hide_areas(image: bytes, boxes: list[tuple[float, float, float, float]]) -> bytes:
    """Paints these parts of the page white. Each box is x0, y0, x1, y1, from 0 to 1 of the page."""
    if not boxes:
        return image
    picture = pymupdf.Pixmap(image)
    for x0, y0, x1, y1 in boxes:
        area = pymupdf.Rect(x0 * picture.width, y0 * picture.height, x1 * picture.width, y1 * picture.height)
        picture.set_rect(area.irect, (255,) * picture.n)
    return picture.tobytes("png")


@_one_at_a_time
def cut_out(image: bytes, box: tuple[float, float, float, float], longer_side: int = 0) -> bytes:
    """One part of the page, with a small edge around it. longer_side = enlarge it to this many pixels if it is smaller."""
    page = pymupdf.Pixmap(image)
    x0, y0, x1, y1 = box
    edge = 0.01
    area = (pymupdf.Rect((x0 - edge) * page.width, (y0 - edge) * page.height,
                         (x1 + edge) * page.width, (y1 + edge) * page.height).irect & page.irect)
    part = pymupdf.Pixmap(page.colorspace, area, page.alpha)
    part.copy(page, area)
    bigger = longer_side / max(part.width, part.height)
    if bigger > 1:
        part = pymupdf.Pixmap(part, round(part.width * bigger), round(part.height * bigger), None)
    return part.tobytes("png")


@_one_at_a_time
def _draw(data: bytes, page: int) -> bytes:
    kind = next((kind for start, kind in STARTS.items() if data.startswith(start)), None)
    if kind is None:
        raise PageError("This file is not a PDF, PNG or JPG.")
    try:
        with pymupdf.open(stream=data, filetype=kind) as document:
            if document.needs_pass:
                raise PageError("This PDF is locked with a password. Please upload one without a password.")
            if not 1 <= page <= document.page_count:
                pages = "1 page" if document.page_count == 1 else f"{document.page_count} pages"
                raise PageError(f"Page {page} does not exist. This file has {pages}.")
            sheet = document[page - 1]
            zoom = min(HEIGHT / sheet.rect.height, MAX_WIDTH / sheet.rect.width)
            return sheet.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False).tobytes("png")
    except PageError:
        raise
    except Exception:
        raise PageError("This file is damaged and cannot be opened. Please try another copy.") from None

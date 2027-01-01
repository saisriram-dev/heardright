"""Our own books in data/lessons. The facts about them are in books.json: to add a book, add an entry there.

Credit and licence are copied from page 2 of each PDF. The books do not print a class: 8 is what the exam is written for.
"""
import json
from pathlib import Path

from pydantic import BaseModel

from app.ai.common import AIError
from app.models import Source
from app.settings import BACKEND_DIR

LESSONS = BACKEND_DIR / "data" / "lessons"


class Book(BaseModel):
    file: str
    title: str
    class_level: int
    credit: str
    licence: str
    url: str

    @property
    def path(self) -> Path:
        return LESSONS / self.file

    def source(self, page: int) -> Source:
        return Source(title=self.title, url=self.url, licence=self.licence, credit=self.credit, page=page)


def get_book(language: str) -> Book:
    """language is a code from languages.py."""
    books = json.loads((LESSONS / "books.json").read_text(encoding="utf-8"))
    if language not in books:
        raise AIError(f"There is no book for the language {language!r} yet. Add one to data/lessons/books.json.")
    return Book(**books[language])

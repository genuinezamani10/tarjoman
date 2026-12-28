"""کتابخانهٔ محلی هارنس: ورود کتاب، استخراج متن، تشخیص فصل، فراداده.

ساختار روی دیسک:
    library/
      index.json                 فهرست کتاب‌ها
      books/<book-id>/
        meta.json                فراداده
        source.<ext>             فایل اصلی (دست‌نخورده)
        text.md                  متن استخراج‌شدهٔ کامل
        chapters/chapter-001.md  فصل‌ها
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from .extract import SUPPORTED_EXTS, extract_text

SUPPORTED = SUPPORTED_EXTS

_CHAPTER_RE = re.compile(
    r"^\s*(?:#{1,3}\s*)?"
    r"(chapter\s+\d+|فصل\s+[\d۰-۹]+|بخش\s+[\d۰-۹]+|prologue|epilogue|پیش‌گفتار|پس‌گفتار)"
    r"\b.*$",
    re.IGNORECASE | re.MULTILINE,
)


@dataclass
class BookMeta:
    book_id: str
    title: str
    author: str = ""
    language: str = ""
    source_file: str = ""
    chapters: int = 0
    words: int = 0
    imported_at: str = ""
    chapter_titles: list[str] = field(default_factory=list)
    section: str = ""  # تألیفی / ترجمه‌شده — پایگاه‌های جدا، قاطی نشوند
    pages: int = 0
    extraction: str = ""


def _slug(text: str) -> str:
    s = re.sub(r"[^\w\-]+", "-", text.strip().lower(), flags=re.UNICODE).strip("-")
    return s[:60] or "book"


def split_chapters(text: str) -> list[tuple[str, str]]:
    """متن را بر اساس سرعنوان فصل‌ها می‌برد؛ اگر فصلی پیدا نشد یک فصل برمی‌گرداند."""
    matches = list(_CHAPTER_RE.finditer(text))
    if not matches:
        return [("متن کامل", text.strip())]
    chapters: list[tuple[str, str]] = []
    preface = text[: matches[0].start()].strip()
    if len(preface) > 200:
        chapters.append(("آغاز", preface))
    for i, m in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        body = text[m.start():end].strip()
        chapters.append((m.group(0).strip().lstrip("# ").strip(), body))
    return chapters


class Library:
    """کتابخانهٔ محلی؛ ریشه پیش‌فرض: <پروژه>/library"""

    def __init__(self, root: Path | str | None = None):
        self.root = Path(root) if root else Path(__file__).resolve().parent.parent / "library"
        self.books_dir = self.root / "books"
        self.index_path = self.root / "index.json"
        self.books_dir.mkdir(parents=True, exist_ok=True)

    # ---------- فهرست ----------
    def _load_index(self) -> list[dict]:
        if self.index_path.exists():
            return json.loads(self.index_path.read_text(encoding="utf-8"))
        return []

    def _save_index(self, items: list[dict]) -> None:
        self.index_path.write_text(
            json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    def list_books(self) -> list[BookMeta]:
        return [BookMeta(**d) for d in self._load_index()]

    def get(self, book_id: str) -> BookMeta | None:
        for b in self.list_books():
            if b.book_id == book_id:
                return b
        return None

    # ---------- ورود کتاب ----------
    def import_book(
        self,
        source: Path | str,
        title: str | None = None,
        author: str = "",
        language: str = "",
    ) -> BookMeta:
        """کتاب را وارد کتابخانه می‌کند: کپی فایل اصلی، استخراج متن، برش فصل‌ها."""
        src = Path(source)
        if not src.exists():
            raise FileNotFoundError(f"فایل پیدا نشد: {src}")
        if src.suffix.lower() not in SUPPORTED:
            raise ValueError(f"فرمت پشتیبانی نمی‌شود: {src.suffix}")
        title = title or src.stem.replace("_", " ").replace("-", " ").strip()
        digest = hashlib.sha1(src.read_bytes()).hexdigest()[:8]
        book_id = f"{_slug(title)}-{digest}"
        if self.get(book_id):
            return self.get(book_id)  # همان کتاب قبلاً وارد شده

        text = extract_text(src)
        chapters = split_chapters(text)
        book_dir = self.books_dir / book_id
        (book_dir / "chapters").mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, book_dir / f"source{src.suffix.lower()}")
        (book_dir / "text.md").write_text(text, encoding="utf-8")
        for i, (_t, body) in enumerate(chapters, 1):
            (book_dir / "chapters" / f"chapter-{i:03d}.md").write_text(
                body, encoding="utf-8"
            )
        meta = BookMeta(
            book_id=book_id,
            title=title,
            author=author,
            language=language,
            source_file=src.name,
            chapters=len(chapters),
            words=len(text.split()),
            imported_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
            chapter_titles=[t for t, _ in chapters],
        )
        (book_dir / "meta.json").write_text(
            json.dumps(asdict(meta), ensure_ascii=False, indent=2), encoding="utf-8"
        )
        items = self._load_index()
        items.append(asdict(meta))
        self._save_index(items)
        return meta

    def chapter_text(self, book_id: str, chapter: int) -> str:
        p = self.books_dir / book_id / "chapters" / f"chapter-{chapter:03d}.md"
        if not p.exists():
            raise FileNotFoundError(f"فصل {chapter} از کتاب {book_id} پیدا نشد.")
        return p.read_text(encoding="utf-8")

    def full_text(self, book_id: str) -> str:
        p = self.books_dir / book_id / "text.md"
        if not p.exists():
            raise FileNotFoundError(f"کتاب {book_id} پیدا نشد.")
        return p.read_text(encoding="utf-8")

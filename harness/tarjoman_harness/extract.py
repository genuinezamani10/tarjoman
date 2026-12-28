"""استخراج متن ورودی هارنس — MarkItDown مسیر پیش‌فرض اسناد است.

PDF/DOCX/PPTX/XLSX/EPUB/HTML به‌صورت پیش‌فرض و بدون هیچ گزینهٔ اضافه‌ای
از MarkItDown نصب‌شده در ~/workspace/tools/markitdown-venv رد می‌شوند
(نسخهٔ 0.1.10 با افزونه‌های PDF/Word/PowerPoint/Excel).
TXT/Markdown مستقیم خوانده می‌شوند؛ این خواندن مستقیم فقط پشتیبان است.
مسیر MarkItDown با متغیر محیطی TARJOMAN_MARKITDOWN قابل جابه‌جایی است.
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

DEFAULT_MARKITDOWN = Path.home() / "workspace/tools/markitdown-venv/bin/markitdown"
TEXT_EXTS = {".txt", ".md", ".markdown"}
DOCUMENT_EXTS = {".pdf", ".docx", ".pptx", ".xlsx", ".epub", ".html", ".htm"}
SUPPORTED_EXTS = TEXT_EXTS | DOCUMENT_EXTS


def markitdown_path() -> Path:
    """مسیر اجرایی MarkItDown؛ پیش‌فرض نصب محلی، قابل تنظیم با محیط."""
    return Path(os.environ.get("TARJOMAN_MARKITDOWN") or DEFAULT_MARKITDOWN)


def extract_text(path: Path | str) -> str:
    """متن فایل ورودی را بیرون می‌کشد؛ سندها پیش‌فرض با MarkItDown."""
    p = Path(path)
    ext = p.suffix.lower()
    if ext in TEXT_EXTS:
        return p.read_text(encoding="utf-8", errors="replace")
    if ext not in DOCUMENT_EXTS:
        raise ValueError(
            f"فرمت پشتیبانی نمی‌شود: {ext} (پشتیبانی: {sorted(SUPPORTED_EXTS)})"
        )
    binary = markitdown_path()
    if not binary.exists():
        raise RuntimeError(
            "MarkItDown پیدا نشد؛ استخراج پیش‌فرض اسناد "
            "(PDF/DOCX/PPTX/XLSX/EPUB/HTML) به آن نیاز دارد. "
            f"مسیر مورد انتظار: {binary} — یا آن را نصب کن یا مسیر درست را "
            "در متغیر محیطی TARJOMAN_MARKITDOWN بگذار. "
            "خواندن مستقیم فقط برای TXT/Markdown پشتیبان است."
        )
    out = subprocess.run(
        [str(binary), str(p)], capture_output=True, text=True, timeout=600
    )
    if out.returncode != 0:
        raise RuntimeError(
            f"استخراج متن با MarkItDown ناموفق بود ({p.name}): {out.stderr[-500:]}"
        )
    return out.stdout

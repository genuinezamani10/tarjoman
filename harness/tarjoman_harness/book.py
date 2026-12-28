"""ترجمهٔ فصل‌به‌فصل یک کتاب از کتابخانه، با واژگان مشترک و گزارش بازبینی.

خروجی هر کتاب:
    library/books/<book-id>/translation/
      chapter-001.fa.md      ترجمهٔ هر فصل
      review-report.fa.md    گزارش بازبینی فارسی (ایراد، تلاش دوباره، پرچم)
      book.fa.md             همهٔ فصل‌های ترجمه‌شده در یک فایل (برای PDF)
      book.fa.html           نسخهٔ رنگی HTML همان book.fa.md (استاندارد تحویل)
واژگان مشترک: glossary.json تأییدشدهٔ همان کتاب، برای همهٔ فصل‌ها.
"""
from __future__ import annotations

from pathlib import Path

from .glossary import Glossary
from .markdown_style import markdown_to_html, normalize_markdown
from .pipeline import translate_text
from .style import resolve_style_guide
from .prompts import default_register
from .terms import ensure_locked_glossary


def book_glossary(book_dir: Path) -> Glossary:
    return Glossary(path=book_dir / "glossary.json")


def book_register(book_dir: Path, mode: str, register: str = "") -> str:
    """لحن کتاب یک بار انتخاب و در پوشه‌اش ثبت می‌شود تا فصل‌های بعدی
    همان لحن را نگه دارند؛ انتخاب صریح تازه ثبت قبلی را عوض می‌کند."""
    path = book_dir / "register.txt"
    if register:
        path.write_text(register + "\n", encoding="utf-8")
        return register
    if path.exists() and path.read_text(encoding="utf-8").strip():
        return path.read_text(encoding="utf-8").strip()
    chosen = default_register(mode)
    path.write_text(chosen + "\n", encoding="utf-8")
    return chosen


def translate_book(library, book_id: str, provider, chapters: list[int] | None = None,
                   mode: str = "novel", style: str = "common",
                   register: str = "") -> dict:
    """style: common راهنمای مشترک پایگاه تألیفی (پیش‌فرض)، off خاموش،
    یا شناسهٔ یک کتاب تألیفی برای پروفایل سبک همان کتاب."""
    meta = library.get(book_id)
    if not meta:
        raise FileNotFoundError(f"کتاب پیدا نشد: {book_id}")
    book_dir = library.books_dir / book_id
    out_dir = book_dir / "translation"
    out_dir.mkdir(parents=True, exist_ok=True)
    # واژگان پیش از ترجمهٔ هر قطعه قفل می‌شود: تأییدشده برنده است،
    # وگرنه پیش‌نویس خودکار ساخته و برای این اجرا قفل می‌شود
    glossary = ensure_locked_glossary(book_dir, library.full_text(book_id),
                                      provider, mode=mode)
    register = book_register(book_dir, mode, register)
    style_guide = resolve_style_guide(library, style)
    todo = chapters or list(range(1, meta.chapters + 1))

    results = []
    for n in todo:
        text = library.chapter_text(book_id, n)
        title = meta.chapter_titles[n - 1] if n - 1 < len(meta.chapter_titles) else f"فصل {n}"
        result = translate_text(text, provider, mode=mode, glossary=glossary,
                                title=f"{meta.title} — {title}",
                                style_guide=style_guide, register=register)
        out_path = out_dir / f"chapter-{n:03d}.fa.md"
        out_path.write_text(result.markdown, encoding="utf-8")
        results.append({"chapter": n, "title": title, "path": out_path,
                        "chunks": result.chunks, "retries": result.retries,
                        "issues": result.issues, "markdown": result.markdown})

    # فایل یکپارچهٔ فصل‌های ترجمه‌شدهٔ موجود (برای PDF کل کتاب)
    parts = []
    for n in range(1, meta.chapters + 1):
        p = out_dir / f"chapter-{n:03d}.fa.md"
        if p.exists():
            parts.append(p.read_text(encoding="utf-8"))
    book_md = out_dir / "book.fa.md"
    book_html = out_dir / "book.fa.html"
    if parts:
        whole = normalize_markdown(
            "\n\n".join(parts),
            default_code_lang="python" if mode == "textbook" else "")
        book_md.write_text(whole, encoding="utf-8")
        # نسخهٔ رنگی کنار Markdown و PDF، از همان متن نهایی
        book_html.write_text(markdown_to_html(whole, title=meta.title),
                             encoding="utf-8")

    report = _review_report(meta, results, glossary, style=style,
                            style_applied=bool(style_guide))
    report_path = out_dir / "review-report.fa.md"
    report_path.write_text(report, encoding="utf-8")
    return {"results": results, "report_path": report_path, "book_md": book_md,
            "book_html": book_html, "out_dir": out_dir}


def _review_report(meta, results: list[dict], glossary: Glossary,
                   style: str = "common", style_applied: bool = False) -> str:
    lines = [f"# گزارش بازبینی ترجمهٔ «{meta.title}»", ""]
    total_issues = sum(len(r["issues"]) for r in results)
    total_retries = sum(r["retries"] for r in results)
    style_line = ("خاموش" if style in {"off", "none", ""}
                  else "راهنمای سبک مشترک پایگاه تألیفی" if style == "common"
                  else f"پروفایل سبک کتاب {style}")
    if style not in {"off", "none", ""} and not style_applied:
        style_line += " (هنوز ساخته نشده؛ بدون سبک ترجمه شد)"
    final_lint = sum(1 for r in results for i in r["issues"]
                     if i.kind.startswith("final_lint"))
    lines += [
        f"- فصل‌های ترجمه‌شده در این اجرا: {len(results)} از {meta.chapters}",
        f"- سبک ترجمه: {style_line}",
        f"- واژگان قفل‌شدهٔ کتاب (پیش از ترجمه ثابت شد): {len(glossary.items())} ورودی",
        f"- تلاش دوبارهٔ خودکار: {total_retries}",
        f"- ایراد بازبینی باقی‌مانده (فقط در همین گزارش، نه در متن ترجمه): {total_issues}",
        f"- هشدار لینت خروجی نهایی (fa_lint + rtl_output روی متن مونتاژشده؛ "
        f"معیار صفر است و تا صفر نشود ترجمه تمام‌شده نیست): {final_lint}",
        "",
    ]
    for r in results:
        lines.append(f"## فصل {r['chapter']} — {r['title']}")
        lines.append(f"- قطعه‌ها: {r['chunks']} | تلاش دوباره: {r['retries']} | "
                     f"ایراد: {len(r['issues'])}")
        if r["issues"]:
            for i in r["issues"]:
                where = "خروجی نهایی" if i.chunk_index < 0 else f"قطعهٔ {i.chunk_index}"
                lines.append(f"  - ⚠ {where} [{i.kind}] {i.detail}")
        else:
            lines.append("  - بدون ایراد بازبینی ✅")
        lines.append("")
    return "\n".join(lines)

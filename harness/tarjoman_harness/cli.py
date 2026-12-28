"""CLI هارنس ترجمان.

مثال‌ها:
    python3 -m tarjoman_harness.cli import ~/books/novel.epub --author "نام نویسنده"
    python3 -m tarjoman_harness.cli list
    python3 -m tarjoman_harness.cli glossary-extract --book <book-id> --blaze
    python3 -m tarjoman_harness.cli glossary-approve --book <book-id>
    python3 -m tarjoman_harness.cli translate-book --book <book-id> --all --blaze --pdf
    python3 -m tarjoman_harness.cli translate --book <book-id> --chapter 1 --mock
    python3 -m tarjoman_harness.cli pdf out.fa.md --out out.fa.pdf --title "عنوان"
    python3 -m tarjoman_harness.cli html out.fa.md --out out.fa.html
    python3 -m tarjoman_harness.cli style-refresh --blaze
    python3 -m tarjoman_harness.cli translate-book --book <book-id> --chapter 1 --blaze --style common
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .book import book_register, translate_book
from .extract import extract_text
from .glossary import Glossary
from .library import Library
from .pipeline import translate_text
from .providers import (BlazeHelperProvider, MahyalBridgeProvider, MockProvider,
                        ModelConfig, OpenAICompatibleProvider)
from .style import (extract_and_save_profile, refresh_style_layer,
                    resolve_style_guide)
from .terms import (approve_draft, ensure_locked_glossary, extract_candidates,
                    save_draft, suggest_equivalents)


def _provider(args):
    if getattr(args, "mock", False):
        return MockProvider()
    if getattr(args, "blaze", False):
        return BlazeHelperProvider(model=getattr(args, "model", "") or "")
    if getattr(args, "mahyal", False):
        return MahyalBridgeProvider()
    return OpenAICompatibleProvider(
        ModelConfig(model=args.model, base_url=args.base_url, api_key_env=args.api_key_env)
    )


def _style_arg(p):
    p.add_argument("--style", default="common",
                   help="سبک ترجمهٔ رمان: common راهنمای مشترک پایگاه تألیفی "
                        "(پیش‌فرض)، off خاموش، یا شناسهٔ یک کتاب تألیفی "
                        "برای پروفایل سبک همان کتاب")


def _register_arg(p):
    p.add_argument("--register", choices=["textbook", "colloquial", "formal", "literary"],
                   help="لحن قفل‌شدهٔ کتاب: colloquial محاورهٔ صمیمی آموزشی "
                        "(پیش‌فرض کتاب درسی)، formal رسمی، literary ادبی؛ "
                        "در پوشهٔ کتاب ثبت می‌شود و فصل‌های بعدی همان را نگه می‌دارند")


def _model_args(p):
    p.add_argument("--model", default="")
    p.add_argument("--base-url", default="")
    p.add_argument("--api-key-env", default="TARJOMAN_API_KEY")
    p.add_argument("--mock", action="store_true", help="مدل جعلی برای تست")
    p.add_argument("--blaze", action="store_true",
                   help="مدل واقعی از طریق helper محلی Blaze (کلید در گاوصندوق امن)")
    p.add_argument("--fresh", action="store_true",
                   help="بازترجمهٔ کامل از صفر: کش قطعه‌ها خوانده نمی‌شود "
                        "(وقتی استاندارد یا لحن عوض شده و خروجی باید واقعاً تازه باشد)")
    p.add_argument("--mahyal", action="store_true",
                   help="مدل مهیال از راه پل فایلی (توکن‌های خودش، بدون API بیرونی)")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="tarjoman", description="هارنس ترجمان")
    sub = parser.add_subparsers(dest="command", required=True)

    p_import = sub.add_parser("import", help="وارد کردن کتاب به کتابخانه")
    p_import.add_argument("file")
    p_import.add_argument("--title")
    p_import.add_argument("--author", default="")
    p_import.add_argument("--language", default="")
    p_import.add_argument("--library")

    p_list = sub.add_parser("list", help="فهرست کتاب‌های کتابخانه")
    p_list.add_argument("--library")

    p_ge = sub.add_parser("glossary-extract",
                          help="استخراج خودکار واژگان کل کتاب و پیش‌نویس معادل‌ها")
    p_ge.add_argument("--book", required=True)
    p_ge.add_argument("--library")
    p_ge.add_argument("--min-count", type=int, default=2)
    _model_args(p_ge)

    p_ga = sub.add_parser("glossary-approve",
                          help="ادغام پیش‌نویس واژگان در واژگان تأییدشدهٔ کتاب")
    p_ga.add_argument("--book", required=True)
    p_ga.add_argument("--library")

    p_tb = sub.add_parser("translate-book",
                          help="ترجمهٔ فصل‌به‌فصل کتاب با واژگان مشترک و گزارش بازبینی")
    p_tb.add_argument("--book", required=True)
    p_tb.add_argument("--chapter", type=int, help="فقط همین فصل")
    p_tb.add_argument("--all", action="store_true", help="همهٔ فصل‌ها")
    p_tb.add_argument("--pdf", action="store_true", help="در پایان PDF کل کتاب هم ساخته شود")
    p_tb.add_argument("--library")
    _style_arg(p_tb)
    _register_arg(p_tb)
    _model_args(p_tb)

    p_se = sub.add_parser("style-extract",
                          help="استخراج پروفایل سبک یک کتاب تألیفی از متن کاملش")
    p_se.add_argument("--book", required=True)
    p_se.add_argument("--library")
    _model_args(p_se)

    p_sr = sub.add_parser(
        "style-refresh",
        help="پروفایل همهٔ تألیفی‌های متن‌دار + بازسازی راهنمای سبک مشترک؛ "
             "کتاب صوتی بعد از رونویسی با همین دستور خودکار اضافه می‌شود")
    p_sr.add_argument("--force", action="store_true",
                      help="پروفایل‌های موجود هم از نو ساخته شوند")
    p_sr.add_argument("--library")
    _model_args(p_sr)

    p_pdf = sub.add_parser("pdf", help="ساخت PDF راست‌به‌چپ وزیرمتن از Markdown")
    p_pdf.add_argument("file")
    p_pdf.add_argument("--out")
    p_pdf.add_argument("--title", default="")

    p_html = sub.add_parser(
        "html", help="نسخهٔ رنگی HTML راست‌به‌چپ وزیرمتن از Markdown "
                     "(استاندارد تحویل: کنار هر Markdown)")
    p_html.add_argument("file")
    p_html.add_argument("--out")
    p_html.add_argument("--title", default="")

    p_tr = sub.add_parser("translate", help="ترجمهٔ فایل یا فصل کتاب")
    p_tr.add_argument("file", nargs="?")
    p_tr.add_argument("--book", help="شناسهٔ کتاب در کتابخانه")
    p_tr.add_argument("--chapter", type=int, help="شمارهٔ فصل (بدون آن: کل کتاب)")
    p_tr.add_argument("--library")
    p_tr.add_argument("--mode", choices=["article", "textbook", "novel"])
    p_tr.add_argument("--title")
    p_tr.add_argument("--out")
    p_tr.add_argument("--glossary")
    _style_arg(p_tr)
    _register_arg(p_tr)
    _model_args(p_tr)

    args = parser.parse_args(argv)
    if getattr(args, "fresh", False):
        import os
        os.environ["TARJOMAN_NO_CACHE"] = "1"
    library = Library(getattr(args, "library", None))

    if args.command == "import":
        meta = library.import_book(args.file, title=args.title,
                                   author=args.author, language=args.language)
        print(f"وارد شد: {meta.title} | شناسه: {meta.book_id} | "
              f"{meta.chapters} فصل | {meta.words} کلمه")
        return 0

    if args.command == "list":
        books = library.list_books()
        if not books:
            print("کتابخانه خالی است. با دستور import کتاب وارد کن.")
        for b in books:
            print(f"{b.book_id}\t{b.title}\t{b.author}\t{b.chapters} فصل\t{b.words} کلمه")
        return 0

    if args.command == "style-extract":
        path = extract_and_save_profile(library, args.book, _provider(args))
        print(f"پروفایل سبک ساخته شد: {path}")
        return 0

    if args.command == "style-refresh":
        outcome = refresh_style_layer(library, _provider(args), force=args.force)
        for book_id in outcome["included"]:
            meta = library.get(book_id)
            mark = "تازه ساخته شد" if book_id in outcome["new_profiles"] else "موجود بود"
            print(f"✅ «{meta.title}» — {meta.author}: پروفایل سبک {mark}")
        for book_id in outcome["pending"]:
            meta = library.get(book_id)
            print(f"⏳ «{meta.title}» — {meta.author}: هنوز متن کامل ندارد "
                  "(صوتی/در حال رونویسی)؛ بعد از آماده‌شدن متن، همین دستور "
                  "آن را خودکار به راهنمای مشترک اضافه می‌کند.")
        if outcome["guide_path"]:
            print(f"راهنمای سبک مشترک: {outcome['guide_path']}")
        return 0

    if args.command in {"glossary-extract", "glossary-approve", "translate-book"}:
        meta = library.get(args.book)
        if not meta:
            print(f"کتاب پیدا نشد: {args.book}", file=sys.stderr)
            return 1
        book_dir = library.books_dir / args.book

        if args.command == "glossary-extract":
            text = library.full_text(args.book)
            candidates = extract_candidates(text, min_count=args.min_count)
            approved = {e["source"] for e in Glossary(path=book_dir / "glossary.json").items()}
            fresh = [c for c in candidates if c["source"] not in approved]
            if args.mock:
                entries = [{**c, "target": f"[معادل آزمایشی {c['source']}]",
                            "status": "draft"} for c in fresh]
            else:
                entries = suggest_equivalents(fresh, text, _provider(args))
            json_path, md_path = save_draft(book_dir, entries, approved)
            print(f"پیش‌نویس واژگان: {len(entries)} واژهٔ تازه "
                  f"({len(approved)} تأییدشدهٔ قبلی دست نخورد)")
            print(f"برای تأیید/اصلاح: {md_path}")
            print(f"بعد از اصلاح: glossary-approve --book {args.book}")
            return 0

        if args.command == "glossary-approve":
            added = approve_draft(book_dir)
            print(f"{added} واژه به واژگان تأییدشدهٔ کتاب اضافه شد؛ موجودها بازنویسی نشدند.")
            return 0

        # translate-book
        chapters = [args.chapter] if args.chapter else None
        outcome = translate_book(library, args.book, _provider(args),
                                 chapters=chapters, style=args.style, register=args.register or "")
        for r in outcome["results"]:
            print(f"فصل {r['chapter']}: {r['path']} "
                  f"({r['chunks']} قطعه، تلاش دوباره {r['retries']}، "
                  f"ایراد {len(r['issues'])})")
        print(f"گزارش بازبینی: {outcome['report_path']}")
        print(f"نسخهٔ رنگی HTML: {outcome['book_html']}")
        if args.pdf:
            from .pdf import markdown_to_pdf

            pdf_path = outcome["out_dir"] / "book.fa.pdf"
            markdown_to_pdf(outcome["book_md"].read_text(encoding="utf-8"),
                            pdf_path, title=meta.title)
            print(f"PDF کتاب: {pdf_path}")
        return 0

    if args.command == "pdf":
        from .pdf import markdown_to_pdf

        md = Path(args.file).read_text(encoding="utf-8")
        out = args.out or str(Path(args.file).with_suffix(".pdf"))
        print(f"PDF ساخته شد: {markdown_to_pdf(md, out, title=args.title)}")
        return 0

    if args.command == "html":
        from .markdown_style import markdown_to_html, normalize_markdown

        md = normalize_markdown(Path(args.file).read_text(encoding="utf-8"),
                                default_code_lang="python")
        out = Path(args.out or str(Path(args.file).with_suffix(".html")))
        out.write_text(markdown_to_html(md, title=args.title),
                       encoding="utf-8")
        print(f"نسخهٔ رنگی HTML ساخته شد: {out}")
        return 0

    # translate
    provider = _provider(args)
    if args.book:
        meta = library.get(args.book)
        if not meta:
            print(f"کتاب پیدا نشد: {args.book}", file=sys.stderr)
            return 1
        text = (library.chapter_text(args.book, args.chapter)
                if args.chapter else library.full_text(args.book))
        title = args.title or meta.title
        mode = args.mode or "novel"
        # واژگان پیش از ترجمهٔ هر قطعه قفل می‌شود (تأییدشده، وگرنه
        # پیش‌نویس خودکار) و در پوشهٔ کتاب ثبت می‌شود
        glossary = (Glossary(path=args.glossary) if args.glossary else
                    ensure_locked_glossary(library.books_dir / args.book,
                                           library.full_text(args.book),
                                           provider, mode=mode))
        register = book_register(library.books_dir / args.book, mode,
                                 args.register or "")
    elif args.file:
        # سندها (PDF/DOCX/PPTX/XLSX/EPUB/HTML) پیش‌فرض با MarkItDown
        text = extract_text(args.file)
        title, mode = args.title, args.mode
        register = args.register or ""
        if args.glossary:
            glossary = Glossary(path=args.glossary)
        else:
            # فایل مستقیم هم پیش از قطعه‌ها واژگان قفل‌شده می‌گیرد
            from .detect import detect_mode
            import tempfile
            glossary = ensure_locked_glossary(
                Path(tempfile.mkdtemp(prefix="tarjoman-glossary-")),
                text, provider, mode=mode or detect_mode(text))
    else:
        parser.error("یا فایل بده یا --book")

    result = translate_text(text, provider, mode=mode,
                            glossary=glossary, title=title,
                            style_guide=resolve_style_guide(library, args.style),
                            register=register)
    for issue in result.issues:
        where = "خروجی نهایی" if issue.chunk_index < 0 else f"قطعهٔ {issue.chunk_index}"
        print(f"⚠ {where} [{issue.kind}] {issue.detail}", file=sys.stderr)
    final_lint = sum(1 for i in result.issues if i.kind.startswith("final_lint"))
    print(f"هشدار لینت خروجی نهایی: {final_lint} (معیار صفر؛ تا صفر نشود "
          "ترجمه تمام‌شده نیست)", file=sys.stderr)
    if args.out:
        Path(args.out).write_text(result.markdown, encoding="utf-8")
        print(f"نوشته شد: {args.out} ({result.chunks} قطعه، حالت {result.mode})")
        html_out = Path(args.out).with_suffix(".html")
        html_out.write_text(result.html, encoding="utf-8")
        print(f"نسخهٔ رنگی HTML: {html_out}")
    else:
        print(result.markdown)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (RuntimeError, ValueError, FileNotFoundError) as exc:
        print(f"خطا: {exc}", file=sys.stderr)
        raise SystemExit(1)

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tarjoman_harness.chunking import chunk_text
from tarjoman_harness.detect import detect_mode
from tarjoman_harness.glossary import Glossary
from tarjoman_harness.library import Library, split_chapters
from tarjoman_harness.markdown_style import markdown_to_html, normalize_markdown
from tarjoman_harness.pipeline import translate_text
from tarjoman_harness.providers import MockProvider
from tarjoman_harness.review import lint_final_output, review_chunk


def test_detect():
    assert detect_mode("Abstract. Keywords: x. References [1] doi:10.1 et al.") == "article"
    assert detect_mode("Chapter 3\nExercise 3.1 Solve. Example: formula x=2.") == "textbook"
    assert detect_mode('"Where are you?" she whispered. He walked to the door and opened it slowly.') == "novel"
    assert detect_mode("") == "article"


def test_chunking():
    text = "\n\n".join(f"Paragraph {i} " + "word " * 50 for i in range(10))
    chunks = chunk_text(text, max_chars=600)
    assert len(chunks) > 1
    assert chunks[0].index == 0
    assert chunks[1].context_before
    assert chunk_text("") == []
    assert chunk_text("  \n\n ") == []


def test_glossary(tmp_path=None):
    import tempfile, os
    path = os.path.join(tempfile.mkdtemp(), "g.json")
    g = Glossary(path=path, preferred={"harness": "هارنس"})
    g.add("Mahmoud", "محمود", kind="name")
    g.save()
    g2 = Glossary(path=path)
    assert g2.get("Mahmoud") == "محمود"
    assert "Mahmoud" in g2
    assert "Mahmoud = محمود" in g2.render_for_prompt()
    issues = g2.check_consistency("Mahmoud went home.", "او به خانه رفت.")
    assert issues
    assert g2.check_consistency("Mahmoud went home.", "محمود به خانه رفت.") == []


def test_review():
    assert review_chunk(0, "Hello world this is a test.", "")[0].kind in {"empty", "ratio"}
    kinds = {i.kind for i in review_chunk(0, "Same text here.", "Same text here.")}
    assert "untranslated" in kinds
    kinds = {i.kind for i in review_chunk(0, "In 2026 there were 42 cats.", "در سالی گربه‌هایی بودند.")}
    assert "numbers" in kinds
    assert review_chunk(0, "The cat sat on the mat today.", "گربه امروز روی حصیر نشست و خوابید.") == []


def test_pipeline_mock():
    provider = MockProvider()
    result = translate_text("The old man walked home.\n\nHe opened the door.", provider, mode="novel", title="نمونه")
    assert result.markdown.startswith("# نمونه")
    assert result.chunks >= 1
    assert provider.calls


def test_library(tmp_path=None):
    import tempfile
    root = Path(tempfile.mkdtemp()) / "library"
    src = Path(tempfile.mkdtemp()) / "sample.txt"
    src.write_text(
        "Chapter 1\n" + "The rain fell on the old street. " * 30 +
        "\n\nChapter 2\n" + "Morning came with a pale light. " * 30,
        encoding="utf-8",
    )
    lib = Library(root)
    meta = lib.import_book(src, title="Sample Book", author="Test", language="en")
    assert meta.chapters == 2
    assert meta.words > 100
    assert lib.list_books()[0].book_id == meta.book_id
    assert "Chapter 1" in lib.chapter_text(meta.book_id, 1)
    # وارد کردن دوباره همان کتاب، نسخهٔ تکراری نمی‌سازد
    assert lib.import_book(src, title="Sample Book").book_id == meta.book_id
    assert len(lib.list_books()) == 1


def test_split_chapters_no_headings():
    chapters = split_chapters("Just some text without headings.")
    assert len(chapters) == 1




def test_pdf():
    import tempfile
    from tarjoman_harness.pdf import markdown_blocks, markdown_to_pdf

    md = "# رمان نمونه\n\n## فصل ۱\n\nباران بند آمده بود و محمود به خیابان خالی نگاه می‌کرد.\n\n<!-- ⚠ بازبینی قطعهٔ 0: ratio -->\n"
    blocks = markdown_blocks(md)
    assert blocks[0] == (1, "رمان نمونه") and blocks[1] == (2, "فصل ۱")
    assert all("بازبینی" not in t for _l, t in blocks)
    out = Path(tempfile.mkdtemp()) / "sample.pdf"
    markdown_to_pdf(md, out, title="رمان نمونه")
    data = out.read_bytes()
    assert data.startswith(b"%PDF") and len(data) > 5000


def test_terms_and_approve():
    import tempfile
    from tarjoman_harness.terms import (approve_draft, extract_candidates,
                                        save_draft, suggest_equivalents)

    text = ("Mahmoud walked to the old bookshop. Mahmoud met Amir Hosseini there. "
            "Amir Hosseini smiled at Mahmoud. The bookshop was quiet and the "
            "bookshop smelled of rain. Mahmoud left the bookshop at midnight.")
    cands = extract_candidates(text, min_count=2)
    sources = {c["source"] for c in cands}
    assert "Mahmoud" in sources and "Amir Hosseini" in sources

    class FakeProvider:
        def complete(self, system, user):
            return '[{"source": "Mahmoud", "target": "محمود"},' \
                   ' {"source": "Amir Hosseini", "target": "امیر حسینی"}]'

    entries = suggest_equivalents(
        [c for c in cands if c["source"] in {"Mahmoud", "Amir Hosseini"}],
        text, FakeProvider())
    assert {e["target"] for e in entries} == {"محمود", "امیر حسینی"}

    book_dir = Path(tempfile.mkdtemp())
    # واژهٔ تأییدشدهٔ قبلی وارد پیش‌نویس نمی‌شود و بازنویسی نمی‌شود
    g = Glossary(path=book_dir / "glossary.json", preferred={"Mahmoud": "محمودِ تأییدشده"})
    g.save()
    save_draft(book_dir, entries, approved={"Mahmoud"})
    draft = (book_dir / "glossary-draft.fa.md").read_text(encoding="utf-8")
    assert "امیر حسینی" in draft and "Mahmoud" not in draft
    assert approve_draft(book_dir) == 1
    g2 = Glossary(path=book_dir / "glossary.json")
    assert g2.get("Mahmoud") == "محمودِ تأییدشده"
    assert g2.get("Amir Hosseini") == "امیر حسینی"
    assert approve_draft(book_dir) == 0  # ادغام دوباره چیزی را عوض نمی‌کند


def test_translate_book_mock():
    import tempfile
    from tarjoman_harness.book import translate_book

    root = Path(tempfile.mkdtemp()) / "library"
    src = Path(tempfile.mkdtemp()) / "novel.txt"
    src.write_text(
        "Chapter 1\nMahmoud walked home through the rain. He opened the door.\n\n"
        "Chapter 2\nMorning came. Mahmoud wrote one sentence in his notebook.\n",
        encoding="utf-8")
    lib = Library(root)
    meta = lib.import_book(src, title="Sample Novel", language="en")
    g = Glossary(path=lib.books_dir / meta.book_id / "glossary.json",
                 preferred={"Mahmoud": "محمود"})
    g.save()
    outcome = translate_book(lib, meta.book_id, MockProvider())
    assert len(outcome["results"]) == 2
    for r in outcome["results"]:
        assert r["path"].exists()
    report = outcome["report_path"].read_text(encoding="utf-8")
    assert "گزارش بازبینی" in report and "فصل ۱" not in report  # شمارهٔ فصل عددی است
    assert "فصل 1" in report and "فصل 2" in report
    assert outcome["book_md"].exists()


def _make_docx(path):
    import zipfile
    ct = ('<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
          '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
          '<Default Extension="xml" ContentType="application/xml"/>'
          '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>')
    rels = ('<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>')
    doc = ('<?xml version="1.0"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
           '<w:p><w:r><w:t>Chapter 1</w:t></w:r></w:p>'
           '<w:p><w:r><w:t>Mahmoud walked home through the rain and opened the old door.</w:t></w:r></w:p>'
           '</w:body></w:document>')
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("[Content_Types].xml", ct)
        z.writestr("_rels/.rels", rels)
        z.writestr("word/document.xml", doc)


def test_markitdown_default():
    """سندها بدون هیچ گزینهٔ اضافه‌ای پیش‌فرض از MarkItDown رد می‌شوند."""
    import os, tempfile
    from tarjoman_harness.cli import main as cli_main
    from tarjoman_harness.extract import DOCUMENT_EXTS, extract_text

    assert {".pdf", ".docx", ".pptx", ".xlsx", ".epub", ".html"} <= DOCUMENT_EXTS
    tmp = Path(tempfile.mkdtemp())
    docx = tmp / "sample.docx"
    _make_docx(docx)

    # استخراج مستقیم، بدون گزینه
    assert "Mahmoud walked home" in extract_text(docx)

    # ورود به کتابخانه، بدون گزینهٔ اضافه
    lib = Library(tmp / "library")
    meta = lib.import_book(docx, title="Sample Docx", language="en")
    assert "Mahmoud walked home" in lib.full_text(meta.book_id)

    # ترجمهٔ مستقیم فایل سندی از CLI، فقط --mock (بدون گزینهٔ استخراج)
    out = tmp / "out.fa.md"
    assert cli_main(["translate", str(docx), "--mock", "--out", str(out)]) == 0
    assert out.exists() and out.read_text(encoding="utf-8").strip()

    # نبود MarkItDown: خطای روشن فارسی؛ TXT همچنان پشتیبان مستقیم خوانده می‌شود
    old = os.environ.get("TARJOMAN_MARKITDOWN")
    os.environ["TARJOMAN_MARKITDOWN"] = str(tmp / "no-such-markitdown")
    try:
        try:
            extract_text(docx)
            raise AssertionError("باید خطای نبود MarkItDown می‌داد")
        except RuntimeError as exc:
            assert "MarkItDown پیدا نشد" in str(exc)
        txt = tmp / "a.txt"
        txt.write_text("hello", encoding="utf-8")
        assert extract_text(txt) == "hello"
    finally:
        if old is None:
            os.environ.pop("TARJOMAN_MARKITDOWN", None)
        else:
            os.environ["TARJOMAN_MARKITDOWN"] = old


def test_style_profile_and_default_injection():
    """پروفایل سبک تألیفی‌ها ساخته و راهنمای مشترک پیش‌فرضِ دائمی ترجمهٔ رمان است؛
    خاموش فقط با دستور صریح off."""
    import tempfile
    from tarjoman_harness.book import translate_book
    from tarjoman_harness.style import (refresh_style_layer, resolve_style_guide,
                                        sample_passages, style_stats)

    fa_text = ("باران بند آمده بود. محمود به خیابان خالی نگاه کرد. «باز دیر کردی؟» "
               "ساعت‌ساز پیر گفت و خندید. دلش گرفته بود؛ نمی‌دانست چرا. ") * 60
    stats = style_stats(fa_text)
    assert stats["words"] > 500 and stats["avg_sentence_words"] > 0
    assert stats["dialogue_line_pct"] > 0
    assert len(sample_passages(fa_text * 20, count=6)) == 6

    class FakeStyleProvider(MockProvider):
        def complete(self, system, user):
            self.calls.append((system, user))
            if "پروفایل سبک" in system or "راهنمای سبک مشترک" in system:
                return ("## حس و لحن\nلحن آرام و قصه‌گو با ریتم جمله‌های کوتاه و "
                        "دیالوگ طبیعی و محاوره‌ایِ ادبی؛ روایت نزدیک به شخصیت و "
                        "تصویرسازی حسی و ملموس از مکان و زمان.\n\n## بایدها\n"
                        "- جمله‌های کوتاه و زنده.\n- واژگان امروزی و روشن.\n"
                        "- دیالوگ طبیعی، بدون لحن کتابی خشک.")
            return super().complete(system, user)

    root = Path(tempfile.mkdtemp()) / "library"
    lib = Library(root)
    src = Path(tempfile.mkdtemp()) / "fa.txt"
    src.write_text(fa_text, encoding="utf-8")
    meta = lib.import_book(src, title="رمان تألیفی نمونه", author="نویسنده", language="fa")
    # بخش تألیفی را مثل کتابخانهٔ واقعی ثبت کن
    import json as _json
    items = lib._load_index()
    items[0]["section"] = "تألیفی"
    lib._save_index(items)
    meta = lib.get(meta.book_id)

    outcome = refresh_style_layer(lib, FakeStyleProvider())
    assert outcome["included"] == [meta.book_id] and outcome["pending"] == []
    assert (lib.books_dir / meta.book_id / "style-profile.fa.md").exists()
    guide = resolve_style_guide(lib, "common")
    assert "راهنمای سبک مشترک" in guide
    assert "رمان تألیفی نمونه" in resolve_style_guide(lib, meta.book_id)
    assert resolve_style_guide(lib, "off") == ""

    # کتاب خارجی برای ترجمه؛ بدون هیچ گزینهٔ سبک = پیش‌فرض دائمی مشترک
    src_en = Path(tempfile.mkdtemp()) / "en.txt"
    src_en.write_text("Chapter 1\nThe rain had stopped. Mahmoud looked at the empty street.\n",
                      encoding="utf-8")
    en = lib.import_book(src_en, title="Foreign Novel", language="en")

    provider = FakeStyleProvider()
    translate_book(lib, en.book_id, provider)  # هیچ گزینهٔ سبکی داده نشده
    assert provider.calls and "راهنمای سبک پایگاه تألیفی" in provider.calls[0][0]
    report = (lib.books_dir / en.book_id / "translation" / "review-report.fa.md").read_text(encoding="utf-8")
    assert "راهنمای سبک مشترک پایگاه تألیفی" in report

    # خاموش فقط با دستور صریح
    provider_off = FakeStyleProvider()
    translate_book(lib, en.book_id, provider_off, style="off")
    assert all("راهنمای سبک پایگاه تألیفی" not in s for s, _u in provider_off.calls)

    # پروفایل یک کتاب خاص
    provider_book = FakeStyleProvider()
    translate_book(lib, en.book_id, provider_book, style=meta.book_id)
    assert "پروفایل سبک" in provider_book.calls[0][0]


def test_review_negation_footnote_omission():
    # نفی مبدأ در ترجمهٔ مثبت پرچم می‌خورد؛ با نشانهٔ نفی فارسی نه
    kinds = {i.kind for i in review_chunk(
        0, "He did not go to the old house that night.",
        "او آن شب به خانهٔ قدیمی رفت و ماند.")}
    assert "negation" in kinds
    kinds = {i.kind for i in review_chunk(
        0, "He did not go to the old house that night.",
        "او آن شب به خانهٔ قدیمی نرفت و در خانه ماند.")}
    assert "negation" not in kinds
    # نشانهٔ پانویس گمشده و اضافه؛ رقم فارسی معادل رقم لاتین است
    kinds = {i.kind for i in review_chunk(
        0, "The claim is old.[1] It spread quickly.[2]",
        "این ادعا قدیمی است.[۱] به‌سرعت پخش شد.")}
    assert "footnote" in kinds
    kinds = {i.kind for i in review_chunk(
        0, "The claim is old and it spread quickly everywhere.",
        "این ادعا قدیمی است و همه‌جا پخش شد.[3]")}
    assert "footnote" in kinds
    # حذف پاراگراف‌ها
    src = "\n\n".join(f"Paragraph {i} tells part of the long story here."
                       for i in range(4))
    kinds = {i.kind for i in review_chunk(0, src, "فقط یک پاراگراف ماند.")}
    assert "omission" in kinds


def test_targeted_repair_only_flagged():
    """فقط قطعهٔ پرچم‌خورده تعمیر می‌گیرد، با دلیل پرچم در پرامپت؛
    قطعهٔ سالم درخواست دوم نمی‌سازد و خروجی نهایی کامنت پرچم ندارد."""

    class RepairProvider:
        def __init__(self):
            self.calls = []

        def complete(self, system, user):
            self.calls.append((system, user))
            if user.startswith("REPAIR THIS TRANSLATION"):
                assert "numbers" in user  # دلیل پرچم در پرامپت تعمیر است
                assert "PREVIOUS TRANSLATION" in user
                return "در سال ۲۰۲۶، ۴۲ گربه در حیاط خانهٔ قدیمی بودند و بازی می‌کردند."
            return "در سالی گربه‌هایی در حیاط خانهٔ قدیمی بودند و بازی می‌کردند."

    provider = RepairProvider()
    result = translate_text("In 2026 there were 42 cats in the old house yard.",
                            provider, mode="article")
    assert result.retries == 1 and len(provider.calls) == 2
    assert "۴۲" in result.markdown
    assert "<!--" not in result.markdown and "بازبینی" not in result.markdown

    # قطعهٔ سالم: هیچ تعمیری در کار نیست
    class CleanProvider:
        def __init__(self):
            self.calls = []

        def complete(self, system, user):
            self.calls.append((system, user))
            return "گربه امروز روی حصیر نشست و بعد در آفتاب گرم خوابید."

    clean = CleanProvider()
    result = translate_text("The cat sat on the mat today and slept.",
                            clean, mode="article")
    assert result.retries == 0 and len(clean.calls) == 1


def test_quota_stops_immediately_and_cache_resumes():
    """429 دوباره تلاش نمی‌شود؛ قطعهٔ تمام‌شده در کش می‌ماند و اجرای
    بعدی بدون درخواست تازه برای آن ادامه می‌دهد."""
    import os, tempfile, urllib.error
    from tarjoman_harness.providers import (ModelConfig,
                                           OpenAICompatibleProvider, QuotaError)

    os.environ["TARJOMAN_TEST_KEY"] = "test-only"
    os.environ["TARJOMAN_RETRY_DELAY"] = "0"
    attempts = []

    def fake_urlopen(req, timeout=0):
        attempts.append(req)
        raise urllib.error.HTTPError(req.full_url, 429, "Too Many Requests",
                                     None, None)

    import tarjoman_harness.providers as providers
    real_urlopen = providers.urllib.request.urlopen
    providers.urllib.request.urlopen = fake_urlopen
    try:
        p = OpenAICompatibleProvider(ModelConfig(
            model="m", base_url="https://example.invalid/v1",
            api_key_env="TARJOMAN_TEST_KEY"))
        try:
            p.complete("s", "u")
            raise AssertionError("باید QuotaError می‌داد")
        except QuotaError:
            pass
        assert len(attempts) == 1  # هیچ تلاش دوباره‌ای روی سهمیه نیست
    finally:
        providers.urllib.request.urlopen = real_urlopen
        os.environ.pop("TARJOMAN_TEST_KEY", None)
        os.environ.pop("TARJOMAN_RETRY_DELAY", None)

    # کش: قطعهٔ اول تمام، قطعهٔ دوم سهمیه؛ اجرا بعداً از کش ادامه می‌دهد
    cache = Path(tempfile.mkdtemp()) / "cache"
    os.environ["TARJOMAN_CHUNK_CACHE"] = str(cache)
    text = ("The old man walked home through the rain.\n\n"
            "He opened the door and lit the small lamp.")
    try:
        class QuotaOnSecond:
            def __init__(self):
                self.calls = 0

            def complete(self, system, user):
                self.calls += 1
                if self.calls == 2:
                    raise QuotaError("429 quota")
                return "پیرمرد زیر باران به خانه برگشت و در را باز کرد."

        first = QuotaOnSecond()
        try:
            translate_text(text, first, mode="novel", max_chars=60)
            raise AssertionError("باید با سهمیه متوقف می‌شد")
        except QuotaError:
            pass
        assert list(cache.glob("*.md"))  # قطعهٔ تمام‌شده در کش است

        class Counting(MockProvider):
            pass

        second = Counting()
        result = translate_text(text, second, mode="novel", max_chars=60)
        assert result.chunks == 2
        assert len(second.calls) == 1  # فقط قطعهٔ باقی‌مانده درخواست ساخت
    finally:
        os.environ.pop("TARJOMAN_CHUNK_CACHE", None)


def test_timeout_splits_chunk_and_continues():
    """timeout روی قطعهٔ بزرگ: قطعه خودکار کوچک‌تر می‌شود و ترجمه کامل
    می‌شود؛ خطای سهمیه خرد نمی‌شود."""
    from tarjoman_harness.providers import ProviderTimeoutError, QuotaError

    long_para = " ".join(
        f"Sentence number {i} tells a small part of the story."
        for i in range(30))

    class TimeoutOnLarge:
        def __init__(self):
            self.calls = []

        def complete(self, system, user):
            self.calls.append(user)
            body = user.split("TRANSLATE THIS:\n", 1)[-1]
            body = body.split("\n\nCONTEXT AFTER", 1)[0]
            if len(body) > 900:
                raise ProviderTimeoutError("model took too long (timeout)")
            return "ترجمهٔ این بخش از قصه با جمله‌های کامل و روشن انجام شد."

    provider = TimeoutOnLarge()
    result = translate_text(long_para, provider, mode="novel", max_chars=3000)
    assert result.markdown.strip()
    assert len(provider.calls) >= 3  # یک تلاش بزرگ + بخش‌های کوچک‌تر

    class QuotaProvider:
        def __init__(self):
            self.calls = 0

        def complete(self, system, user):
            self.calls += 1
            raise QuotaError("429")

    quota = QuotaProvider()
    try:
        translate_text(long_para, quota, mode="novel", max_chars=3000)
        raise AssertionError("باید QuotaError می‌داد")
    except QuotaError:
        pass
    assert quota.calls == 1  # سهمیه خرد و دوباره تلاش نمی‌شود


def test_locked_glossary_injected_and_synonym_flagged():
    """واژگان پیش از ترجمه قفل و در پرامپت هر قطعه و تعمیر تزریق می‌شود؛
    مترادف ردشده و نبود معادل قفل‌شده پرچم می‌خورد."""
    import tempfile
    from tarjoman_harness.terms import ensure_locked_glossary, extract_candidates

    # اصطلاح فنی کوتاه کتاب درسی پیدا می‌شود، نه فقط اسم خاص
    text = ("A list is ordered. Change the list and sort the list. "
            "A function returns a value. Call the function in the notebook. "
            "The notebook shows the value and the function result.")
    sources = {c["source"] for c in extract_candidates(text, technical=True)}
    assert {"list", "function", "notebook", "value"} <= sources

    # بدون واژگان تأییدشده، پیش‌نویس خودکار ساخته و برای اجرا قفل می‌شود
    class GlossaryProvider:
        def __init__(self):
            self.calls = []

        def complete(self, system, user):
            self.calls.append((system, user))
            if "ONLY a JSON array" in system:
                return ('[{"source": "list", "target": "لیست"},'
                        ' {"source": "function", "target": "تابع"},'
                        ' {"source": "notebook", "target": "نوت‌بوک"},'
                        ' {"source": "value", "target": "مقدار"}]')
            return "لیست مرتب است و تابع در نوت‌بوک مقدار را برمی‌گرداند."

    book_dir = Path(tempfile.mkdtemp())
    provider = GlossaryProvider()
    glossary = ensure_locked_glossary(book_dir, text, provider, mode="textbook")
    assert glossary.get("list") == "لیست"
    assert (book_dir / "locked-glossary.json").exists()
    assert (book_dir / "glossary-draft.json").exists()

    # تزریق در پرامپت قطعه: معادل قفل‌شده و قانون یک معادل برای هر مفهوم
    result = translate_text(text, provider, mode="textbook", glossary=glossary)
    chunk_calls = [(s, u) for s, u in provider.calls
                   if "TRANSLATE THIS" in u]
    assert chunk_calls and "list = لیست" in chunk_calls[0][0]
    assert "مترادف" in chunk_calls[0][0]
    # قانون ضدگرته‌برداری در پرامپت کتاب درسی هست
    assert "ضدگرته‌برداری" in chunk_calls[0][0]
    # استاندارد نهایی لحن کتاب درسی علی در پرامپت قفل است
    for rule in ("می‌تونید", "می‌خواید", "نیازی نیست", "کافیه", "حواستون باشه",
                 "نکتهٔ جالب اینه که", "فرض کنید", "کنار دانشجو",
                 "جمله‌ها کوتاه‌تر و مستقیم‌تر", "خفن", "باحال",
                 "در توضیح مفاهیم لحن گفتاری", "عنوان‌ها، نام",
                 "دقت و نظم آموزشی", "اصطلاح تخصصی"):
        assert rule in chunk_calls[0][0], rule
    # قانون کد کتاب درسی: کامنت فارسی، رقم لاتین توضیح کد، بک‌تیک خروجی
    assert "کامنت‌های داخل کد هم به فارسی" in chunk_calls[0][0]
    assert "رقم لاتین" in chunk_calls[0][0]
    kinds = {i.kind for i in review_chunk(
        0, "Run it.", "اجرا کنید:\n\n```python\nx = ۴  # add to the end of list\n```")}
    assert "code_digits" in kinds and "code_comment" in kinds
    from tarjoman_harness.book import book_register
    reg_dir = Path(tempfile.mkdtemp())
    assert book_register(reg_dir, "textbook") == "textbook"
    assert book_register(reg_dir, "article") == "textbook"  # ثبت قبلی می‌ماند
    assert book_register(reg_dir, "article", "formal") == "formal"
    assert not [i for i in result.issues if i.kind == "glossary"]

    # مترادف ردشده پرچم می‌خورد، حتی اگر معادل قفل‌شده هم در قطعه باشد
    locked = Glossary(preferred={
        "list": {"target": "لیست", "variants": ["فهرست"]},
        "call": {"target": "صدا زدن", "variants": ["فراخوانی"],
                 "forms": ["صدا بزنید"]}})
    kinds = [i.detail for i in review_chunk(
        0, "Change the list and call it.",
        "لیست را تغییر بده و فهرست را فراخوانی کن.", locked)
        if i.kind == "glossary"]
    assert any("فهرست" in d for d in kinds)
    assert any("فراخوانی" in d for d in kinds)
    # شکل صرفی مجاز معادل قفل‌شده گمشده حساب نمی‌شود
    assert review_chunk(0, "Call the function now.",
                        "تابع را صدا بزنید.", locked) == [] or all(
        i.kind != "glossary" for i in review_chunk(
            0, "Call the function now.", "تابع را صدا بزنید.", locked))
    # مبدأ با جمع انگلیسی هم معادل قفل‌شده می‌خواهد
    assert locked.check_consistency("Lists are ordered.", "مرتب‌اند.")


def test_register_change_bypasses_cache_and_bridge_never_stale():
    """باگ 2026-12-26: بازترجمه با لحن تازه همان متن قبلی را برمی‌گرداند.

    دو علت: پل مهیال پاسخ کهنهٔ هم‌شماره را می‌خواند و کش باید با
    عوض‌شدن لحن/استاندارد کلید تازه بسازد."""
    import os, tempfile, threading, time
    from pathlib import Path as _P
    from tarjoman_harness.providers import MahyalBridgeProvider

    # ۱) عوض‌شدن لحن یعنی درخواست تازه به مدل، نه کش قبلی
    cache = tempfile.mkdtemp()
    os.environ["TARJOMAN_CHUNK_CACHE"] = cache
    os.environ.pop("TARJOMAN_NO_CACHE", None)
    text = "Chapter 1\nExercise: solve x = 2 and explain the function clearly."
    p1 = MockProvider()
    translate_text(text, p1, mode="textbook", register="formal")
    assert len(p1.calls) >= 1
    p2 = MockProvider()
    translate_text(text, p2, mode="textbook", register="formal")
    assert p2.calls == [], "همان لحن باید از کش بیاید"
    p3 = MockProvider()
    translate_text(text, p3, mode="textbook", register="textbook")
    assert len(p3.calls) >= 1, "لحن تازه باید ترجمهٔ تازه بسازد، نه کش قبلی"
    # --fresh: حتی با همان لحن، کش خوانده نمی‌شود
    os.environ["TARJOMAN_NO_CACHE"] = "1"
    p4 = MockProvider()
    translate_text(text, p4, mode="textbook", register="textbook")
    assert len(p4.calls) >= 1
    os.environ.pop("TARJOMAN_NO_CACHE", None)
    os.environ.pop("TARJOMAN_CHUNK_CACHE", None)

    # ۲) پل مهیال: پاسخ کهنهٔ اجرای قبلی هرگز برگردانده نمی‌شود
    bridge = _P(tempfile.mkdtemp())
    (bridge / "request-001.json").write_text("{}", encoding="utf-8")
    (bridge / "response-001.md").write_text("ترجمهٔ کهنه", encoding="utf-8")
    provider = MahyalBridgeProvider(bridge_dir=str(bridge))
    def _answer():
        for _ in range(100):
            reqs = sorted(bridge.glob("request-*.json"))
            fresh = [r for r in reqs if r.name != "request-001.json"]
            if fresh:
                n = fresh[0].stem.split("-")[-1]
                (bridge / f"response-{n}.md").write_text(
                    "ترجمهٔ تازه", encoding="utf-8")
                return
            time.sleep(0.05)
    t = threading.Thread(target=_answer); t.start()
    out = provider.complete("sys", "user")
    t.join()
    assert out == "ترجمهٔ تازه", out


def test_final_output_lint_zero_warning_baseline():
    """معیار صفر هشدار: لینت روی خروجی نهایی مونتاژشده اجرا می‌شود و خط
    فارسیِ شروع‌شده با واژهٔ لاتین (bidi-start) پرچم می‌خورد؛ متن تمیز
    هیچ پرچم final_lint نمی‌گیرد. اگر اسکیل persian-writing نصب نباشد،
    پرچم final_lint_unavailable می‌آید تا صفر اثبات‌نشده تمام‌شده نباشد."""
    dirty = "# عنوان\n\n* str: برای نگهداری متن؛ مثل اسم یا یک جمله.\n"
    issues = lint_final_output(dirty, register="textbook")
    kinds = {i.kind for i in issues}
    if "final_lint_unavailable" in kinds:
        return  # ابزار نیست؛ همین پرچم یعنی معیار بررسی نشده است
    assert "final_lint" in kinds, issues
    assert any("bidi-start" in i.detail or "latin-start" in i.detail
               for i in issues), issues
    assert all(i.chunk_index == -1 for i in issues)

    clean = "# عنوان\n\n* ‏str: برای نگهداری متن؛ مثل اسم یا یک جمله.\n"
    assert lint_final_output(clean, register="textbook") == []

    # در خط لوله هم خروجی مونتاژشده لینت می‌شود، نه فقط قطعه‌ها
    class BidiProvider:
        def complete(self, system, user):
            return "* str: برای نگهداری متن؛ مثل اسم، نام شهر یا یک جمله."

    result = translate_text("str holds text.", BidiProvider(),
                            mode="textbook", register="textbook")
    assert any(i.kind == "final_lint" for i in result.issues), result.issues


def test_markdown_delivery_standard():
    """استاندارد تحویل علی: چارچوب یکدست Markdown (خط خالی بین بلوک‌ها،
    فنس کد با نام زبان، محتوای کد دست‌نخورده) و نسخهٔ رنگی HTML
    راست‌به‌چپ بدون جاوااسکریپت کنار هر تحویل."""
    messy = ("# عنوان\n## ۱. بخش\nمتن با `print()` و مقدار `\"12\"`.\n"
             "* رشتهٔ `str`: متن\n* عدد صحیح `int`: عدد\n"
             "```\nx = 1  # کامنت\n\nprint(x)\n```\n"
             "| نوع | نمونه |\n|---|---|\n| لیست | `[1, 2]` |\n\n\n"
             "پاراگراف پایانی.")
    clean = normalize_markdown(messy, default_code_lang="python")
    assert "```python\nx = 1  # کامنت\n\nprint(x)\n```" in clean, clean
    assert "# عنوان\n\n## ۱. بخش\n\nمتن" in clean, clean
    assert "\n\n\n" not in clean, clean
    assert clean.endswith("پاراگراف پایانی.\n"), clean

    page = markdown_to_html(clean)
    assert '<html dir="rtl" lang="fa">' in page
    assert "<script" not in page
    assert "<h1>عنوان</h1>" in page and "<h2>۱. بخش</h2>" in page
    assert "<code>print()</code>" in page
    assert '<pre dir="ltr">' in page and "tok-num" in page
    assert "<table>" in page and "<th>نوع</th>" in page
    assert "Vazirmatn" in page

    # در خط لوله هم مونتاژ نهایی چارچوب می‌گیرد و HTML همراهش است
    class MdProvider:
        def complete(self, system, user):
            return "## ۱. بخش\nمتن.\n```\nx = 1\n```"
    result = translate_text("Section text.", MdProvider(),
                            mode="textbook", register="textbook")
    assert "```python" in result.markdown, result.markdown
    assert '<html dir="rtl" lang="fa">' in result.html


if __name__ == "__main__":
    test_detect(); test_chunking(); test_glossary(); test_review()
    test_pipeline_mock(); test_library(); test_split_chapters_no_headings()
    test_pdf(); test_terms_and_approve(); test_translate_book_mock()
    test_markitdown_default()
    test_style_profile_and_default_injection()
    test_review_negation_footnote_omission()
    test_targeted_repair_only_flagged()
    test_quota_stops_immediately_and_cache_resumes()
    test_timeout_splits_chunk_and_continues()
    test_locked_glossary_injected_and_synonym_flagged()
    test_register_change_bypasses_cache_and_bridge_never_stale()
    test_final_output_lint_zero_warning_baseline()
    test_markdown_delivery_standard()
    print("ALL TESTS PASSED")

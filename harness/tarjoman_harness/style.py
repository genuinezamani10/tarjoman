"""لایهٔ پروفایل سبک پایگاه تألیفی ترجمان.

از متن کامل هر رمان تألیفی، پروفایل سبک نویسنده استخراج می‌شود:
آمار قطعی متن (ریتم و طول جمله، دیالوگ، نشانه‌گذاری، واژگان پرتکرار)
+ تحلیل کیفی مدل روی نمونه‌هایی از چند بخش کتاب. متن کتاب در پروفایل
نقل نمی‌شود؛ فقط توصیف سبک و آمار می‌ماند.

پروفایل‌های تکی در یک «راهنمای سبک مشترک» سنتز می‌شوند و آن راهنما
(یا پروفایل یک کتاب خاص) موقع ترجمهٔ رمان به پرامپت تزریق می‌شود.

روی دیسک:
    library/books/<book-id>/style-profile.fa.md   پروفایل سبک همان کتاب
    library/books/<book-id>/style-profile.json    آمار + فرادادهٔ تولید
    library/style/common-style-guide.fa.md        راهنمای سبک مشترک پایگاه
    library/style/style-index.json                کتاب‌های واردشده و در انتظار
"""
from __future__ import annotations

import json
import re
import statistics
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

# کتابی «متن‌دار» است که متن استخراج‌شده‌اش از این حد بزرگ‌تر باشد؛
# کتاب‌های صوتی در حال رونویسی زیر این حدند و در فهرست انتظار می‌مانند.
MIN_TEXT_CHARS = 5000

_FA_STOPWORDS = {
    "و", "در", "به", "از", "که", "را", "با", "است", "بود", "شد", "می", "نمی",
    "این", "آن", "او", "من", "تو", "ما", "شما", "آنها", "ها", "های", "یک", "دو",
    "بر", "بی", "تا", "اگر", "اما", "یا", "هم", "نیز", "برای", "روی", "زیر",
    "پس", "پیش", "چون", "چه", "کی", "کجا", "چرا", "هر", "هیچ", "همه", "دیگر",
    "خود", "کرد", "گفت", "دارد", "داشت", "شود", "می‌شود", "می‌کرد", "می‌گفت",
    "نبود", "هست", "نیست", "خواهد", "باید", "شاید", "هنوز", "فقط", "خیلی",
    "مثل", "وقتی", "بعد", "قبل", "بین", "سر", "دست", "چشم", "دل",
}
_WORD_RE = re.compile(r"[^\W\d_]+(?:‌[^\W\d_]+)*", re.UNICODE)
_SENT_RE = re.compile(r"[^.!؟?…\n]+[.!؟?…]+|[^.!؟?…\n]+$", re.MULTILINE)


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in _SENT_RE.findall(text) if len(s.strip()) > 2]


def style_stats(text: str) -> dict:
    """آمار قطعی سبک: ریتم جمله، پاراگراف، دیالوگ، نشانه‌گذاری، واژگان."""
    words = _WORD_RE.findall(text)
    sents = _sentences(text)
    sent_lens = [len(_WORD_RE.findall(s)) for s in sents]
    sent_lens = [n for n in sent_lens if n > 0]
    paras = [p for p in re.split(r"\n\s*\n", text) if p.strip()]
    para_lens = [len(_WORD_RE.findall(p)) for p in paras]
    lines = [ln for ln in text.splitlines() if ln.strip()]
    dialogue_lines = [ln for ln in lines if "«" in ln or ln.strip().startswith(("—", "- ", "–"))]
    n_words = max(len(words), 1)
    content = [w for w in words if w not in _FA_STOPWORDS and len(w) > 2]
    top = Counter(content).most_common(25)
    return {
        "words": len(words),
        "sentences": len(sent_lens),
        "avg_sentence_words": round(statistics.mean(sent_lens), 1) if sent_lens else 0,
        "median_sentence_words": statistics.median(sent_lens) if sent_lens else 0,
        "pct_short_sentences_le6": round(
            100 * sum(1 for n in sent_lens if n <= 6) / max(len(sent_lens), 1), 1),
        "pct_long_sentences_ge25": round(
            100 * sum(1 for n in sent_lens if n >= 25) / max(len(sent_lens), 1), 1),
        "paragraphs": len(paras),
        "avg_paragraph_words": round(statistics.mean(para_lens), 1) if para_lens else 0,
        "dialogue_line_pct": round(100 * len(dialogue_lines) / max(len(lines), 1), 1),
        "questions_per_1000_words": round(1000 * text.count("؟") / n_words, 1),
        "exclamations_per_1000_words": round(1000 * text.count("!") / n_words, 1),
        "ellipsis_per_1000_words": round(
            1000 * (text.count("…") + text.count("...")) / n_words, 1),
        "commas_per_1000_words": round(
            1000 * (text.count("،") + text.count(",")) / n_words, 1),
        "lexical_diversity": round(len(set(words)) / n_words, 3),
        "top_content_words": [{"word": w, "count": c} for w, c in top],
    }


def sample_passages(text: str, count: int = 4, chars: int = 1200) -> list[str]:
    """نمونه‌هایی از چند بخش کتاب (آغاز تا پایان) برای تحلیل کیفی مدل."""
    clean = re.sub(r"\n{3,}", "\n\n", text).strip()
    if len(clean) <= chars * count:
        return [clean[i:i + chars] for i in range(0, len(clean), chars)][:count]
    samples = []
    for i in range(count):
        # از ۴٪ تا ۹۲٪ متن، تا آغاز/میانه/پایان همه دیده شوند
        pos = int(len(clean) * (0.04 + 0.88 * i / max(count - 1, 1)))
        start = clean.rfind("\n\n", 0, pos)
        start = start + 2 if start > 0 else pos
        samples.append(clean[start:start + chars].strip())
    return [s for s in samples if s]


_PROFILE_SYSTEM = (
    "تو تحلیل‌گر سبک ادبی فارسی هستی. از نمونه‌های یک رمان فارسی، پروفایل سبک "
    "نویسنده را استخراج می‌کنی تا مترجم بتواند رمان خارجی را با همین حس و لحن "
    "به فارسی برگرداند. قانون سخت: هیچ جمله یا عبارتی از متن کتاب را نقل نکن؛ "
    "فقط توصیف سبک، الگو و آمار بده. خروجی فقط Markdown فارسی با همان تیترهای "
    "خواسته‌شده باشد، بدون مقدمه و توضیح اضافه، حداکثر ۴۵۰ کلمه و هر بخش "
    "حداکثر ۳ جملهٔ کوتاه (راهنمای عملی حداکثر ۶ خط)."
)

_PROFILE_SECTIONS = """## خلاصهٔ حس و لحن
(در ۳ تا ۵ جمله: حس کلی کتاب و لحن غالب نویسنده)

## ریتم و ساخت جمله
(طول و ضرب‌آهنگ جمله‌ها، جمله‌های کوتاه/بلند کجا می‌آیند، پیوند جمله‌ها، حذف و مکث)

## واژگان و ترکیب‌ها
(سطح واژگان: محاوره‌ای/ادبی/کهن/امروزی؛ ترکیب‌های شاخص و نوع تصویرسازی؛ واژه‌های ترجیحی)

## روایت و زاویهٔ دید
(راوی، فاصلهٔ راوی از شخصیت، درونی/بیرونی، زمان و تداوم روایت)

## دیالوگ
(لحن گفت‌وگوها، محاوره‌ای یا کتابی، کوتاهی/بلندی، نشانه‌گذاری گفت‌وگو)

## فضا و تصویرسازی
(فضای غالب، حس مکان و زمان، نوع استعاره و تشبیه، جزئیات حسی)

## راهنمای عملی برای مترجم
(بایدها و نبایدهای مشخص و قابل اجرا برای این‌که ترجمهٔ رمان خارجی همین حس را بدهد؛ هر مورد یک خط با «- »)"""


def _complete(provider, system: str, user: str, attempts: int = 3) -> str:
    """فراخوانی مدل با تلاش دوباره؛ پاسخ خالی/خطای گذرا پروفایل را نمی‌کشد."""
    last: Exception | None = None
    for _ in range(attempts):
        try:
            out = provider.complete(system, user).strip()
            if len(out) > 200:
                return out
            last = RuntimeError("پاسخ مدل برای پروفایل سبک خیلی کوتاه/خالی بود")
        except Exception as exc:  # خطای گذرای ارائه‌دهنده
            last = exc
    raise RuntimeError(f"تحلیل سبک با مدل ناموفق بود: {last}")


def analyze_book_style(provider, title: str, author: str, text: str) -> tuple[str, dict]:
    """پروفایل سبک یک کتاب: آمار قطعی + تحلیل کیفی مدل روی نمونه‌ها."""
    stats = style_stats(text)
    samples = sample_passages(text)
    stats_fa = json.dumps(
        {k: v for k, v in stats.items() if k != "top_content_words"},
        ensure_ascii=False)
    top_words = "، ".join(f"{t['word']} ({t['count']})"
                           for t in stats["top_content_words"][:15])
    user = (
        f"رمان: «{title}» از {author}\n"
        f"آمار متن کامل: {stats_fa}\n"
        f"واژه‌های محتوایی پرتکرار: {top_words}\n\n"
        + "\n\n".join(f"--- نمونهٔ {i + 1} از {len(samples)} ---\n{s}"
                      for i, s in enumerate(samples))
        + "\n\nبر اساس آمار و نمونه‌ها، پروفایل سبک را دقیقاً با این تیترها بنویس:\n\n"
        + _PROFILE_SECTIONS
    )
    body = _complete(provider, _PROFILE_SYSTEM, user)
    header = (f"# پروفایل سبک «{title}» — {author}\n\n"
              f"- کلمه‌های متن کامل: {stats['words']} | جمله‌ها: {stats['sentences']} | "
              f"میانگین طول جمله: {stats['avg_sentence_words']} کلمه "
              f"(میانه {stats['median_sentence_words']}) | "
              f"جملهٔ کوتاه (≤۶ کلمه): {stats['pct_short_sentences_le6']}٪ | "
              f"جملهٔ بلند (≥۲۵ کلمه): {stats['pct_long_sentences_ge25']}٪\n"
              f"- میانگین پاراگراف: {stats['avg_paragraph_words']} کلمه | "
              f"سطرهای دیالوگ: {stats['dialogue_line_pct']}٪ | "
              f"پرسش در هزار کلمه: {stats['questions_per_1000_words']} | "
              f"سه‌نقطه در هزار کلمه: {stats['ellipsis_per_1000_words']}\n\n")
    return header + body + "\n", stats


_SYNTH_SYSTEM = (
    "تو سردبیر سبک ترجمان هستی. از پروفایل سبک چند رمان تألیفی فارسی، یک "
    "راهنمای سبک مشترک و عملی برای مترجم می‌سازی تا رمان خارجی با نثر و "
    "ریتم همین پایگاه به فارسی برگردد. قانون حس: راهنما فقط «چطور گفتن» را "
    "می‌دهد، نه «چه حسی»؛ حس هر کتاب از خودِ متن مبدأ تشخیص داده می‌شود "
    "(شاد، غمگین، ترسناک، طنز، عاشقانه، پرهیجان) و هیچ حس ثابتی — مثلاً "
    "غمگین یا تلخ — به همهٔ کتاب‌ها تحمیل نمی‌شود. قانون سخت: از متن کتاب‌ها چیزی نقل نکن؛ "
    "فقط قاعده و توصیف. خروجی فقط Markdown فارسی با تیترهای خواسته‌شده، "
    "کوتاه و قابل تزریق به پرامپت ترجمه (حداکثر ۵۰۰ کلمه)."
)

_SYNTH_SECTIONS = """## حس و لحن: از خودِ کتاب مبدأ
(تصریح کن که حس از متن مبدأ می‌آید و راهنما حس ثابتی تحمیل نمی‌کند؛ فقط کیفیت نثر پایگاه را در چند جمله بگو)

## بایدها
(قاعده‌های مشخص ریتم جمله، واژگان، دیالوگ، روایت و تصویرسازی؛ هر مورد یک خط با «- »)

## نبایدها
(چیزهایی که حس پایگاه را خراب می‌کند؛ هر مورد یک خط با «- »)

## ریتم و طول جمله
(قاعدهٔ عملی طول جمله و مکث بر اساس آمار کتاب‌ها)

## واژگان ترجیحی
(سطح واژگان و نوع ترکیب‌هایی که مترجم باید ترجیح بدهد)

## لحن دیالوگ و روایت
(قاعدهٔ جداگانهٔ گفت‌وگو و نثر روایی)"""


def synthesize_common_guide(provider, profiles: list[tuple[str, str, str]]) -> str:
    """سنتز پروفایل‌های تکی به راهنمای سبک مشترک. profiles: (عنوان، نویسنده، متن پروفایل)"""
    if not profiles:
        raise ValueError("هیچ پروفایل سبکی برای سنتز نیست؛ اول style-extract را اجرا کن.")
    joined = "\n\n".join(
        f"===== پروفایل «{title}» — {author} =====\n{body}"
        for title, author, body in profiles)
    user = (joined + "\n\nاز این پروفایل‌ها راهنمای سبک مشترک پایگاه تألیفی را "
            "دقیقاً با این تیترها بساز:\n\n" + _SYNTH_SECTIONS)
    body = _complete(provider, _SYNTH_SYSTEM, user)
    names = "، ".join(f"«{t}»" for t, _a, _b in profiles)
    header = (f"# راهنمای سبک مشترک پایگاه تألیفی ترجمان\n\n"
              f"ساخته‌شده از پروفایل سبک {len(profiles)} رمان: {names}.\n"
              f"این راهنما موقع ترجمهٔ رمان به پرامپت تزریق می‌شود.\n\n")
    return header + body + "\n"


# ---------- ذخیره و خواندن روی دیسک ----------

def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def book_has_text(library, book_id: str) -> bool:
    p = library.books_dir / book_id / "text.md"
    return p.exists() and len(p.read_text(encoding="utf-8").strip()) >= MIN_TEXT_CHARS


def authored_books(library) -> list:
    return [b for b in library.list_books() if b.section == "تألیفی"]


def save_book_profile(library, book_id: str, profile_md: str, stats: dict) -> Path:
    book_dir = library.books_dir / book_id
    md_path = book_dir / "style-profile.fa.md"
    md_path.write_text(profile_md, encoding="utf-8")
    meta = library.get(book_id)
    (book_dir / "style-profile.json").write_text(json.dumps({
        "book_id": book_id, "title": meta.title if meta else "",
        "author": meta.author if meta else "",
        "generated_at": _now(), "stats": stats,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    return md_path


def load_book_profile(library, book_id: str) -> str | None:
    p = library.books_dir / book_id / "style-profile.fa.md"
    return p.read_text(encoding="utf-8") if p.exists() else None


def style_dir(library) -> Path:
    d = library.root / "style"
    d.mkdir(parents=True, exist_ok=True)
    return d


def save_common_guide(library, guide_md: str, included: list[str],
                      pending: list[str]) -> Path:
    d = style_dir(library)
    guide_path = d / "common-style-guide.fa.md"
    guide_path.write_text(guide_md, encoding="utf-8")
    (d / "style-index.json").write_text(json.dumps({
        "generated_at": _now(),
        "included_books": included,
        "pending_books_no_text_yet": pending,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    return guide_path


def load_common_guide(library) -> str | None:
    p = library.root / "style" / "common-style-guide.fa.md"
    return p.read_text(encoding="utf-8") if p.exists() else None


def extract_and_save_profile(library, book_id: str, provider) -> Path:
    meta = library.get(book_id)
    if not meta:
        raise FileNotFoundError(f"کتاب پیدا نشد: {book_id}")
    if not book_has_text(library, book_id):
        raise ValueError(
            f"«{meta.title}» هنوز متن کامل ندارد (صوتی/در حال رونویسی)؛ "
            "بعد از آماده‌شدن متن، style-refresh آن را خودکار اضافه می‌کند.")
    profile_md, stats = analyze_book_style(
        provider, meta.title, meta.author, library.full_text(book_id))
    return save_book_profile(library, book_id, profile_md, stats)


def refresh_style_layer(library, provider, force: bool = False) -> dict:
    """همهٔ تألیفی‌های متن‌دار را پروفایل می‌کند و راهنمای مشترک را بازمی‌سازد.

    مسیر افزودن کتاب‌های صوتی بعد از رونویسی همین است: وقتی متنشان آماده شد،
    یک اجرای style-refresh پروفایلشان را می‌سازد و به راهنمای مشترک اضافه می‌کند.
    پروفایل موجود بدون force دوباره ساخته نمی‌شود.
    """
    included, pending, made = [], [], []
    profiles = []
    for meta in authored_books(library):
        if not book_has_text(library, meta.book_id):
            pending.append(meta.book_id)
            continue
        existing = load_book_profile(library, meta.book_id)
        if existing is None or force:
            extract_and_save_profile(library, meta.book_id, provider)
            made.append(meta.book_id)
            existing = load_book_profile(library, meta.book_id)
        included.append(meta.book_id)
        profiles.append((meta.title, meta.author, existing))
    guide_path = None
    if profiles:
        guide = synthesize_common_guide(provider, profiles)
        guide_path = save_common_guide(library, guide, included, pending)
    return {"included": included, "pending": pending,
            "new_profiles": made, "guide_path": guide_path}


def resolve_style_guide(library, selector: str | None = "common") -> str:
    """انتخاب سبک برای ترجمه: off خاموش، common راهنمای مشترک، یا شناسهٔ یک کتاب.

    راهنمای مشترک اگر هنوز ساخته نشده باشد خالی برمی‌گردد تا ترجمه بدون سبک
    ادامه پیدا کند؛ پروفایل کتاب خاص اگر نباشد خطای روشن می‌دهد.
    """
    if selector is None or selector in {"", "off", "none"}:
        return ""
    if selector == "common":
        return load_common_guide(library) or ""
    meta = library.get(selector)
    if not meta:
        raise FileNotFoundError(f"کتاب پروفایل سبک پیدا نشد: {selector}")
    profile = load_book_profile(library, selector)
    if profile is None:
        raise FileNotFoundError(
            f"برای «{meta.title}» پروفایل سبک ساخته نشده؛ "
            f"اول اجرا کن: style-extract --book {selector}")
    return profile

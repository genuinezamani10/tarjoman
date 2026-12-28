"""استخراج خودکار واژگان کل کتاب پیش از ترجمه.

از متن کتاب، اسم‌های خاص و اصطلاحات تکرارشونده پیدا می‌شوند، مدل برای
هرکدام معادل فارسی پیشنهاد می‌دهد و نتیجه به‌صورت «پیش‌نویس واژگان»
ذخیره می‌شود تا علی تأیید/اصلاح کند. واژگان تأییدشدهٔ قبلی (glossary.json)
هرگز بازنویسی نمی‌شوند: پیش‌نویس فقط واژه‌های تازه را دارد و ادغام
(glossary-approve) هم ورودی موجود را دست نمی‌زند.
"""
from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

_STOP = {
    "The", "Chapter", "Figure", "Table", "And", "But", "For", "With",
    "This", "That", "Then", "When", "What", "Where", "There", "Here",
    "His", "Her", "She", "They", "You", "Chapter", "Part", "Book",
}
_WORD = re.compile(r"[A-Za-z][A-Za-z'’\-]*")
# واژه‌های عمومی انگلیسی که اصطلاح فنی نیستند (برای استخراج کتاب درسی/مقاله)
_EN_STOP = {
    "the", "and", "for", "with", "this", "that", "then", "when", "what",
    "where", "there", "here", "you", "your", "are", "can", "will", "from",
    "into", "each", "one", "two", "all", "any", "not", "but", "how", "why",
    "use", "used", "using", "see", "get", "give", "gives", "make", "made",
    "way", "ways", "time", "times", "first", "last", "next", "same", "only",
    "also", "than", "then", "them", "they", "their", "have", "has", "had",
    "was", "were", "been", "being", "does", "did", "done", "over", "under",
    "after", "before", "between", "about", "would", "could", "should",
    "which", "while", "because", "without", "within", "every", "other",
    "more", "most", "much", "many", "some", "such", "like", "just", "even",
    "still", "back", "down", "out", "off", "per", "via", "etc", "example",
    "chapter", "section", "figure", "table", "page", "part", "book",
}


def extract_candidates(text: str, min_count: int = 2, limit: int = 120,
                       technical: bool = False) -> list[dict]:
    """اسم خاص و اصطلاح تکرارشونده: [{source, count, kind}].

    - عبارت‌های چندکلمه‌ای با حرف بزرگ (اسم شخص/مکان/سازمان)
    - تک‌واژه‌های با حرف بزرگ که وسط جمله هم آمده‌اند (نه فقط آغاز جمله)
    - واژه‌های محتوایی پرتکرار (اصطلاح احتمالی) با بسامد بالا
    """
    counts: Counter[str] = Counter()
    kinds: dict[str, str] = {}

    for m in re.finditer(r"\b(?:[A-Z][a-z]+)(?:\s+(?:of|the|de)\s+[A-Z][a-z]+|\s+[A-Z][a-z]+)+\b", text):
        name = m.group(0)
        if name.split()[0] not in _STOP:
            counts[name] += 1
            kinds[name] = "name"

    # تک‌اسم: حرف بزرگ وسط جمله، یا تکرار زیاد حتی در آغاز جمله
    # (اسم شخصیت رمان اغلب جمله را شروع می‌کند)
    mid: Counter[str] = Counter()
    for m in re.finditer(r"(?<![.!?]\s)(?<!^)\b([A-Z][a-z]{2,})\b", text, re.MULTILINE):
        if m.group(1) not in _STOP:
            mid[m.group(1)] += 1
    total_cap = Counter(w for w in re.findall(r"\b[A-Z][a-z]{2,}\b", text)
                        if w not in _STOP)
    multi_parts = {part for name in counts for part in name.split()}
    for name, n in total_cap.items():
        if name in multi_parts:
            continue  # جزء اسم چندکلمه‌ای جدا نمی‌آید
        if mid[name] >= 1 or n >= 2:
            counts[name] = n
            kinds.setdefault(name, "name")

    # اصطلاح پرتکرار: واژهٔ محتوایی بلند با بسامد زیاد
    freq = Counter(w.lower() for w in _WORD.findall(text) if len(w) >= 6)
    for word, n in freq.most_common(40):
        if n >= max(5, min_count * 3) and word.capitalize() not in counts:
            counts[word] = n
            kinds[word] = "term"

    if technical:
        # کتاب درسی/مقاله: اصطلاح فنی اغلب کوتاه و با حرف کوچک است
        # (list, function, notebook, value) و با قاعدهٔ اسم خاص پیدا نمی‌شود.
        # جمع انگلیسی با مفرد یکی شمرده می‌شود تا یک مفهوم یک ورودی بگیرد.
        tech: Counter[str] = Counter()
        for w in _WORD.findall(text):
            word = w.lower()
            if len(word) < 3 or word in _EN_STOP:
                continue
            if word.endswith("ies") and len(word) > 4:
                word = word[:-3] + "y"
            elif word.endswith("s") and not word.endswith("ss") and len(word) > 3:
                word = word[:-1]
            if word not in _EN_STOP:
                tech[word] += 1
        for word, n in tech.most_common(60):
            if n >= 2 and word not in counts and word.capitalize() not in counts:
                counts[word] = n
                kinds[word] = "term"

    out = [
        {"source": s, "count": n, "kind": kinds[s]}
        for s, n in counts.most_common()
        if n >= min_count or kinds[s] == "name" and n >= 1 and " " in s
    ]
    # اسم چندکلمه‌ایِ یک‌بارآمده هم مهم است؛ تک‌اسم باید تکرار شده باشد
    out = [c for c in out if c["count"] >= min_count or " " in c["source"]]
    return out[:limit]


def _context(text: str, term: str) -> str:
    m = re.search(re.escape(term), text, re.IGNORECASE)
    if not m:
        return ""
    start = max(0, m.start() - 80)
    return text[start:m.end() + 80].replace("\n", " ").strip()


def suggest_equivalents(candidates: list[dict], text: str, provider) -> list[dict]:
    """از مدل معادل فارسی هر نامزد را می‌گیرد؛ خروجی JSON سخت‌گیرانه."""
    if not candidates:
        return []
    lines = []
    for c in candidates:
        lines.append(f"- {c['source']} ({c['kind']}, x{c['count']}): "
                     f"...{_context(text, c['source'])}...")
    system = (
        "You are a Persian literary translator preparing a glossary before "
        "translating a novel. For each source term give ONE natural Persian "
        "equivalent (transliterate proper names into Persian script). "
        "Reply with ONLY a JSON array, no other text: "
        '[{"source": "...", "target": "..."}]'
    )
    reply = provider.complete(system, "\n".join(lines))
    m = re.search(r"\[.*\]", reply, re.DOTALL)
    if not m:
        raise RuntimeError(f"پاسخ مدل JSON نبود: {reply[:300]}")
    suggested = {e["source"]: e["target"] for e in json.loads(m.group(0))
                 if isinstance(e, dict) and e.get("source") and e.get("target")}
    return [
        {**c, "target": suggested[c["source"]], "status": "draft"}
        for c in candidates if c["source"] in suggested
    ]


def save_draft(book_dir: Path, entries: list[dict], approved: set[str]) -> tuple[Path, Path]:
    """پیش‌نویس را JSON + جدول Markdown برای تأیید علی ذخیره می‌کند.

    واژه‌ای که در واژگان تأییدشده هست وارد پیش‌نویس نمی‌شود.
    """
    fresh = [e for e in entries if e["source"] not in approved]
    book_dir.mkdir(parents=True, exist_ok=True)
    json_path = book_dir / "glossary-draft.json"
    json_path.write_text(json.dumps(fresh, ensure_ascii=False, indent=2),
                         encoding="utf-8")
    rows = "\n".join(
        f"| {e['source']} | {e['target']} | {e['kind']} | {e['count']} |"
        for e in fresh
    )
    md_path = book_dir / "glossary-draft.fa.md"
    md_path.write_text(
        "# پیش‌نویس واژگان کتاب\n\n"
        "معادل‌ها پیشنهاد مدل‌اند. هرکدام را خواستی اصلاح کن، بعد با دستور "
        "`glossary-approve` وارد واژگان تأییدشده می‌شوند. واژگان تأییدشدهٔ "
        "قبلی این‌جا نیامده‌اند و دست نمی‌خورند.\n\n"
        "| مبدأ | معادل فارسی پیشنهادی | نوع | تکرار |\n"
        "|---|---|---|---|\n" + rows + "\n",
        encoding="utf-8",
    )
    return json_path, md_path


def approve_draft(book_dir: Path) -> int:
    """پیش‌نویس را به واژگان تأییدشده اضافه می‌کند؛ موجودها بازنویسی نمی‌شوند."""
    from .glossary import Glossary

    draft_path = book_dir / "glossary-draft.json"
    if not draft_path.exists():
        raise FileNotFoundError("پیش‌نویس واژگان نیست؛ اول glossary-extract را اجرا کن.")
    glossary = Glossary(path=book_dir / "glossary.json")
    added = 0
    for e in json.loads(draft_path.read_text(encoding="utf-8")):
        if e["source"] not in glossary:
            glossary.add(e["source"], e["target"], kind=e.get("kind", "term"))
            added += 1
    glossary.save()
    return added


def ensure_locked_glossary(book_dir: Path, text: str, provider,
                           mode: str = "novel"):
    """واژگان قفل‌شده پیش از ترجمهٔ هر قطعه.

    ترتیب: واژگان تأییدشدهٔ کتاب (glossary.json) همیشه برنده است؛ پیش‌نویس
    موجود (glossary-draft.json) برای این اجرا قفل می‌شود؛ اگر هیچ‌کدام
    اصطلاح‌های تکرارشوندهٔ متن را پوشش ندهند، پیش‌نویس خودکار ساخته و
    در پوشهٔ کتاب ثبت می‌شود و همان برای این اجرا قفل است تا علی بعداً
    تأیید/اصلاحش کند. نتیجه در locked-glossary.json/.fa.md ثبت می‌شود.
    خطای سهمیه همان‌جا بالا می‌رود و ترجمه شروع نمی‌شود.
    """
    from .glossary import Glossary
    from .providers import QuotaError

    book_dir.mkdir(parents=True, exist_ok=True)
    approved = Glossary(path=book_dir / "glossary.json")
    locked = Glossary()
    for e in approved.items():
        locked.add(e["source"], e["target"], kind=e.get("kind", "term"),
                   variants=e.get("variants"), forms=e.get("forms"))

    draft_path = book_dir / "glossary-draft.json"
    draft_entries = []
    if draft_path.exists():
        draft_entries = json.loads(draft_path.read_text(encoding="utf-8"))
        for e in draft_entries:
            if e["source"] not in locked:
                locked.add(e["source"], e["target"],
                           kind=e.get("kind", "term"),
                           variants=e.get("variants"), forms=e.get("forms"))

    candidates = extract_candidates(
        text, technical=mode in {"textbook", "article"}, limit=60)
    missing = [c for c in candidates if c["source"] not in locked
               and c["source"].lower() not in
               {s.lower() for s in (e["source"] for e in locked.items())}]
    if missing:
        try:
            fresh = suggest_equivalents(missing, text, provider)
        except QuotaError:
            raise
        except Exception:
            fresh = []  # مدل پیش‌نویس نداد؛ با واژگان موجود ادامه بده
        if fresh:
            draft_entries = draft_entries + [
                e for e in fresh
                if e["source"] not in {d["source"] for d in draft_entries}]
            save_draft(book_dir, draft_entries,
                       approved={e["source"] for e in approved.items()})
            for e in fresh:
                if e["source"] not in locked:
                    locked.add(e["source"], e["target"],
                               kind=e.get("kind", "term"),
                               variants=e.get("variants"),
                               forms=e.get("forms"))

    (book_dir / "locked-glossary.json").write_text(
        json.dumps(locked.items(), ensure_ascii=False, indent=2),
        encoding="utf-8")
    rows = "\n".join(
        f"| {e['source']} | {e['target']} | "
        f"{'، '.join(e.get('variants', []))} |"
        for e in locked.items())
    (book_dir / "locked-glossary.fa.md").write_text(
        "# واژگان قفل‌شدهٔ کتاب\n\n"
        "پیش از ترجمه ثابت شده است: برای هر مفهوم فقط یک معادل فارسی و "
        "مترادف دوم ممنوع. معادل ردشده در بازبینی پرچم می‌خورد.\n\n"
        "| مبدأ | معادل قفل‌شده | مترادف ردشده |\n|---|---|---|\n"
        + rows + "\n", encoding="utf-8")
    return locked

"""لایهٔ بازبینی: نسبت طول، جملهٔ جاافتاده، عدد گمشده، ثبات واژگان، لحن/ترجمه‌نشدن،
حفظ نفی و نشانهٔ پانویس، حذف/اضافهٔ پاراگراف، و لینت فارسی اسکیل
persian-writing اگر نصب باشد (نیم‌فاصله، ی/ک عربی، نشانه‌های متن AI).
همهٔ بررسی‌ها قطعی و بدون مدل‌اند؛ پرچم فقط گزارش می‌شود و متن حذف نمی‌شود.

معیار صفر هشدار (تصمیم علی، ۲۰۲۶-۱۲-۲۶): روی خروجی نهاییِ مونتاژشده —
نه فقط هر قطعه — هر دو ابزار اسکیل persian-writing با invocation استاندارد
اجرا می‌شوند و تا شمار هشدار صفر نشود ترجمه «تمام‌شده» نیست:
    fa_lint.py --check --style <style> --json <file.md>
    rtl_output.py --check --json <file.md>
style از لحن قفل‌شدهٔ کتاب می‌آید: textbook/colloquial یعنی khodemooni،
formal یعنی rasmi، literary یعنی mamooli."""
from __future__ import annotations
import json
import os
import re
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

_FA_LINT = Path(os.environ.get(
    "TARJOMAN_FA_LINT",
    Path.home() / "workspace/custom-skills/persian-writing/scripts/fa_lint.py"))
_RTL_OUTPUT = Path(os.environ.get(
    "TARJOMAN_RTL_OUTPUT",
    Path.home() / "workspace/custom-skills/persian-writing/scripts/rtl_output.py"))

# لحن قفل‌شدهٔ هارنس ← سبک fa_lint در invocation استاندارد
_LINT_STYLE = {"textbook": "khodemooni", "colloquial": "khodemooni",
               "formal": "rasmi", "literary": "mamooli"}


def lint_final_output(markdown: str, register: str = "") -> list["ReviewIssue"]:
    """لینت خروجی نهایی مونتاژشده با invocation استاندارد؛ معیار صفر هشدار.

    هر هشدار یک پرچم final_lint با شمارهٔ خط است تا در گزارش بازبینی
    بیاید و اصلاح شود؛ نبودن ابزار هم پرچم می‌خورد تا صفرِ اثبات‌نشده
    «تمام‌شده» حساب نشود."""
    if not _FA_LINT.exists() or not _RTL_OUTPUT.exists():
        return [ReviewIssue(
            -1, "final_lint_unavailable",
            "ابزار لینت فارسی (fa_lint/rtl_output) پیدا نشد؛ معیار صفر هشدار "
            "روی خروجی نهایی بررسی نشده است.")]
    style = _LINT_STYLE.get(register, "auto")
    issues: list[ReviewIssue] = []
    path = None
    try:
        with tempfile.NamedTemporaryFile("w", suffix=".md", encoding="utf-8",
                                         delete=False) as f:
            f.write(markdown)
            path = f.name
        out = subprocess.run(["python3", str(_FA_LINT), "--check",
                              "--style", style, "--json", path],
                             capture_output=True, text=True, timeout=180)
        for i in json.loads(out.stdout or "{}").get("issues", []):
            issues.append(ReviewIssue(
                -1, "final_lint",
                f"fa_lint خط {i.get('line')} [{i.get('kind')}]: "
                f"{str(i.get('text', ''))[:80]}"))
        out = subprocess.run(["python3", str(_RTL_OUTPUT), "--check",
                              "--json", path],
                             capture_output=True, text=True, timeout=180)
        for i in json.loads(out.stdout or "[]"):
            issues.append(ReviewIssue(
                -1, "final_lint",
                f"rtl_output خط {i.get('line')} [{i.get('kind')}]: "
                f"{str(i.get('text', ''))[:80]}"))
    except Exception as exc:
        issues.append(ReviewIssue(
            -1, "final_lint_unavailable",
            f"لینت خروجی نهایی اجرا نشد ({exc})؛ معیار صفر هشدار بررسی نشده است."))
    finally:
        if path:
            try:
                os.unlink(path)
            except OSError:
                pass
    return issues


def _fa_lint_issues(translated: str) -> list[str]:
    if not _FA_LINT.exists():
        return []
    try:
        with tempfile.NamedTemporaryFile("w", suffix=".txt", encoding="utf-8",
                                         delete=False) as f:
            f.write(translated)
            path = f.name
        # --translationese: الگوهای گرته‌برداری از انگلیسی هم مشورتی پرچم می‌خورند
        out = subprocess.run(["python3", str(_FA_LINT), "--check",
                              "--translationese", path],
                             capture_output=True, text=True, timeout=60)
        os.unlink(path)
    except Exception:
        return []
    lines = [ln.strip() for ln in (out.stdout + out.stderr).splitlines()
             if ln.strip().startswith(("→", "["))]
    return lines[:10]

@dataclass
class ReviewIssue:
    chunk_index: int
    kind: str
    detail: str

_FA_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789")

def _sentences(text: str) -> int:
    return len([s for s in re.split(r"[.!؟?]+", text) if s.strip()])

def _numbers(text: str) -> list[str]:
    return re.findall(r"\d+(?:[.,]\d+)?", text.translate(_FA_DIGITS))

# نفی در مبدأ انگلیسی و نشانه‌های نفی فارسی؛ بررسی محافظه‌کارانه است:
# فقط وقتی مبدأ نفی دارد و در ترجمه هیچ نشانهٔ نفی نیست پرچم می‌خورد.
_EN_NEGATION = re.compile(
    r"\b(?:not|no|never|neither|nor|without|cannot|can't|couldn't|won't|"
    r"wouldn't|don't|doesn't|didn't|isn't|aren't|wasn't|weren't|"
    r"hasn't|haven't|hadn't|shouldn't|mustn't|nobody|nothing|nowhere|none)\b",
    re.IGNORECASE)
_FA_NEGATION = re.compile(
    r"نمی[‌ ]?|نخواهد|نخواه|نتوان|نباید|نیست|نبود|نشد|نکرد|نداشت|نرفت|"
    r"نمی‌شود|نمی‌شد|\bهرگز\b|\bهیچ[‌ ]?(?:کس|چیز|وقت|جا|گاه)?\b|\bبدون\b|\bنه\b|"
    r"\bن(?:خواهد|تواند|توانست|شود|شد|کند|کرد|دارد|داشت|رود|رفت|دهد|داد|"
    r"گیرد|گرفت|آید|آمد|بیند|دید|داند|دانست|خواهد|خواهد)\b")

# نشانهٔ پانویس: [1] یا [^1] یا [^note]؛ رقم فارسی و لاتین یکسان شمرده می‌شود.
_FOOTNOTE = re.compile(r"\[\^?[^\]\s]{1,30}\]")

def _footnote_markers(text: str) -> list[str]:
    return [m.translate(_FA_DIGITS) for m in _FOOTNOTE.findall(text)]

def _paragraphs(text: str) -> int:
    return len([p for p in re.split(r"\n\s*\n", text) if p.strip()])

def review_chunk(index: int, source: str, translated: str, glossary=None) -> list[ReviewIssue]:
    issues: list[ReviewIssue] = []
    if not translated.strip():
        return [ReviewIssue(index, "empty", "ترجمه خالی است.")]
    if translated.strip() == source.strip():
        issues.append(ReviewIssue(index, "untranslated", "ترجمه عین متن مبدأ است."))
    sw, tw = len(source.split()), len(translated.split())
    if sw and not (0.5 <= tw / sw <= 2.0):
        issues.append(ReviewIssue(index, "ratio", f"نسبت کلمات ترجمه به مبدأ {tw/sw:.2f} است."))
    ss, ts = _sentences(source), _sentences(translated)
    if ss >= 3 and ts < ss / 2:
        issues.append(ReviewIssue(index, "dropped_sentences", f"جمله‌ها: مبدأ {ss}، ترجمه {ts}."))
    missing = [n for n in _numbers(source) if n not in _numbers(translated)]
    if missing:
        issues.append(ReviewIssue(index, "numbers", f"عددهای گمشده: {missing}"))
    # حذف/اضافهٔ ساختاری: پاراگراف‌های مبدأ نباید در ترجمه ناپدید یا دوبرابر شوند
    sp, tp = _paragraphs(source), _paragraphs(translated)
    if sp >= 3 and tp < sp / 2:
        issues.append(ReviewIssue(index, "omission",
                                  f"پاراگراف‌ها: مبدأ {sp}، ترجمه {tp} (احتمال حذف)."))
    elif sp >= 2 and tp > sp * 2:
        issues.append(ReviewIssue(index, "addition",
                                  f"پاراگراف‌ها: مبدأ {sp}، ترجمه {tp} (احتمال اضافه)."))
    # حفظ نفی: جملهٔ منفی نباید مثبت ترجمه شود
    if _EN_NEGATION.search(source) and not _FA_NEGATION.search(translated):
        issues.append(ReviewIssue(index, "negation",
                                  "مبدأ نفی دارد ولی در ترجمه نشانهٔ نفی نیست."))
    # حفظ نشانهٔ پانویس، نه گمشده و نه اضافه‌شده
    src_fn, dst_fn = _footnote_markers(source), _footnote_markers(translated)
    lost_fn = [m for m in src_fn if dst_fn.count(m) < src_fn.count(m)]
    extra_fn = [m for m in dst_fn if src_fn.count(m) < dst_fn.count(m)]
    if lost_fn:
        issues.append(ReviewIssue(index, "footnote",
                                  f"نشانهٔ پانویس گمشده: {sorted(set(lost_fn))}"))
    if extra_fn:
        issues.append(ReviewIssue(index, "footnote",
                                  f"نشانهٔ پانویس اضافه: {sorted(set(extra_fn))}"))
    # کد: رقم فارسی داخل بلوک کد و کامنت توضیحی انگلیسی پرچم می‌خورد؛
    # عدد توضیح کد باید لاتین و هم‌شکل خروجی برنامه باشد و کامنت فارسی.
    for block in re.findall(r"```.*?```", translated, re.DOTALL):
        if re.search(r"[۰-۹]", block):
            issues.append(ReviewIssue(
                index, "code_digits",
                "رقم فارسی داخل بلوک کد آمده؛ عدد کد و توضیحش لاتین باشد."))
        for line in block.splitlines():
            comment = line.split("#", 1)[1] if "#" in line else ""
            words = re.findall(r"[A-Za-z]{3,}", comment)
            if len(words) >= 3 and not re.search(r"[\u0600-\u06FF]", comment):
                issues.append(ReviewIssue(
                    index, "code_comment",
                    f"کامنت کد انگلیسی مانده است: #{comment.strip()[:60]}"))
    if glossary is not None:
        for detail in glossary.check_consistency(source, translated):
            issues.append(ReviewIssue(index, "glossary", detail))
    for detail in _fa_lint_issues(translated):
        issues.append(ReviewIssue(index, "fa_lint", detail))
    return issues

def review_all(pairs, glossary=None) -> list[ReviewIssue]:
    out = []
    for i, (s, t) in enumerate(pairs):
        out.extend(review_chunk(i, s, t, glossary))
    return out

"""پایپ‌لاین: تشخیص نوع ← قطعه‌بندی ← ترجمه با بافت ← بازبینی ← مونتاژ Markdown.

- فقط قطعهٔ پرچم‌خورده یک بار تعمیر هدفمند می‌گیرد: دلیل پرچم‌ها و ترجمهٔ
  قبلی در پرامپت تعمیر می‌آید تا مدل همان ایراد را اصلاح کند، نه ترجمهٔ
  کور از اول. تعمیر فقط وقتی پذیرفته می‌شود که ایراد جدی کمتر شود.
- خطای سهمیه (QuotaError) اجرا را همان‌جا متوقف می‌کند؛ قطعه‌های تمام‌شده
  در کش مانده‌اند و اجرای بعدی از همان‌جا ادامه می‌دهد.
- اگر مدل روی قطعه‌ای timeout شود، قطعه خودکار کوچک‌تر می‌شود و ادامه
  پیدا می‌کند (تا عمق محدود)؛ خطای سهمیه هرگز خرد نمی‌شود.
- خروجی نهایی تمیز است: پرچم بازبینی فقط در گزارش می‌آید، نه داخل متن.
"""
from __future__ import annotations
import hashlib
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from .chunking import Chunk, chunk_text
from .detect import detect_mode
from .markdown_style import markdown_to_html, normalize_markdown
from .prompts import build_system_prompt
from .providers import ProviderTimeoutError, QuotaError, is_timeout_error
from .review import ReviewIssue, lint_final_output, review_chunk

# ایرادهای جدی که تعمیر هدفمند می‌گیرند؛ fa_lint مشورتی است و به‌تنهایی
# درخواست تازه نمی‌سازد تا سهمیه برای مثبت کاذب سوخته نشود.
# نسخهٔ پرامپت: هر تغییر در قانون‌های ترجمه (لحن، واژگان، ضدگرته و…)
# این عدد را بالا می‌برد تا کش قطعه‌های قبلی خودکار باطل شود و ترجمهٔ
# تازه واقعاً تازه باشد، نه همان متن قبلی با استاندارد تازه.
PROMPT_VERSION = 3

_REPAIR_KINDS = {"ratio", "empty", "untranslated", "dropped_sentences",
                 "numbers", "glossary", "omission", "addition",
                 "negation", "footnote", "code_digits", "code_comment"}


@dataclass
class TranslationResult:
    markdown: str
    issues: list[ReviewIssue] = field(default_factory=list)
    chunks: int = 0
    mode: str = "article"
    retries: int = 0
    # نسخهٔ رنگی HTML همان Markdown نهایی (استاندارد تحویل علی)
    html: str = ""


def _user_prompt(chunk) -> str:
    parts = []
    if chunk.context_before:
        parts.append("CONTEXT BEFORE (DO NOT TRANSLATE):\n" + chunk.context_before)
    parts.append("TRANSLATE THIS:\n" + chunk.text)
    if chunk.context_after:
        parts.append("CONTEXT AFTER (DO NOT TRANSLATE):\n" + chunk.context_after)
    return "\n\n".join(parts)


def _repair_prompt(chunk, previous: str, issues: list[ReviewIssue],
                   glossary=None) -> str:
    reasons = "\n".join(f"- {i.kind}: {i.detail}" for i in issues
                        if i.kind in _REPAIR_KINDS)
    locked = ""
    if glossary is not None and len(glossary):
        locked = ("\n\nLOCKED GLOSSARY (binding: one Persian equivalent per "
                  "concept, no synonyms; rejected variants marked «هرگز نگو» "
                  "must not appear):\n" + glossary.render_for_prompt())
    return (
        "REPAIR THIS TRANSLATION. Deterministic checks flagged these problems:\n"
        f"{reasons}\n\n"
        "Fix exactly these problems and keep everything else from the previous "
        "translation as unchanged as possible. Translate the source completely: "
        "nothing omitted, nothing added, negation and footnote markers preserved, "
        "all numbers present. Output only the corrected Persian translation."
        f"{locked}\n\n"
        f"SOURCE:\n{chunk.text}\n\nPREVIOUS TRANSLATION:\n{previous}")


def _serious(issues: list[ReviewIssue]) -> int:
    return sum(1 for i in issues if i.kind in _REPAIR_KINDS)


def _split_half(text: str) -> tuple[str, str] | None:
    """نیم‌کردن روی مرز پاراگراف یا جمله، نزدیک وسط متن."""
    if len(text) < 800:
        return None
    mid = len(text) // 2
    candidates = [m.end() for m in re.finditer(r"\n\s*\n|(?<=[.!؟?])\s+", text)]
    if not candidates:
        return None
    cut = min(candidates, key=lambda c: abs(c - mid))
    left, right = text[:cut].strip(), text[cut:].strip()
    if len(left) < 200 or len(right) < 200:
        return None
    return left, right


def translate_text(text, provider, mode=None, glossary=None, title=None,
                   max_chars=None, style_sample="", style_guide="",
                   register="") -> TranslationResult:
    if max_chars is None:
        max_chars = int(os.environ.get("TARJOMAN_MAX_CHARS", "3000"))
    mode = mode or detect_mode(text)
    chunks = chunk_text(text, max_chars=max_chars)
    system = build_system_prompt(
        mode,
        glossary_text=glossary.render_for_prompt() if glossary else "",
        style_sample=style_sample,
        # راهنمای سبک پایگاه تألیفی فقط برای رمان تزریق می‌شود
        style_guide=style_guide if mode == "novel" else "",
        register=register,
    )
    _cache_env = os.environ.get("TARJOMAN_CHUNK_CACHE", "")
    # TARJOMAN_NO_CACHE=1 یعنی بازترجمهٔ کامل از صفر (استاندارد تازه،
    # لحن تازه)؛ کش خوانده نمی‌شود ولی نتیجهٔ تازه در کش می‌نشیند.
    _no_cache = os.environ.get("TARJOMAN_NO_CACHE", "") == "1"
    cache_dir = Path(_cache_env) if _cache_env else None
    if cache_dir is not None:
        cache_dir.mkdir(parents=True, exist_ok=True)

    def _cache_key(prompt: str) -> str:
        # کلید کش همهٔ چیزهایی را دارد که خروجی را عوض می‌کنند: نسخهٔ
        # پرامپت، حالت، لحن قفل‌شده و کل پرامپت سیستمی (که واژگان
        # قفل‌شده و راهنمای سبک داخلش است). عوض‌شدن هرکدام یعنی کلید
        # تازه و ترجمهٔ تازه، نه برگشتن متن قبلی.
        material = "\n\n".join([
            f"prompt-version={PROMPT_VERSION}", f"mode={mode}",
            f"register={register}", system, prompt])
        return hashlib.sha256(material.encode()).hexdigest()

    def cache_get(prompt: str) -> str | None:
        if cache_dir is None or _no_cache:
            return None
        key = _cache_key(prompt)
        f = cache_dir / f"{key}.md"
        if f.exists() and f.read_text(encoding="utf-8").strip():
            return f.read_text(encoding="utf-8")
        return None

    def cache_put(prompt: str, value: str) -> None:
        if cache_dir is None:
            return
        key = _cache_key(prompt)
        (cache_dir / f"{key}.md").write_text(value, encoding="utf-8")

    retries = 0

    def complete_chunk(chunk: Chunk, depth: int = 0) -> str:
        """ترجمهٔ یک قطعه با کش؛ timeout یعنی خردکردن و ادامه، نه توقف."""
        prompt = _user_prompt(chunk)
        cached = cache_get(prompt)
        if cached is not None:
            return cached
        try:
            translated = provider.complete(system, prompt)
        except QuotaError:
            raise  # سهمیه: توقف فوری، قطعه‌های قبلی در کش‌اند
        except Exception as exc:
            if not (isinstance(exc, ProviderTimeoutError)
                    or is_timeout_error(str(exc))):
                raise
            halves = _split_half(chunk.text) if depth < 3 else None
            if halves is None:
                raise
            left, right = halves
            first = complete_chunk(Chunk(
                index=chunk.index, text=left,
                context_before=chunk.context_before,
                context_after=right[:400]), depth + 1)
            second = complete_chunk(Chunk(
                index=chunk.index, text=right,
                context_before=left[-400:],
                context_after=chunk.context_after), depth + 1)
            translated = first.strip() + "\n\n" + second.strip()
        cache_put(prompt, translated)
        return translated

    out_parts, all_issues = [], []
    for chunk in chunks:
        translated = complete_chunk(chunk)
        issues = review_chunk(chunk.index, chunk.text, translated, glossary)
        if _serious(issues):
            # دقیقاً یک تعمیر هدفمند، فقط برای همین قطعهٔ پرچم‌خورده
            retries += 1
            repair_prompt = _repair_prompt(chunk, translated, issues, glossary)
            repaired = cache_get(repair_prompt)
            if repaired is None:
                try:
                    repaired = provider.complete(system, repair_prompt)
                except QuotaError:
                    raise
                except Exception as exc:
                    if not (isinstance(exc, ProviderTimeoutError)
                            or is_timeout_error(str(exc))):
                        raise
                    repaired = translated  # تعمیر timeout شد؛ اصل ترجمه می‌ماند
                else:
                    cache_put(repair_prompt, repaired)
            repaired_issues = review_chunk(chunk.index, chunk.text,
                                           repaired, glossary)
            if _serious(repaired_issues) < _serious(issues):
                translated, issues = repaired, repaired_issues
                # کش قطعه از این پس نسخهٔ تعمیرشده است تا اجرای بعدی
                # همان را بردارد و دوباره درخواست نسازد
                cache_put(_user_prompt(chunk), translated)
        all_issues.extend(issues)
        out_parts.append(translated.strip())
    markdown = "\n\n".join(p for p in out_parts if p)
    if title and not markdown.lstrip().startswith("# "):
        markdown = f"# {title}\n\n{markdown}"
    # استاندارد تحویل علی: چارچوب Markdown یکدست (خط خالی بین بلوک‌ها،
    # فنس کد با نام زبان) پیش از لینت و تحویل
    markdown = normalize_markdown(
        markdown, default_code_lang="python" if mode == "textbook" else "")
    # معیار صفر هشدار: لینت روی خروجی نهایی مونتاژشده، نه فقط قطعه‌ها؛
    # هشدار باقی‌مانده پرچم گزارش است و تا صفر نشود ترجمه تمام‌شده نیست
    all_issues.extend(lint_final_output(
        markdown, register=register or ("textbook" if mode == "textbook" else "")))
    return TranslationResult(
        markdown=markdown, issues=all_issues, chunks=len(chunks),
        mode=mode, retries=retries,
        html=markdown_to_html(markdown, title=title or ""))

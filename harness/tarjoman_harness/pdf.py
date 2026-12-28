"""خروجی PDF راست‌به‌چپ فارسی از Markdown ترجمه، با فونت وزیرمتن.

روش شکل‌دهی از پروژهٔ قبلی ترجمان (tarjoman-publish/scripts/build_pdf.py)
گرفته شده: شکستن خط روی متن منطقی با اندازه‌گیری عرض شکل‌گرفتهٔ هر کلمه،
بعد reshape + bidi با جهت پایهٔ راست‌به‌چپ روی هر خط جداگانه. (برگرداندن
کل پاراگراف و بعد شکستن با multi_cell ترتیب خط‌ها را وارونه می‌کند.)

فونت به این ترتیب پیدا می‌شود:
  ۱. متغیر محیطی TARJOMAN_FONT_DIR
  ۲. پوشهٔ fonts/ کنار پروژهٔ هارنس
  ۳. ~/.fonts/
وابستگی‌ها: fpdf2، arabic-reshaper، python-bidi (در .venv پروژه).
"""
from __future__ import annotations

import functools
import os
import re
from pathlib import Path

FONT_REGULAR = "Vazirmatn-Regular.ttf"
FONT_BOLD = "Vazirmatn-Bold.ttf"
DOWNLOAD_HINT = (
    "فونت وزیرمتن پیدا نشد. فایل‌های Vazirmatn-Regular.ttf و "
    "Vazirmatn-Bold.ttf را در پوشهٔ fonts/ کنار پروژه بگذارید "
    "(یا TARJOMAN_FONT_DIR را به پوشهٔ فونت‌ها بدهید)."
)
HEADING_STYLES = {1: (18, 7), 2: (15, 5), 3: (13, 4)}
_HEADING_RE = re.compile(r"^(#{1,3})\s+(.+)$")
_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)


def _find_font(filename: str) -> str | None:
    here = Path(__file__).resolve().parent.parent
    candidates = [here / "fonts" / filename, Path.home() / ".fonts" / filename]
    env_dir = os.environ.get("TARJOMAN_FONT_DIR")
    if env_dir:
        candidates.insert(0, Path(env_dir) / filename)
    for c in candidates:
        if c.is_file():
            return str(c)
    return None


@functools.lru_cache(maxsize=50000)
def _shape(text: str) -> str:
    """reshape + bidi با جهت پایهٔ راست‌به‌چپ برای یک خط یا کلمه."""
    import arabic_reshaper
    from bidi.algorithm import get_display

    shaped = arabic_reshaper.reshape(text)
    try:
        return get_display(shaped, base_dir="R")
    except TypeError:
        return get_display(shaped)


def wrap_logical(text: str, max_w: float, measure, shape=None) -> list[str]:
    """متن منطقی را به خط‌هایی بشکن که عرض شکل‌گرفته‌شان از max_w بیشتر نشود."""
    shape = shape or _shape
    space_w = measure(" ")
    lines, cur, cur_w = [], [], 0.0
    for word in text.split():
        ww = measure(shape(word))
        add = ww if not cur else space_w + ww
        if cur and cur_w + add > max_w:
            lines.append(" ".join(cur))
            cur, cur_w = [word], ww
        else:
            cur.append(word)
            cur_w += add
    if cur:
        lines.append(" ".join(cur))
    return lines


def markdown_blocks(markdown: str) -> list[tuple[int, str]]:
    """Markdown را به بلوک‌های (سطح عنوان، متن) تبدیل می‌کند؛ سطح ۰ = پاراگراف،
    سطح ۱- = بلوک کد (خط‌ها عیناً، چپ‌چین چاپ می‌شود).

    کامنت‌های HTML (پرچم‌های بازبینی) در PDF نمی‌آیند؛ آن‌ها در گزارش
    بازبینی جدا ثبت می‌شوند.
    """
    text = _COMMENT_RE.sub("", markdown)
    blocks: list[tuple[int, str]] = []
    buf: list[str] = []
    code: list[str] | None = None

    def flush():
        if buf:
            blocks.append((0, " ".join(buf)))
            buf.clear()

    for raw_line in text.strip().split("\n"):
        if raw_line.strip().startswith("```"):
            if code is None:
                flush()
                code = []
            else:
                blocks.append((-1, "\n".join(code)))
                code = None
            continue
        if code is not None:
            code.append(raw_line.rstrip())
            continue
        line = raw_line.strip()
        if not line:
            flush()
            continue
        m = _HEADING_RE.match(line)
        if m:
            flush()
            blocks.append((len(m.group(1)), m.group(2).strip()))
        else:
            buf.append(re.sub(r"\*\*(.+?)\*\*", r"\1", line))
    flush()
    if code:
        blocks.append((-1, "\n".join(code)))
    return blocks


@functools.lru_cache(maxsize=50000)
def _shape_ltr(text: str) -> str:
    """reshape + bidi با جهت پایهٔ چپ‌به‌راست برای خط کد (کامنت فارسی داخل کد)."""
    if not re.search(r"[\u0600-\u06ff]", text):
        return text
    import arabic_reshaper
    from bidi.algorithm import get_display

    shaped = arabic_reshaper.reshape(text)
    try:
        return get_display(shaped, base_dir="L")
    except TypeError:
        return get_display(shaped)


def markdown_to_pdf(markdown: str, out_path: str | Path, title: str = "") -> Path:
    """از Markdown ترجمه، PDF فارسی راست‌چین با وزیرمتن می‌سازد."""
    from fpdf import FPDF

    regular = _find_font(FONT_REGULAR)
    if not regular:
        raise FileNotFoundError(DOWNLOAD_HINT)
    bold = _find_font(FONT_BOLD) or regular

    blocks = markdown_blocks(markdown)
    if title and not (blocks and blocks[0] == (1, title)):
        blocks.insert(0, (1, title))

    pdf = FPDF(orientation="P", unit="mm", format="A4")
    pdf.set_auto_page_break(auto=True, margin=20)
    pdf.add_font("vazir", "", regular)
    pdf.add_font("vazir", "B", bold)
    pdf.set_title(title or "ترجمان")
    pdf.add_page()

    def write_rtl(text: str, size: int, bold_style: bool = False,
                  space_after: float = 4):
        pdf.set_font("vazir", "B" if bold_style else "", size)
        avail = pdf.w - pdf.l_margin - pdf.r_margin
        line_h = size * 0.62
        usable = avail - 2 * getattr(pdf, "c_margin", 1.0)
        for line in wrap_logical(text, usable, pdf.get_string_width):
            pdf.cell(avail, line_h, _shape(line), align="R",
                     new_x="LMARGIN", new_y="NEXT")
        pdf.ln(space_after)

    def write_code(text: str):
        pdf.set_font("vazir", "", 9.5)
        avail = pdf.w - pdf.l_margin - pdf.r_margin
        for raw in text.split("\n"):
            line = raw if raw.strip() else " "
            # خط خیلی بلند کد را با ادامهٔ تورفته بشکن
            while pdf.get_string_width(_shape_ltr(line)) > avail - 4 and len(line) > 10:
                cut = len(line)
                while cut > 10 and pdf.get_string_width(_shape_ltr(line[:cut])) > avail - 4:
                    cut -= 5
                pdf.cell(avail, 5.2, _shape_ltr(line[:cut]), align="L",
                         new_x="LMARGIN", new_y="NEXT")
                line = "    " + line[cut:].lstrip()
            pdf.cell(avail, 5.2, _shape_ltr(line), align="L",
                     new_x="LMARGIN", new_y="NEXT")
        pdf.ln(4)

    for level, text in blocks:
        if level == -1:
            write_code(text)
        elif level == 0:
            write_rtl(text, 12, space_after=4)
        else:
            size, after = HEADING_STYLES[level]
            if level == 2 and pdf.page > 1:
                pdf.ln(2)
            write_rtl(text, size, bold_style=True, space_after=after)

    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    pdf.output(str(out))
    return out

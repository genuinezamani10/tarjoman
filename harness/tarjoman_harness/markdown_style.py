"""استاندارد تحویل Markdown علی و نسخهٔ رنگی HTML آن.

تصمیم علی (۲۶ دسامبر ۲۰۲۶): همهٔ Markdownهای تحویلی مثل فایل تمیز خود
او چارچوب‌دار باشند و نسخهٔ رنگی همراهشان بیاید. استاندارد کامل:
library/style/markdown-delivery-standard-fa.md

- normalize_markdown: مونتاژ نهایی را با چارچوب یکدست می‌کند (یک خط
  خالی بین بلوک‌ها، فنس کد با نام زبان، بدون خط خالی اضافه).
- markdown_to_html: همان Markdown را به HTML رنگی راست‌به‌چپ وزیرمتن
  تبدیل می‌کند؛ بدون جاوااسکریپت، سبک روی گوشی. فونت وزیرمتن از
  پوشهٔ fonts هارنس زیرمجموعه و داخل فایل جاسازی می‌شود تا صفحه
  خودکفا باشد و روی گوشی ایرانی هم درست دیده شود.
"""
from __future__ import annotations

import base64
import html as _html
import io
import re
from pathlib import Path

_FENCE = re.compile(r"^```(\w*)\s*$")
_HEADING = re.compile(r"^(#{1,6})\s+(.*)$")
_LIST = re.compile(r"^(\s*)([*+-]|\d+[.)])\s+")
_TABLE = re.compile(r"^\|.*\|\s*$")


def normalize_markdown(text: str, default_code_lang: str = "") -> str:
    """چارچوب استاندارد تحویل روی متن مونتاژشده، بدون دست‌کاری معنا.

    - فنس کد بدون زبان، زبان پیش‌فرض می‌گیرد (کتاب درسی: python).
    - دور عنوان، فنس، فهرست و جدول یک خط خالی می‌نشیند.
    - خط‌های خالی پیاپی یکی می‌شوند و ابتدا/انتهای فایل تمیز است.
    محتوای داخل فنس کد عیناً دست‌نخورده می‌ماند.
    """
    lines = text.replace("\r\n", "\n").split("\n")
    out: list[str] = []
    in_fence = False

    def blank() -> None:
        if out and out[-1].strip():
            out.append("")

    for raw in lines:
        line = raw.rstrip()
        fence = _FENCE.match(line.strip())
        if fence:
            if not in_fence:
                blank()
                lang = fence.group(1) or default_code_lang
                out.append(f"```{lang}")
                in_fence = True
            else:
                out.append("```")
                in_fence = False
                out.append("")
            continue
        if in_fence:
            out.append(raw.rstrip("\n"))
            continue
        if not line.strip():
            blank()
            continue
        if _HEADING.match(line):
            blank()
            out.append(line)
            out.append("")
            continue
        if _LIST.match(line) or _TABLE.match(line):
            # شروع بلوک فهرست/جدول بعد از پاراگراف: خط خالی جداکننده
            if out and out[-1].strip() and not (
                    _LIST.match(out[-1]) or _TABLE.match(out[-1])):
                out.append("")
            out.append(line)
            continue
        # پاراگراف بعد از فهرست/جدول هم جدا می‌شود
        if out and out[-1].strip() and (
                _LIST.match(out[-1]) or _TABLE.match(out[-1])):
            out.append("")
        out.append(line)
    while out and not out[-1].strip():
        out.pop()
    return "\n".join(out) + "\n"


# ---------------------------------------------------------------- HTML رنگی

_CSS = """
:root{--ink:#1f2430;--muted:#5b6472;--accent:#0b6e4f;--accent2:#b3541e;
--code-bg:#141a26;--code-ink:#e8edf5;--line:#e3e7ee;--soft:#f4f7f5}
*{box-sizing:border-box}
body{margin:0;background:#fdfdfb;color:var(--ink);
font-family:"Vazirmatn","Segoe UI",Tahoma,sans-serif;font-size:17px;
line-height:1.9;letter-spacing:0}
main{max-width:46rem;margin:0 auto;padding:1.2rem 1.1rem 3rem}
h1{font-size:1.65rem;line-height:1.6;color:var(--accent);
border-bottom:3px solid var(--accent);padding-bottom:.5rem;margin:.4rem 0 1.2rem}
h2{font-size:1.3rem;line-height:1.6;color:var(--accent);margin:2rem 0 .7rem;
padding:.35rem .7rem;background:var(--soft);
border-inline-start:5px solid var(--accent);border-radius:.4rem}
h3{font-size:1.12rem;line-height:1.6;color:var(--accent2);margin:1.5rem 0 .5rem}
p{margin:.55rem 0;overflow-wrap:anywhere}
ul,ol{margin:.55rem 0;padding-inline-start:1.4rem}
li{margin:.3rem 0}
code{font-family:ui-monospace,"Cascadia Code",Consolas,monospace;
font-size:.92em;background:#eef3f0;color:#0a5c42;border-radius:.3rem;
padding:.05rem .35rem;unicode-bidi:isolate;direction:ltr}
pre{background:var(--code-bg);color:var(--code-ink);border-radius:.6rem;
padding:.9rem 1rem;overflow-x:auto;direction:ltr;text-align:left;
line-height:1.65;font-size:.92rem;margin:.8rem 0}
pre code{background:none;color:inherit;padding:0;font-size:1em}
.tok-kw{color:#ff9e7a;font-weight:700}.tok-str{color:#a7e8a0}
.tok-num{color:#ffd479}.tok-com{color:#8b98ad;font-style:italic}
.tok-bi{color:#7ad0ff}.tok-fn{color:#c9b8ff}
table{border-collapse:collapse;width:100%;margin:.9rem 0;font-size:.97em}
th{background:var(--accent);color:#fff;padding:.45rem .6rem;text-align:start}
td{border:1px solid var(--line);padding:.45rem .6rem}
tr:nth-child(even) td{background:var(--soft)}
blockquote{margin:.8rem 0;padding:.4rem .9rem;color:var(--muted);
border-inline-start:4px solid var(--accent2);background:#fdf6f0}
a{color:var(--accent);overflow-wrap:anywhere}
hr{border:none;border-top:1px solid var(--line);margin:1.6rem 0}
@media (max-width:600px){body{font-size:16px}main{padding:1rem .85rem 2.4rem}
h1{font-size:1.4rem}h2{font-size:1.18rem}}
"""

_PY_KW = {"def", "return", "if", "elif", "else", "for", "while", "in", "is",
          "not", "and", "or", "import", "from", "as", "class", "pass",
          "break", "continue", "lambda", "True", "False", "None", "with",
          "try", "except", "finally", "raise", "yield", "global"}
_PY_BI = {"print", "len", "range", "type", "int", "float", "str", "bool",
          "list", "dict", "tuple", "set", "sum", "min", "max", "abs",
          "round", "sorted", "enumerate", "zip", "input"}
_TOKEN = re.compile(
    r"(?P<com>#[^\n]*)"
    r"|(?P<str>f?\"(?:[^\"\\]|\\.)*\"|f?'(?:[^'\\]|\\.)*')"
    r"|(?P<num>\b\d+(?:\.\d+)?(?:[eE][+-]?\d+)?\b)"
    r"|(?P<name>[A-Za-z_]\w*)")


def _highlight_python(code: str) -> str:
    out, pos = [], 0
    for m in _TOKEN.finditer(code):
        out.append(_html.escape(code[pos:m.start()]))
        kind, tok = m.lastgroup, m.group()
        if kind == "com":
            out.append(f'<span class="tok-com">{_html.escape(tok)}</span>')
        elif kind == "str":
            out.append(f'<span class="tok-str">{_html.escape(tok)}</span>')
        elif kind == "num":
            out.append(f'<span class="tok-num">{tok}</span>')
        elif tok in _PY_KW:
            out.append(f'<span class="tok-kw">{tok}</span>')
        elif tok in _PY_BI:
            out.append(f'<span class="tok-bi">{tok}</span>')
        elif code[m.end():m.end() + 1] == "(":
            out.append(f'<span class="tok-fn">{tok}</span>')
        else:
            out.append(_html.escape(tok))
        pos = m.end()
    out.append(_html.escape(code[pos:]))
    return "".join(out)


def _inline(text: str) -> str:
    spans: list[str] = []

    def stash(m: re.Match) -> str:
        spans.append(f"<code>{_html.escape(m.group(1))}</code>")
        return f"\x00{len(spans) - 1}\x00"

    text = re.sub(r"`([^`\n]+)`", stash, text)
    text = _html.escape(text)
    text = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)",
                  r'<a href="\2">\1</a>', text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<!\*)\*([^*\n]+)\*(?!\*)", r"<em>\1</em>", text)
    return re.sub(r"\x00(\d+)\x00", lambda m: spans[int(m.group(1))], text)


def _font_faces(chars: str) -> str:
    """وزیرمتن زیرمجموعهٔ حروف همین متن، جاسازی‌شده؛ اگر نشد، بدون فونت."""
    fonts_dir = Path(__file__).resolve().parent.parent / "fonts"
    faces = []
    for name, weight in (("Vazirmatn-Regular.ttf", 400),
                         ("Vazirmatn-Bold.ttf", 700)):
        path = fonts_dir / name
        if not path.exists():
            continue
        try:
            from fontTools import subset
            font = subset.load_font(str(path), subset.Options())
            sub = subset.Subsetter(options=subset.Options(
                layout_features=["kern", "liga", "ccmp", "locl", "init",
                                 "medi", "fina", "isol"]))
            sub.populate(text=chars)
            sub.subset(font)
            buf = io.BytesIO()
            font.save(buf)
            data = base64.b64encode(buf.getvalue()).decode()
        except Exception:
            continue
        faces.append(
            '@font-face{font-family:"Vazirmatn";font-weight:%d;'
            'src:url(data:font/ttf;base64,%s) format("truetype")}'
            % (weight, data))
    return "\n".join(faces)


def markdown_to_html(markdown: str, title: str = "") -> str:
    """Markdown فارسی ← HTML رنگی راست‌به‌چپ خودکفا، بدون جاوااسکریپت."""
    lines = markdown.replace("\r\n", "\n").split("\n")
    blocks: list[str] = []
    i, n = 0, len(lines)
    doc_title = title
    while i < n:
        line = lines[i]
        fence = _FENCE.match(line.strip())
        if fence:
            lang = fence.group(1)
            code_lines = []
            i += 1
            while i < n and not _FENCE.match(lines[i].strip()):
                code_lines.append(lines[i])
                i += 1
            i += 1  # فنس پایانی
            code = "\n".join(code_lines)
            body = (_highlight_python(code) if lang == "python"
                    else _html.escape(code))
            blocks.append(f'<pre dir="ltr"><code>{body}</code></pre>')
            continue
        heading = _HEADING.match(line)
        if heading:
            level = len(heading.group(1))
            text = heading.group(2).strip()
            if level == 1 and not doc_title:
                doc_title = re.sub(r"`([^`]*)`", r"\1", text)
            blocks.append(f"<h{level}>{_inline(text)}</h{level}>")
            i += 1
            continue
        if not line.strip():
            i += 1
            continue
        if re.fullmatch(r"-{3,}|\*{3,}", line.strip()):
            blocks.append("<hr>")
            i += 1
            continue
        if _TABLE.match(line) and i + 1 < n and re.match(
                r"^\|[\s:|-]+\|\s*$", lines[i + 1]):
            def cells(row: str) -> list[str]:
                return [c.strip() for c in row.strip().strip("|").split("|")]
            head = cells(line)
            i += 2
            rows = []
            while i < n and _TABLE.match(lines[i]):
                rows.append(cells(lines[i]))
                i += 1
            thead = "".join(f"<th>{_inline(c)}</th>" for c in head)
            tbody = "".join(
                "<tr>" + "".join(f"<td>{_inline(c)}</td>" for c in r) + "</tr>"
                for r in rows)
            blocks.append(f"<table><thead><tr>{thead}</tr></thead>"
                          f"<tbody>{tbody}</tbody></table>")
            continue
        if _LIST.match(line):
            ordered = bool(re.match(r"^\s*\d+[.)]\s+", line))
            items = []
            while i < n and _LIST.match(lines[i]):
                items.append(_LIST.sub("", lines[i], count=1))
                i += 1
                # ادامهٔ تورفتهٔ همان مورد
                while i < n and lines[i].startswith(("  ", "\t")) \
                        and lines[i].strip():
                    items[-1] += " " + lines[i].strip()
                    i += 1
            tag = "ol" if ordered else "ul"
            lis = "".join(f"<li>{_inline(it)}</li>" for it in items)
            blocks.append(f"<{tag}>{lis}</{tag}>")
            continue
        if line.lstrip().startswith(">"):
            quote = []
            while i < n and lines[i].lstrip().startswith(">"):
                quote.append(re.sub(r"^\s*>\s?", "", lines[i]))
                i += 1
            blocks.append(f"<blockquote>{_inline(' '.join(quote))}"
                          "</blockquote>")
            continue
        para = [line.strip()]
        i += 1
        while i < n and lines[i].strip() and not _HEADING.match(lines[i]) \
                and not _FENCE.match(lines[i].strip()) \
                and not _LIST.match(lines[i]) and not _TABLE.match(lines[i]):
            para.append(lines[i].strip())
            i += 1
        blocks.append(f"<p>{_inline(' '.join(para))}</p>")
    faces = _font_faces(markdown)
    return (
        "<!DOCTYPE html>\n"
        '<html dir="rtl" lang="fa">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>{_html.escape(doc_title or 'ترجمان')}</title>\n"
        f"<style>{faces}\n{_CSS}</style>\n</head>\n<body>\n<main>\n"
        + "\n".join(blocks)
        + "\n</main>\n</body>\n</html>\n")

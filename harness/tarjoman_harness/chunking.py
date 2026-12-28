"""قطعه‌بندی روی مرز پاراگراف، با بافت قبل و بعد برای حفظ پیوستگی."""
from __future__ import annotations
import re
from dataclasses import dataclass

@dataclass
class Chunk:
    index: int
    text: str
    context_before: str = ""
    context_after: str = ""

def _split_long(paragraph: str, max_chars: int) -> list[str]:
    sentences = re.split(r"(?<=[.!؟?])\s+", paragraph)
    parts, cur = [], ""
    for s in sentences:
        if cur and len(cur) + len(s) + 1 > max_chars:
            parts.append(cur); cur = s
        else:
            cur = f"{cur} {s}".strip()
    if cur:
        parts.append(cur)
    return parts or [paragraph]

def chunk_text(text: str, max_chars: int = 3000, context_chars: int = 400) -> list[Chunk]:
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    if not paragraphs:
        return []
    units: list[str] = []
    for p in paragraphs:
        units.extend(_split_long(p, max_chars) if len(p) > max_chars else [p])
    groups, cur = [], ""
    for u in units:
        if cur and len(cur) + len(u) + 2 > max_chars:
            groups.append(cur); cur = u
        else:
            cur = f"{cur}\n\n{u}" if cur else u
    if cur:
        groups.append(cur)
    chunks = []
    for i, g in enumerate(groups):
        chunks.append(Chunk(
            index=i, text=g,
            context_before=groups[i-1][-context_chars:] if i else "",
            context_after=groups[i+1][:context_chars] if i + 1 < len(groups) else "",
        ))
    return chunks

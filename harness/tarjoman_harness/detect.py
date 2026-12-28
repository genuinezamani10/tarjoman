"""تشخیص نوع متن: مقاله، کتاب درسی یا رمان (قاعده‌محور، بدون مدل)."""
from __future__ import annotations
import re

_SIGNALS = {
    "textbook": [r"\bexercise\s*\d", r"\bexample\s*\d", r"\bchapter\s*\d+\b.*\b(problem|exercise)",
                 r"```", r"\btheorem\b", r"\bdefinition\s*\d", r"تمرین\s*\d", r"مثال\s*\d"],
    "article": [r"\babstract\b", r"\breferences\b", r"\[\d+\]", r"\bdoi\b", r"\bet al\.",
                r"\bkeywords\b", r"چکیده", r"واژگان کلیدی"],
    "novel": [r'"[^"]{3,}"', r"«[^»]{3,}»", r"\b(whispered|shouted|smiled|walked|looked)\b",
              r"فصل\s+[\d۰-۹]+"],
}

def detect_mode(text: str) -> str:
    if not text.strip():
        return "article"
    scores = {mode: 0 for mode in _SIGNALS}
    sample = text[:20000].lower()
    for mode, patterns in _SIGNALS.items():
        for p in patterns:
            scores[mode] += len(re.findall(p, sample))
    # رمان معمولاً ارجاع ندارد؛ نبود ارجاع + دیالوگ نشانهٔ روایت است
    if scores["article"] == 0 and scores["novel"] > 0:
        scores["novel"] += 2
    best = max(scores, key=lambda m: scores[m])
    return best if scores[best] > 0 else "article"

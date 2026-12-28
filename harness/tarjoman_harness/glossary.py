"""حافظهٔ واژگان زنده: اسم و اصطلاح ثابت در کل سند، ذخیرهٔ JSON پایدار.

واژگان قفل‌شده (locked) پیش از ترجمهٔ هر قطعه ساخته می‌شود: برای هر مفهوم
فقط یک معادل فارسی مجاز است، مترادف‌های ردشده در ``variants`` ثبت می‌شوند
تا هم در پرامپت ممنوع اعلام شوند و هم بازبینی حضورشان را پرچم بزند.
``forms`` شکل‌های صرفی مجاز همان معادل است (مثل «صدا بزنید» برای
«صدا زدن») تا بازبینی آن‌ها را گمشده حساب نکند.
"""
from __future__ import annotations
import json, re
from pathlib import Path

class Glossary:
    def __init__(self, path=None, preferred: dict | None = None):
        self.path = Path(path) if path else None
        self._entries: dict[str, dict] = {}
        if self.path and self.path.exists():
            for e in json.loads(self.path.read_text(encoding="utf-8")):
                self._entries[e["source"]] = e
        for src, tgt in (preferred or {}).items():
            if isinstance(tgt, dict):
                entry = {"source": src, "kind": "preferred", **tgt}
            else:
                entry = {"source": src, "target": tgt, "kind": "preferred"}
            self._entries[src] = entry

    def add(self, source: str, target: str, kind: str = "term",
            variants: list | None = None, forms: list | None = None) -> None:
        if source in self._entries and self._entries[source]["kind"] == "preferred":
            return  # جدول اصطلاحات ترجیحی علی همیشه برنده است
        entry = {"source": source, "target": target, "kind": kind}
        if variants:
            entry["variants"] = list(variants)
        if forms:
            entry["forms"] = list(forms)
        self._entries[source] = entry

    def get(self, source: str):
        e = self._entries.get(source)
        return e["target"] if e else None

    def __contains__(self, source: str) -> bool:
        return source in self._entries

    def __len__(self) -> int:
        return len(self._entries)

    def items(self) -> list[dict]:
        return list(self._entries.values())

    def save(self) -> None:
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(self.items(), ensure_ascii=False, indent=2), encoding="utf-8")

    @staticmethod
    def extract_candidates(text: str) -> list[str]:
        names = re.findall(r"\b(?:[A-Z][a-z]+)(?:\s+[A-Z][a-z]+)+\b", text)
        singles = re.findall(r"(?<=[.!?]\s)[A-Z][a-z]+|\b[A-Z][a-z]{2,}\b", text)
        seen, out = set(), []
        for n in names + singles:
            if n not in seen and n not in {"The", "Chapter", "Figure", "Table"}:
                seen.add(n); out.append(n)
        return out

    def render_for_prompt(self) -> str:
        lines = []
        for e in self.items():
            line = f"{e['source']} = {e['target']}"
            if e.get("variants"):
                line += " (هرگز نگو: " + "، ".join(e["variants"]) + ")"
            lines.append(line)
        return "\n".join(lines)

    @staticmethod
    def _source_present(source: str, text: str) -> bool:
        # مبدأ با جمع انگلیسی هم شمرده می‌شود: function و functions
        pat = r"\b" + re.escape(source) + r"(?:s|es)?\b"
        return bool(re.search(pat, text, re.IGNORECASE))

    @staticmethod
    def _target_present(entry: dict, text: str) -> bool:
        forms = [entry["target"], *entry.get("forms", [])]
        return any(f and f in text for f in forms)

    def check_consistency(self, source_text: str, translated_text: str) -> list[str]:
        issues = []
        for e in self.items():
            # مترادف ردشده در ترجمه آمده: ناهماهنگی واژه، حتی اگر معادل
            # قفل‌شده هم جایی از قطعه باشد
            for variant in e.get("variants", []):
                if variant and variant in translated_text:
                    issues.append(
                        f"مترادف ردشدهٔ «{variant}» برای «{e['source']}» آمده؛ "
                        f"معادل قفل‌شده فقط «{e['target']}» است.")
            if (self._source_present(e["source"], source_text)
                    and not self._target_present(e, translated_text)):
                issues.append(f"اصطلاح «{e['source']}» باید «{e['target']}» می‌شد ولی در ترجمه نیست.")
        return issues

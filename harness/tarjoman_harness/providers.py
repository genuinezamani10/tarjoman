"""رابط مدل قابل تعویض: هر ارائه‌دهندهٔ OpenAI-compatible یا مدل جعلی تست.

قانون سهمیه: خطای سهمیه/محدودیت نرخ (429 و مانند آن) هرگز دوباره تلاش
نمی‌شود تا سهمیهٔ باقی‌مانده سوخته نشود؛ قطعه‌های تمام‌شده در کش
پایپ‌لاین می‌مانند و اجرا بعداً از همان‌جا ادامه پیدا می‌کند. فقط خطای
گذرا (شبکه، 5xx، پاسخ خالی) با مکث کوتاه دوباره تلاش می‌شود.
"""
from __future__ import annotations
import json, os, re, time, urllib.error, urllib.request
from pathlib import Path
from dataclasses import dataclass
from typing import Protocol

class Translator(Protocol):
    def complete(self, system: str, user: str) -> str: ...

class QuotaError(RuntimeError):
    """سهمیه/محدودیت نرخ ارائه‌دهنده؛ تلاش دوباره ممنوع است."""

class ProviderTimeoutError(RuntimeError):
    """مدل روی این قطعه بیش از حد طول کشید؛ قطعه کوچک‌تر شاید جواب بدهد."""

_QUOTA_RE = re.compile(
    r"\b429\b|\b402\b|too many requests|rate.?limit|quota|"
    r"insufficient.*(credit|balance|quota)|payment required",
    re.IGNORECASE)
_TIMEOUT_RE = re.compile(
    r"timeout|timed out|took too long|deadline exceeded", re.IGNORECASE)


def is_quota_error(text: str) -> bool:
    return bool(_QUOTA_RE.search(text or ""))


def is_timeout_error(text: str) -> bool:
    return bool(_TIMEOUT_RE.search(text or ""))


def _retry_pause(attempt: int) -> None:
    base = float(os.environ.get("TARJOMAN_RETRY_DELAY", "2"))
    if base > 0:
        time.sleep(base * (2 ** attempt))

@dataclass
class ModelConfig:
    model: str
    base_url: str
    api_key_env: str = "TARJOMAN_API_KEY"

class OpenAICompatibleProvider:
    def __init__(self, config: ModelConfig):
        self.config = config

    def complete(self, system: str, user: str) -> str:
        key = os.environ.get(self.config.api_key_env)
        if not key:
            raise RuntimeError(f"کلید API در متغیر محیطی {self.config.api_key_env} نیست.")
        body = json.dumps({"model": self.config.model, "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user}]}).encode()
        last_err = ""
        for attempt in range(4):
            req = urllib.request.Request(
                self.config.base_url.rstrip("/") + "/chat/completions", data=body,
                headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"},
                method="POST")
            try:
                with urllib.request.urlopen(req, timeout=600) as r:
                    data = json.load(r)
            except urllib.error.HTTPError as exc:
                detail = ""
                try:
                    detail = exc.read().decode("utf-8", "replace")[:500]
                except Exception:
                    pass
                if exc.code in (402, 429) or is_quota_error(detail):
                    raise QuotaError(
                        f"سهمیه/محدودیت نرخ مدل (HTTP {exc.code})؛ "
                        f"تلاش دوباره انجام نشد. {detail}") from exc
                last_err = f"HTTP {exc.code} {detail}"
            except (TimeoutError, urllib.error.URLError) as exc:
                if is_timeout_error(str(exc)):
                    raise ProviderTimeoutError(
                        f"مدل روی این قطعه timeout شد: {exc}") from exc
                last_err = str(exc)
            except Exception as exc:  # شبکه/HTTP گذرا
                if is_quota_error(str(exc)):
                    raise QuotaError(
                        f"سهمیه/محدودیت نرخ مدل؛ تلاش دوباره انجام نشد. {exc}") from exc
                last_err = str(exc)
            else:
                choices = data.get("choices") or []
                if choices and choices[0].get("message", {}).get("content"):
                    return choices[0]["message"]["content"]
                last_err = str(data.get("error", data))[:500]
                if is_quota_error(last_err):
                    raise QuotaError(
                        f"سهمیه/محدودیت نرخ مدل؛ تلاش دوباره انجام نشد. {last_err}")
                if is_timeout_error(last_err):
                    raise ProviderTimeoutError(
                        f"مدل روی این قطعه timeout شد: {last_err}")
            if attempt < 3:
                _retry_pause(attempt)
        raise RuntimeError(f"مدل ناموفق بود: {last_err}")

class MockProvider:
    """مدل جعلی قطعی برای تست سرتاسری بدون شبکه."""
    def __init__(self):
        self.calls: list[tuple[str, str]] = []

    def complete(self, system: str, user: str) -> str:
        self.calls.append((system, user))
        if "ONLY a JSON array" in system:
            # پیش‌نویس واژگان پیش از ترجمه: معادل آزمایشی هر نامزد
            sources = re.findall(r"^- (.+?) \(", user, re.MULTILINE)
            return json.dumps(
                [{"source": s, "target": f"[معادل آزمایشی {s}]"}
                 for s in sources], ensure_ascii=False)
        # فقط بخش TRANSLATE THIS را برمی‌گرداند تا رفتار مدل واقعی شبیه‌سازی شود
        text = user.split("TRANSLATE THIS:\n", 1)[-1]
        return "\n\n".join("[ترجمهٔ آزمایشی] " + p for p in text.split("\n\n") if p.strip())

class MahyalBridgeProvider:
    """مدل مهیال از راه پل فایلی: هارنس پرامپت هر قطعه را می‌نویسد و
    منتظر پاسخ مهیال (توکن‌های خودش) می‌ماند؛ قطعه‌بندی، پرامپت، بازبینی
    و سرهم‌کردن همه با هارنس است و فقط تکمیل مدل از مهیال می‌آید.

    پروتکل: request-NNN.json نوشته می‌شود؛ پاسخ در response-NNN.md
    (نوشتن اتمیک با rename) برگردانده می‌شود.
    """

    def __init__(self, bridge_dir: str = ""):
        self.dir = Path(bridge_dir or os.environ.get(
            "TARJOMAN_BRIDGE_DIR",
            Path(__file__).resolve().parent.parent / "bridge"))
        self.dir.mkdir(parents=True, exist_ok=True)
        self.calls: list[tuple[str, str]] = []
        # شماره‌گذاری از ادامهٔ درخواست‌های قبلی شروع می‌شود، نه از صفر؛
        # وگرنه اجرای تازه پاسخ اجرای قبلی را همان لحظه برمی‌گرداند و
        # ترجمه با استاندارد تازه هیچ فرقی با قبلی نمی‌کند (باگ 2026-12-26).
        existing = [int(f.stem.split("-")[-1]) for f in self.dir.glob("request-*.json")
                    if f.stem.split("-")[-1].isdigit()]
        self._n = max(existing, default=0)

    def complete(self, system: str, user: str) -> str:
        import time

        self.calls.append((system, user))
        self._n += 1
        req = self.dir / f"request-{self._n:03d}.json"
        resp = self.dir / f"response-{self._n:03d}.md"
        # پاسخ کهنهٔ هم‌شماره هرگز خوانده نمی‌شود: پیش از نوشتن درخواست
        # حذف می‌شود و فقط پاسخی پذیرفته است که بعد از درخواست نوشته شود.
        resp.unlink(missing_ok=True)
        import uuid
        nonce = uuid.uuid4().hex
        tmp = req.with_suffix(".tmp")
        tmp.write_text(json.dumps({"system": system, "user": user,
                                   "nonce": nonce},
                                  ensure_ascii=False), encoding="utf-8")
        tmp.rename(req)
        req_mtime = req.stat().st_mtime
        deadline = time.time() + 3600
        while time.time() < deadline:
            if (resp.exists() and resp.stat().st_size > 0
                    and resp.stat().st_mtime >= req_mtime):
                return resp.read_text(encoding="utf-8").strip()
            time.sleep(2)
        raise ProviderTimeoutError("پاسخ مهیال در پل فایلی نرسید (timeout).")


class BlazeHelperProvider:
    """مدل از طریق helper محلی Blaze (کلید در گاوصندوق امن، بیرون از پروژه).

    helper پرامپت را از stdin می‌گیرد و پاسخ مدل را چاپ می‌کند؛ هیچ کلیدی
    در این پروژه خوانده یا ذخیره نمی‌شود.
    """

    HELPER = Path.home() / "workspace/custom-connectors/custom.blazeapi/bin/chat.py"

    def __init__(self, model: str = ""):
        self.model = model
        self.calls: list[tuple[str, str]] = []

    def complete(self, system: str, user: str) -> str:
        import subprocess

        if not self.HELPER.exists():
            raise RuntimeError(f"helper Blaze پیدا نشد: {self.HELPER}")
        self.calls.append((system, user))
        cmd = ["python3", str(self.HELPER)]
        if self.model:
            cmd += ["--model", self.model]
        last_err = ""
        for attempt in range(4):
            try:
                out = subprocess.run(cmd, input=f"{system}\n\n{user}",
                                     capture_output=True, text=True, timeout=900)
            except subprocess.TimeoutExpired as exc:
                raise ProviderTimeoutError(
                    "Blaze روی این قطعه timeout شد.") from exc
            if out.returncode == 0 and out.stdout.strip():
                return out.stdout.strip()
            last_err = out.stderr[-500:] or "empty output"
            if is_quota_error(last_err):
                raise QuotaError(
                    "سهمیه/محدودیت نرخ Blaze؛ تلاش دوباره انجام نشد. "
                    f"{last_err}")
            if is_timeout_error(last_err):
                raise ProviderTimeoutError(
                    f"Blaze روی این قطعه timeout شد: {last_err}")
            if attempt < 3:
                _retry_pause(attempt)
        raise RuntimeError(f"Blaze ناموفق بود: {last_err}")

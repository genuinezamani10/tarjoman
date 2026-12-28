"""هارنس ترجمان: لایهٔ نرم‌افزاری دور مدل برای ترجمهٔ فارسی یکدست و کامل."""
from .detect import detect_mode
from .chunking import chunk_text, Chunk
from .glossary import Glossary
from .library import Library, BookMeta
from .pipeline import translate_text, TranslationResult
from .providers import MockProvider, ModelConfig, OpenAICompatibleProvider
from .review import review_chunk, ReviewIssue

__all__ = ["detect_mode", "chunk_text", "Chunk", "Glossary", "Library", "BookMeta",
           "translate_text", "TranslationResult", "MockProvider", "ModelConfig",
           "OpenAICompatibleProvider", "review_chunk", "ReviewIssue"]

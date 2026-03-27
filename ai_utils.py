import os
import logging
from typing import Optional

try:
    import google.generativeai as genai
except Exception:  # pragma: no cover
    genai = None  # type: ignore

logger = logging.getLogger(__name__)

_GEMINI_API_KEY = os.getenv('GOOGLE_GEMINI_API_KEY') or os.getenv('GOOGLE_API_KEY')

if genai and _GEMINI_API_KEY:
    try:
        genai.configure(api_key=_GEMINI_API_KEY)
        _model = genai.GenerativeModel('gemini-2.0-flash')
    except Exception as e:  # pragma: no cover
        logger.warning(f"AI init failed, falling back to rule-based summaries: {e}")
        _model = None
else:
    _model = None


def summarize_message(text: str, fallback: str) -> str:
    """Return a short, user-friendly summary. Uses Gemini if available, else returns fallback.
    Keeps response under ~120 chars. Never raises.
    """
    text = (text or '').strip()
    fb = (fallback or text or '').strip()
    if not _model:
        return fb[:200]
    try:
        prompt = (
            "Rewrite the following log into a short, user-friendly dashboard message (<=120 chars). "
            "No codes, no JSON, no quotes. Only the final sentence.\n\nLog:\n" + text
        )
        resp = _model.generate_content(prompt)
        out = (getattr(resp, 'text', None) or '').strip()
        if not out:
            return fb[:200]
        # Normalize to single line
        out = ' '.join(out.split())
        return out[:200]
    except Exception as e:  # pragma: no cover
        logger.debug(f"AI summarize failed: {e}")
        return fb[:200]

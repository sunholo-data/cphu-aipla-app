"""Gemini speech-to-text provider (RAQ-1 M1).

Transcribes audio by handing the whole clip to a Gemini model with a grounding
prompt — *not* a classic ASR. The 16 June Jutland demo spike proved this on the
real classroom audio: Cloud STT v1 single-language returned 360 chars of garbage
on the Danish/English code-switched discussion; Gemini returned ~12k chars,
accurate, with the physics terms and the tutor's turns correct — and at ~8-16x
lower cost. See research-audio-capture-quality.md (SEQUENCE 1.1.35).

**Config-driven model.** Set `VOICE_STT_PROVIDER=gemini` and the model resolves
from the central registry (`config/models.yaml` `platform_default`) — the SAME
model the rest of the platform uses, one knob, no STT-specific version pinned in
code. An explicit `gemini_<model>` still overrides for a one-off. This routes the
lesson-recording transcribe path (`recording_routes._transcribe_segment_in_background`)
through Gemini with no route change. Cloud STT was removed entirely (it garbled
the audio); there is no fallback.

Auth: Application Default Credentials via Vertex (`genai.Client(vertexai=True)`),
the same pattern as `reports/narrative.py` and `tools/structured_extraction.py`.

**Inline only.** A 50 s capture segment is ~1.6 MB, well under the inline-request
ceiling. Whole-recording transcription of a full session (tens of MB) goes via a
GCS URI and is a separate route (RAQ-1 M6), not this per-segment path.
"""

from __future__ import annotations

import logging
import re

from voice.base import VoiceCapabilities

logger = logging.getLogger(__name__)

# Gemini inline-request audio ceiling (the whole request must stay well under
# ~20 MB). Segments are ~1.6 MB; anything larger should use the GCS-URI path.
_MAX_INLINE_BYTES = 18 * 1024 * 1024

# A 50 s classroom audio segment cannot legitimately exceed ~1,500 tokens;
# capping output prevents runaway repetition loops (wide-seal-54 seq=31: 28k chars).
_MAX_OUTPUT_TOKENS = 2048

# Detects a 1–6 word phrase repeated 4+ times consecutively (e.g. "at lade være med ...").
_REPETITION_LOOP_RE = re.compile(r"(\b\w+(?:\s+\w+){0,5}\b)(?:[\s,.!?]+\1){3,}", re.IGNORECASE)

# Languages the grounding prompt is tuned for (Danish primary, English mixed in).
_LANGUAGES = ["da", "en", "sv", "no", "de", "fr"]

_PROMPT = (
    "You are transcribing a recording of a Danish upper-secondary physics lesson "
    "using the AIPLA platform: a small group of students discussing physics, often "
    "with an AI tutor. They speak Danish and English and frequently switch "
    "mid-sentence — physics terms are usually English. Transcribe the audio "
    "VERBATIM. Keep each phrase in the language actually spoken; do NOT translate. "
    "Use punctuation. Put each speaker turn on its own line. "
    "If the clip contains only silence, rustling, or unintelligible background "
    "noise with no clear speech, return an empty string — never invent or guess "
    "text. Never repeat a phrase unless the speaker actually repeated it. "
    "Return ONLY the transcript text — no preamble, no commentary, no markdown."
)


def _has_repetition_loop(text: str) -> bool:
    return bool(text and _REPETITION_LOOP_RE.search(text))


def _collapse_repetition_loops(text: str) -> str:
    """Collapse runaway consecutive phrase loops down to a single occurrence."""
    return _REPETITION_LOOP_RE.sub(r"\1", text).strip()


class GeminiSTTProvider:
    """STT provider backed by a Gemini model.

    Default (``model=None``, registry name ``"gemini"``): interactive ``transcribe``
    resolves from ``config/models.yaml`` ``platform_default``, while background
    ``transcribe_long`` resolves from ``purposes.stt_recording`` (smart tier) so
    recorded lessons avoid flash-lite repetition loops. An explicit
    ``gemini_<model>`` overrides both (name ``"gemini_<model>"``, model
    ``gemini-<model>``).
    """

    name: str

    def __init__(self, model: str | None = None, *, client=None):
        self._explicit_model = bool(model)
        if model:
            short = model.removeprefix("gemini-")
            self.model = f"gemini-{short}"
            self.name = f"gemini_{short}"
        else:
            # Config-driven: the platform default model (config/models.yaml).
            # One knob — change platform_default and STT follows, no code change.
            from config.models import load_models_config

            cfg = load_models_config()
            entry = next((m for m in cfg.models if m.id == cfg.platform_default), None)
            self.model = entry.api_name if entry else cfg.platform_default
            self.name = "gemini"
        # Lazy: constructing the genai client resolves ADC + opens a channel,
        # wasteful at import/registry time. Tests inject a fake client.
        self._client = client

    def _recording_model(self) -> str:
        """Model for background ``transcribe_long`` calls (``stt_recording`` purpose)."""
        if self._explicit_model:
            return self.model
        from config.models import model_for

        return model_for("stt_recording")

    def _get_client(self):
        if self._client is None:
            from google import genai

            self._client = genai.Client(vertexai=True)
        return self._client

    async def _run_transcribe(self, audio: bytes, mime: str, model: str) -> str:
        if not audio:
            return ""
        if len(audio) > _MAX_INLINE_BYTES:
            raise ValueError(
                f"audio too large for inline Gemini: {len(audio)} bytes > {_MAX_INLINE_BYTES} "
                "(use the GCS-URI whole-file path for full sessions)"
            )
        from google.genai import types

        client = self._get_client()
        cfg = types.GenerateContentConfig(
            temperature=0.0,
            max_output_tokens=_MAX_OUTPUT_TOKENS,
            # Verbatim transcription does not benefit from extended reasoning;
            # disabling thinking avoids 60-90s stalls and unnecessary thinking tokens.
            thinking_config=types.ThinkingConfig(thinking_budget=0),
        )
        try:
            resp = await client.aio.models.generate_content(
                model=model,
                contents=[
                    types.Part.from_bytes(data=audio, mime_type=mime or "audio/wav"),
                    _PROMPT,
                ],
                config=cfg,
            )
            text = (resp.text or "").strip()
            if _has_repetition_loop(text):
                logger.warning("gemini stt repetition loop detected (model=%s, len=%d); collapsing", model, len(text))
                text = _collapse_repetition_loops(text)
            return text
        except Exception as exc:
            logger.warning("gemini stt failed (model=%s): %s", model, exc)
            raise RuntimeError(f"Gemini STT failed: {exc}") from exc

    async def transcribe(self, audio: bytes, mime: str, lang: str, extras: dict | None) -> str:
        """Transcribe ``audio`` inline via Gemini. ``lang`` is advisory — the
        grounding prompt already handles Danish/English code-switching."""
        return await self._run_transcribe(audio, mime, self.model)

    async def transcribe_long(self, audio: bytes, mime: str, lang: str, extras: dict | None = None) -> str:
        """Background lesson-recording transcription. Uses ``stt_recording``
        (smart tier) when no explicit model override was supplied."""
        return await self._run_transcribe(audio, mime, self._recording_model())

    def describe(self) -> VoiceCapabilities:
        return {
            "tts": False,
            "stt": True,
            "streaming": False,
            "languages": list(_LANGUAGES),
        }

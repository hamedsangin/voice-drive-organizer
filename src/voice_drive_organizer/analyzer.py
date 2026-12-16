"""Gemini-powered multi-chunk audio analyzer returning structured summaries."""

from __future__ import annotations

import json
import time
from pathlib import Path

from .models import AudioAnalysis, CategorySpec


def build_analysis_prompt(
    *,
    original_filename: str,
    date_str: str,
    time_str: str,
    duration_min: float,
    categories: list[CategorySpec],
    summary_language: str = "fa",
) -> str:
    cat_lines = "\n".join(
        f'- "{c.folder_name}": {c.display_name} ({c.description})' for c in categories
    )
    lang_instruction = (
        "Write `title_local`, `date_context`, `summary`, and `key_points` in clear, natural Persian (Farsi), keeping technical English/foreign terms and proper names intact."
        if summary_language == "fa"
        else f"Write `title_local`, `date_context`, `summary`, and `key_points` in natural language '{summary_language}'."
    )
    return f"""Analyze the attached audio recording(s) completely and accurately.

Recording metadata:
- Original filename: {original_filename}
- Parsed date/time: {date_str} {time_str}
- Total duration: {duration_min:.1f} minutes

Allowed category folders (choose the single best fit for `category_folder`):
{cat_lines}

Instructions:
1. Listen to ALL attached audio parts in chronological order.
2. Identify every speaker or person explicitly named/addressed, along with their role/affiliation if stated. Never fabricate names you did not hear; if a speaker's name is unstated, describe their role accurately.
3. Extract when the recording happened (date/time + any event/session context mentioned), what it was about, who participated, concrete key points/decisions/action items, and 10-18 bilingual searchable keywords.
4. {lang_instruction}
5. Produce `short_slug_en` as 3-6 concise lowercase ASCII words separated by hyphens (only a-z, 0-9, hyphens).
6. Return strictly valid JSON matching the required schema.
"""


def build_response_schema(categories: list[CategorySpec]) -> dict:
    folder_names = [c.folder_name for c in categories]
    return {
        "type": "OBJECT",
        "properties": {
            "short_slug_en": {"type": "STRING"},
            "title_local": {"type": "STRING"},
            "title_en": {"type": "STRING"},
            "category_folder": {"type": "STRING", "enum": folder_names},
            "languages": {"type": "ARRAY", "items": {"type": "STRING"}},
            "date_context": {"type": "STRING"},
            "participants": {"type": "ARRAY", "items": {"type": "STRING"}},
            "summary": {"type": "STRING"},
            "key_points": {"type": "ARRAY", "items": {"type": "STRING"}},
            "keywords": {"type": "ARRAY", "items": {"type": "STRING"}},
        },
        "required": [
            "short_slug_en",
            "title_local",
            "title_en",
            "category_folder",
            "languages",
            "date_context",
            "participants",
            "summary",
            "key_points",
            "keywords",
        ],
    }


class GeminiAudioAnalyzer:
    """Uploads audio chunks to the Gemini Files API, extracts structured metadata, and deletes remote temp files."""

    def __init__(self, api_key: str, model: str = "gemini-2.5-flash") -> None:
        from google import genai  # lazy import so unit tests can run without SDK installed

        self._genai = genai
        self._client = genai.Client(api_key=api_key)
        self._model = model

    def _wait_until_active(self, uploaded_file: object, timeout_sec: int = 300) -> object:
        start = time.monotonic()
        current = uploaded_file
        while getattr(getattr(current, "state", None), "name", "ACTIVE") == "PROCESSING":
            if time.monotonic() - start > timeout_sec:
                raise TimeoutError(f"Gemini file processing timed out: {current.name}")
            time.sleep(3)
            current = self._client.files.get(name=current.name)
        state_name = getattr(getattr(current, "state", None), "name", "ACTIVE")
        if state_name == "FAILED":
            raise RuntimeError(f"Gemini failed to process audio file: {current.name}")
        return current

    def analyze(
        self,
        chunk_paths: list[Path],
        *,
        original_filename: str,
        date_str: str,
        time_str: str,
        duration_min: float,
        categories: list[CategorySpec],
        summary_language: str = "fa",
    ) -> AudioAnalysis:
        from google.genai import types

        uploaded_files = []
        try:
            for chunk in chunk_paths:
                remote = self._client.files.upload(file=str(chunk))
                remote = self._wait_until_active(remote)
                uploaded_files.append(remote)

            prompt = build_analysis_prompt(
                original_filename=original_filename,
                date_str=date_str,
                time_str=time_str,
                duration_min=duration_min,
                categories=categories,
                summary_language=summary_language,
            )
            schema = build_response_schema(categories)

            contents = [*uploaded_files, prompt]
            response = self._client.models.generate_content(
                model=self._model,
                contents=contents,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=schema,
                ),
            )
            payload = json.loads(response.text)
            return AudioAnalysis(
                short_slug_en=payload["short_slug_en"],
                title_local=payload["title_local"],
                title_en=payload["title_en"],
                category_folder=payload["category_folder"],
                languages=list(payload.get("languages", [])),
                date_context=payload["date_context"],
                participants=list(payload.get("participants", [])),
                summary=payload["summary"],
                key_points=list(payload.get("key_points", [])),
                keywords=list(payload.get("keywords", [])),
            )
        finally:
            for remote in uploaded_files:
                try:
                    self._client.files.delete(name=remote.name)
                except Exception:
                    pass

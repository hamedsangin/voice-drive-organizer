"""Data models for voice recording metadata and structured AI summaries."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class CategorySpec:
    folder_name: str
    display_name: str
    description: str


@dataclass
class AudioAnalysis:
    short_slug_en: str
    title_local: str
    title_en: str
    category_folder: str
    languages: list[str]
    date_context: str
    participants: list[str]
    summary: str
    key_points: list[str]
    keywords: list[str]


@dataclass
class DriveAudioItem:
    file_id: str
    name: str
    mime_type: str
    size_bytes: int
    created_time: str = ""
    md5_checksum: str = ""


@dataclass
class ProcessedRecording:
    source_file_id: str
    original_filename: str
    new_filename: str
    category_folder: str
    category_display_name: str
    date_str: str
    time_str: str
    duration_min: float
    size_mb: float
    sha256: str
    audio_drive_url: str
    summary_doc_id: str
    summary_doc_url: str
    analysis: AudioAnalysis
    skipped_duplicate: bool = False
    warnings: list[str] = field(default_factory=list)

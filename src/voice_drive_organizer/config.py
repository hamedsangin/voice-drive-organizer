"""Configuration loader backed strictly by environment variables and JSON category config."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

from .models import CategorySpec

DEFAULT_CATEGORIES: list[CategorySpec] = [
    CategorySpec(
        folder_name="01_Supervisor_and_Research_Meetings",
        display_name="Supervisor & Research Meetings",
        description="1-on-1 meetings with professors, advisors, or research supervisors",
    ),
    CategorySpec(
        folder_name="02_Project_and_Team_Meetings",
        display_name="Project & Team Meetings",
        description="Project syncs, technical discussions, team standups, and interviews",
    ),
    CategorySpec(
        folder_name="03_Lectures_and_Workshops",
        display_name="Lectures & Workshops",
        description="University lectures, software workshops, tutorials, and training",
    ),
    CategorySpec(
        folder_name="04_Seminars_and_Events",
        display_name="Seminars & Events",
        description="Talks, Q&A sessions, hackathons, webinars, and conferences",
    ),
    CategorySpec(
        folder_name="05_Personal_and_Other",
        display_name="Personal & Other",
        description="Informal chats, voice memos, networking calls, and other recordings",
    ),
]


@dataclass(frozen=True)
class Settings:
    gemini_api_key: str
    gemini_model: str
    drive_root_folder_id: str
    drive_inbox_folder_id: str
    drive_index_sheet_id: str
    google_oauth_json: str
    google_service_account_json: str
    summary_language: str
    summary_direction: str
    chunk_duration_seconds: int
    categories: list[CategorySpec]
    duplicates_folder_name: str

    def category_by_folder(self, folder_name: str) -> CategorySpec:
        for cat in self.categories:
            if cat.folder_name == folder_name:
                return cat
        return self.categories[-1]


def load_categories(config_path: str | None) -> tuple[list[CategorySpec], str]:
    """Load category definitions from JSON file, or fall back to built-in defaults."""
    if not config_path:
        return list(DEFAULT_CATEGORIES), "99_Duplicates"

    path = Path(config_path)
    if not path.exists():
        return list(DEFAULT_CATEGORIES), "99_Duplicates"

    raw = json.loads(path.read_text(encoding="utf-8"))
    cats = [
        CategorySpec(
            folder_name=item["folder_name"],
            display_name=item.get("display_name", item["folder_name"]),
            description=item.get("description", ""),
        )
        for item in raw.get("categories", [])
    ]
    if not cats:
        cats = list(DEFAULT_CATEGORIES)
    dup_folder = raw.get("duplicates_folder_name", "99_Duplicates")
    return cats, dup_folder


def load_settings(require_gemini: bool = True) -> Settings:
    """Read runtime settings from environment variables."""
    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    if require_gemini and not gemini_key:
        raise ValueError("Missing required environment variable: GEMINI_API_KEY")

    root_id = os.getenv("DRIVE_ROOT_FOLDER_ID", "").strip()
    inbox_id = os.getenv("DRIVE_INBOX_FOLDER_ID", "").strip()
    sheet_id = os.getenv("DRIVE_INDEX_SHEET_ID", "").strip()
    oauth_json = os.getenv("GOOGLE_OAUTH_CREDENTIALS_JSON", "").strip()
    sa_json = os.getenv("GOOGLE_SERVICE_ACCOUNT_JSON", "").strip()

    if not oauth_json and not sa_json:
        raise ValueError(
            "Provide either GOOGLE_OAUTH_CREDENTIALS_JSON or GOOGLE_SERVICE_ACCOUNT_JSON."
        )

    cats, dup_folder = load_categories(os.getenv("CATEGORIES_CONFIG_PATH"))
    summary_lang = os.getenv("SUMMARY_LANGUAGE", "fa").strip().lower() or "fa"
    default_dir = "rtl" if summary_lang in {"fa", "ar", "he", "ur"} else "ltr"
    direction = os.getenv("SUMMARY_DIRECTION", default_dir).strip().lower() or default_dir

    return Settings(
        gemini_api_key=gemini_key,
        gemini_model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip(),
        drive_root_folder_id=root_id,
        drive_inbox_folder_id=inbox_id,
        drive_index_sheet_id=sheet_id,
        google_oauth_json=oauth_json,
        google_service_account_json=sa_json,
        summary_language=summary_lang,
        summary_direction=direction,
        chunk_duration_seconds=int(os.getenv("CHUNK_DURATION_SECONDS", "1800")),
        categories=cats,
        duplicates_folder_name=dup_folder,
    )

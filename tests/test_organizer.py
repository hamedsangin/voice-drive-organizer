"""Unit tests for voice_drive_organizer (no network or personal data required)."""

from __future__ import annotations

import json
from pathlib import Path

from voice_drive_organizer.audio_utils import (
    build_organized_filename,
    compute_sha256,
    is_supported_audio,
    parse_date_time_from_filename,
    sanitize_slug,
)
from voice_drive_organizer.config import DEFAULT_CATEGORIES, Settings, load_categories
from voice_drive_organizer.formatter import build_sheet_row, render_summary_html
from voice_drive_organizer.models import AudioAnalysis, DriveAudioItem
from voice_drive_organizer.pipeline import process_inbox


class FakeDrive:
    def __init__(self, inbox_items: list[DriveAudioItem], existing_md5s: set[str] | None = None):
        self.inbox_items = inbox_items
        self.existing_md5s = existing_md5s or set()
        self.folders: dict[str, str] = {}
        self.moved: list[dict] = []
        self.uploaded_docs: list[dict] = []
        self.sheet_rows: list[list[object]] = []

    def list_inbox_audio(self, inbox_folder_id: str) -> list[DriveAudioItem]:
        return list(self.inbox_items)

    def list_existing_archive_md5s(self, root_folder_id: str, inbox_folder_id: str) -> set[str]:
        return set(self.existing_md5s)

    def download_file(self, file_id: str, destination: Path) -> Path:
        destination.write_bytes(f"fake-audio-{file_id}".encode("utf-8"))
        return destination

    def ensure_subfolder(self, parent_id: str, folder_name: str) -> str:
        fid = self.folders.setdefault(folder_name, f"folder_{len(self.folders) + 1}")
        return fid

    def move_and_rename(
        self,
        file_id: str,
        *,
        new_name: str,
        from_parent_id: str,
        to_parent_id: str,
        description: str = "",
    ) -> str:
        self.moved.append(
            {
                "file_id": file_id,
                "new_name": new_name,
                "from": from_parent_id,
                "to": to_parent_id,
                "description": description,
            }
        )
        return f"https://drive.google.com/file/d/{file_id}/view"

    def upload_html_as_gdoc(self, parent_id: str, doc_title: str, html_content: str) -> tuple[str, str]:
        doc_id = f"doc_{len(self.uploaded_docs) + 1}"
        self.uploaded_docs.append(
            {"parent_id": parent_id, "title": doc_title, "html": html_content, "id": doc_id}
        )
        return doc_id, f"https://docs.google.com/document/d/{doc_id}/edit"

    def get_sheet_row_count(self, spreadsheet_id: str) -> int:
        return 1 + len(self.sheet_rows)

    def append_sheet_row(self, spreadsheet_id: str, values: list[object]) -> None:
        self.sheet_rows.append(values)


class FakeAnalyzer:
    def analyze(
        self,
        chunk_paths: list[Path],
        *,
        original_filename: str,
        date_str: str,
        time_str: str,
        duration_min: float,
        categories,
        summary_language: str = "fa",
    ) -> AudioAnalysis:
        return AudioAnalysis(
            short_slug_en="Weekly Research Sync!",
            title_local="جلسه هفتگی پژوهش",
            title_en="Weekly Research Sync",
            category_folder="01_Supervisor_and_Research_Meetings",
            languages=["English"],
            date_context="جلسه هفتگی تیم پژوهش",
            participants=["Speaker A", "Speaker B"],
            summary="خلاصه جلسه آزمایشی درباره برنامه‌ریزی آزمایش‌ها.",
            key_points=["نکته اول", "نکته دوم"],
            keywords=["پژوهش", "Research", "Sync"],
        )


def _fake_chunker(input_path: Path, work_dir: Path, chunk_seconds: int):
    work_dir.mkdir(parents=True, exist_ok=True)
    out = work_dir / "chunk_00.m4a"
    out.write_bytes(input_path.read_bytes())
    return 1260.0, [out]


def _make_settings() -> Settings:
    return Settings(
        gemini_api_key="test-key",
        gemini_model="gemini-2.5-flash",
        drive_root_folder_id="root_123",
        drive_inbox_folder_id="inbox_123",
        drive_index_sheet_id="sheet_123",
        google_oauth_json='{"client_id":"a","client_secret":"b","refresh_token":"c"}',
        google_service_account_json="",
        summary_language="fa",
        summary_direction="rtl",
        chunk_duration_seconds=1800,
        categories=DEFAULT_CATEGORIES,
        duplicates_folder_name="99_Duplicates",
    )


def test_parse_date_time_variants():
    assert parse_date_time_from_filename("03-08-2026 11.36.m4a") == ("2026-08-03", "11:36")
    assert parse_date_time_from_filename("2026-11-19_14-20_lecture.m4a") == ("2026-11-19", "14:20")
    assert parse_date_time_from_filename("Session 2 19.11.2026.m4a") == ("2026-11-19", "00:00")
    assert parse_date_time_from_filename("memo.m4a", "2026-12-01T09:15:00Z") == ("2026-12-01", "09:15")


def test_sanitize_and_filename_building():
    assert sanitize_slug("  Hello / World!! 2026  ") == "Hello-World-2026"
    assert sanitize_slug("!!!") == "voice-recording"
    name = build_organized_filename("2026-08-03", "11:36", "Project Sync & Notes", ".M4A")
    assert name == "2026-08-03_11-36_Project-Sync-Notes.m4a"


def test_supported_audio_and_sha256(tmp_path: Path):
    assert is_supported_audio("clip.M4A")
    assert is_supported_audio("clip.mp3")
    assert not is_supported_audio("notes.pdf")

    sample = tmp_path / "sample.m4a"
    sample.write_bytes(b"hello-audio")
    digest = compute_sha256(sample)
    assert len(digest) == 64


def test_load_categories_from_file(tmp_path: Path):
    cfg = tmp_path / "cats.json"
    cfg.write_text(
        json.dumps(
            {
                "categories": [
                    {
                        "folder_name": "01_Custom",
                        "display_name": "Custom",
                        "description": "Custom notes",
                    }
                ],
                "duplicates_folder_name": "99_Dups",
            }
        ),
        encoding="utf-8",
    )
    cats, dup = load_categories(str(cfg))
    assert len(cats) == 1
    assert cats[0].folder_name == "01_Custom"
    assert dup == "99_Dups"


def test_render_summary_html_and_sheet_row():
    analysis = FakeAnalyzer().analyze(
        [],
        original_filename="01-01-2026 10.00.m4a",
        date_str="2026-01-01",
        time_str="10:00",
        duration_min=21.0,
        categories=DEFAULT_CATEGORIES,
    )
    doc_html = render_summary_html(
        analysis,
        original_filename="01-01-2026 10.00.m4a",
        new_filename="2026-01-01_10-00_Weekly-Research-Sync.m4a",
        category_display="Supervisor & Research Meetings",
        date_str="2026-01-01",
        time_str="10:00",
        duration_min=21.0,
        size_mb=12.5,
        audio_drive_url="https://drive.google.com/file/d/abc/view",
        language="fa",
        direction="rtl",
    )
    assert 'dir="rtl"' in doc_html
    assert "https://drive.google.com/file/d/abc/view" in doc_html
    assert "جلسه هفتگی پژوهش" in doc_html

    row = build_sheet_row(
        2,
        date_str="2026-01-01",
        time_str="10:00",
        duration_min=21.0,
        category_display="Supervisor & Research Meetings",
        analysis=analysis,
        original_filename="01-01-2026 10.00.m4a",
        new_filename="2026-01-01_10-00_Weekly-Research-Sync.m4a",
        audio_drive_url="https://drive.google.com/file/d/abc/view",
        summary_doc_url="https://docs.google.com/document/d/doc1/edit",
    )
    assert len(row) == 15
    assert row[0] == 2
    assert row[13] == "https://drive.google.com/file/d/abc/view"


def test_pipeline_processes_new_and_skips_duplicate():
    items = [
        DriveAudioItem(
            file_id="f_dup",
            name="dup.m4a",
            mime_type="audio/mp4",
            size_bytes=1024,
            md5_checksum="already_archived_md5",
        ),
        DriveAudioItem(
            file_id="f_new",
            name="10-05-2026 09.30.m4a",
            mime_type="audio/mp4",
            size_bytes=2048,
            md5_checksum="fresh_md5",
        ),
    ]
    drive = FakeDrive(items, existing_md5s={"already_archived_md5"})
    results = process_inbox(
        _make_settings(),
        drive,
        FakeAnalyzer(),
        chunker=_fake_chunker,
    )

    assert len(results) == 2
    assert results[0].skipped_duplicate is True
    assert results[0].category_folder == "99_Duplicates"

    assert results[1].skipped_duplicate is False
    assert results[1].new_filename == "2026-05-10_09-30_Weekly-Research-Sync.m4a"
    assert results[1].summary_doc_id == "doc_1"
    assert len(drive.uploaded_docs) == 1
    assert len(drive.sheet_rows) == 1
    assert drive.sheet_rows[0][1] == "2026-05-10"

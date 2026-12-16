"""End-to-end cloud pipeline: Drive Inbox -> Gemini AI analysis -> Organized Drive Archive + Sheet Index."""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Protocol

from .audio_utils import (
    build_organized_filename,
    compute_sha256,
    parse_date_time_from_filename,
    prepare_audio_chunks,
)
from .config import Settings
from .formatter import build_sheet_row, render_summary_html
from .models import AudioAnalysis, CategorySpec, DriveAudioItem, ProcessedRecording


class DriveGateway(Protocol):
    def list_inbox_audio(self, inbox_folder_id: str) -> list[DriveAudioItem]: ...
    def list_existing_archive_md5s(self, root_folder_id: str, inbox_folder_id: str) -> set[str]: ...
    def download_file(self, file_id: str, destination: Path) -> Path: ...
    def ensure_subfolder(self, parent_id: str, folder_name: str) -> str: ...
    def move_and_rename(
        self,
        file_id: str,
        *,
        new_name: str,
        from_parent_id: str,
        to_parent_id: str,
        description: str = "",
    ) -> str: ...
    def upload_html_as_gdoc(self, parent_id: str, doc_title: str, html_content: str) -> tuple[str, str]: ...
    def get_sheet_row_count(self, spreadsheet_id: str) -> int: ...
    def append_sheet_row(self, spreadsheet_id: str, values: list[object]) -> None: ...


class AudioAnalyzer(Protocol):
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
    ) -> AudioAnalysis: ...


def process_inbox(
    settings: Settings,
    drive: DriveGateway,
    analyzer: AudioAnalyzer,
    *,
    dry_run: bool = False,
    chunker=prepare_audio_chunks,
) -> list[ProcessedRecording]:
    """Process all new audio recordings waiting in the Google Drive inbox folder."""
    if not settings.drive_root_folder_id or not settings.drive_inbox_folder_id:
        raise ValueError("DRIVE_ROOT_FOLDER_ID and DRIVE_INBOX_FOLDER_ID must be set.")

    inbox_items = drive.list_inbox_audio(settings.drive_inbox_folder_id)
    if not inbox_items:
        print("Inbox is empty. No new voice recordings to process.")
        return []

    existing_md5s = drive.list_existing_archive_md5s(
        settings.drive_root_folder_id,
        settings.drive_inbox_folder_id,
    )
    next_row_num = (
        drive.get_sheet_row_count(settings.drive_index_sheet_id)
        if settings.drive_index_sheet_id
        else 1
    )

    results: list[ProcessedRecording] = []

    for item in inbox_items:
        print(f"Processing inbox file: {item.name} ({item.file_id})")

        # Deduplicate against already-archived Drive files using MD5 checksum
        if item.md5_checksum and item.md5_checksum in existing_md5s:
            print(f"  -> Duplicate detected (MD5={item.md5_checksum}). Moving to {settings.duplicates_folder_name}.")
            if not dry_run:
                dup_folder_id = drive.ensure_subfolder(
                    settings.drive_root_folder_id,
                    settings.duplicates_folder_name,
                )
                drive.move_and_rename(
                    item.file_id,
                    new_name=item.name,
                    from_parent_id=settings.drive_inbox_folder_id,
                    to_parent_id=dup_folder_id,
                )
            results.append(
                ProcessedRecording(
                    source_file_id=item.file_id,
                    original_filename=item.name,
                    new_filename=item.name,
                    category_folder=settings.duplicates_folder_name,
                    category_display_name="Duplicates",
                    date_str="",
                    time_str="",
                    duration_min=0.0,
                    size_mb=round(item.size_bytes / (1024 * 1024), 1),
                    sha256="",
                    audio_drive_url=f"https://drive.google.com/file/d/{item.file_id}/view",
                    summary_doc_id="",
                    summary_doc_url="",
                    analysis=AudioAnalysis(
                        short_slug_en="duplicate",
                        title_local="فایل تکراری",
                        title_en="Duplicate recording",
                        category_folder=settings.duplicates_folder_name,
                        languages=[],
                        date_context="",
                        participants=[],
                        summary="",
                        key_points=[],
                        keywords=[],
                    ),
                    skipped_duplicate=True,
                )
            )
            continue

        with tempfile.TemporaryDirectory(prefix="voice_org_") as tmpdir:
            tmp_path = Path(tmpdir)
            local_audio = tmp_path / item.name
            drive.download_file(item.file_id, local_audio)

            sha256 = compute_sha256(local_audio)
            date_str, time_str = parse_date_time_from_filename(item.name, item.created_time)
            duration_sec, chunks = chunker(
                local_audio,
                tmp_path / "chunks",
                settings.chunk_duration_seconds,
            )
            duration_min = round(duration_sec / 60.0, 1)
            size_mb = round(local_audio.stat().st_size / (1024 * 1024), 1)

            analysis = analyzer.analyze(
                chunks,
                original_filename=item.name,
                date_str=date_str,
                time_str=time_str,
                duration_min=duration_min,
                categories=settings.categories,
                summary_language=settings.summary_language,
            )

            category = settings.category_by_folder(analysis.category_folder)
            ext = Path(item.name).suffix or ".m4a"
            new_filename = build_organized_filename(date_str, time_str, analysis.short_slug_en, ext)
            summary_title = f"{Path(new_filename).stem}_Summary"

            audio_drive_url = f"https://drive.google.com/file/d/{item.file_id}/view"
            summary_doc_id = ""
            summary_doc_url = ""

            if not dry_run:
                target_folder_id = drive.ensure_subfolder(
                    settings.drive_root_folder_id,
                    category.folder_name,
                )
                audio_desc = (
                    f"{analysis.title_local} | {analysis.title_en}\n"
                    f"Keywords: {', '.join(analysis.keywords)}"
                )
                audio_drive_url = drive.move_and_rename(
                    item.file_id,
                    new_name=new_filename,
                    from_parent_id=settings.drive_inbox_folder_id,
                    to_parent_id=target_folder_id,
                    description=audio_desc,
                )
                summary_html = render_summary_html(
                    analysis,
                    original_filename=item.name,
                    new_filename=new_filename,
                    category_display=category.display_name,
                    date_str=date_str,
                    time_str=time_str,
                    duration_min=duration_min,
                    size_mb=size_mb,
                    audio_drive_url=audio_drive_url,
                    language=settings.summary_language,
                    direction=settings.summary_direction,
                )
                summary_doc_id, summary_doc_url = drive.upload_html_as_gdoc(
                    target_folder_id,
                    summary_title,
                    summary_html,
                )
                if settings.drive_index_sheet_id:
                    row = build_sheet_row(
                        next_row_num,
                        date_str=date_str,
                        time_str=time_str,
                        duration_min=duration_min,
                        category_display=category.display_name,
                        analysis=analysis,
                        original_filename=item.name,
                        new_filename=new_filename,
                        audio_drive_url=audio_drive_url,
                        summary_doc_url=summary_doc_url,
                    )
                    drive.append_sheet_row(settings.drive_index_sheet_id, row)
                    next_row_num += 1

            if item.md5_checksum:
                existing_md5s.add(item.md5_checksum)

            print(f"  -> Filed as {category.folder_name}/{new_filename}")
            results.append(
                ProcessedRecording(
                    source_file_id=item.file_id,
                    original_filename=item.name,
                    new_filename=new_filename,
                    category_folder=category.folder_name,
                    category_display_name=category.display_name,
                    date_str=date_str,
                    time_str=time_str,
                    duration_min=duration_min,
                    size_mb=size_mb,
                    sha256=sha256,
                    audio_drive_url=audio_drive_url,
                    summary_doc_id=summary_doc_id,
                    summary_doc_url=summary_doc_url,
                    analysis=analysis,
                )
            )

    return results

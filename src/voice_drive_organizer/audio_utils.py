"""Audio utilities: hashing, filename date parsing, slug sanitization, compression, and chunking."""

from __future__ import annotations

import hashlib
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path

SUPPORTED_AUDIO_EXTENSIONS = {".m4a", ".mp3", ".wav", ".ogg", ".flac", ".aac", ".opus", ".webm"}


def is_supported_audio(filename: str) -> bool:
    return Path(filename).suffix.lower() in SUPPORTED_AUDIO_EXTENSIONS


def compute_sha256(file_path: Path) -> str:
    digest = hashlib.sha256()
    with file_path.open("rb") as fp:
        for block in iter(lambda: fp.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def parse_date_time_from_filename(filename: str, fallback_iso: str = "") -> tuple[str, str]:
    """Extract (YYYY-MM-DD, HH:MM) from common recorder filenames or ISO timestamps."""
    # Pattern 1: DD-MM-YYYY HH.MM or DD-MM-YYYY HH-MM
    m = re.search(r"(\d{2})[-._](\d{2})[-._](\d{4})[\s_T]+(\d{2})[.:-](\d{2})", filename)
    if m:
        day, month, year, hour, minute = m.groups()
        return f"{year}-{month}-{day}", f"{hour}:{minute}"

    # Pattern 2: YYYY-MM-DD HH.MM or YYYY-MM-DD_HH-MM
    m = re.search(r"(\d{4})[-._](\d{2})[-._](\d{2})[\s_T]+(\d{2})[.:-](\d{2})", filename)
    if m:
        year, month, day, hour, minute = m.groups()
        return f"{year}-{month}-{day}", f"{hour}:{minute}"

    # Pattern 3: DD.MM.YYYY or DD-MM-YYYY (date only)
    m = re.search(r"(\d{2})[-._](\d{2})[-._](\d{4})", filename)
    if m:
        day, month, year = m.groups()
        return f"{year}-{month}-{day}", "00:00"

    # Pattern 4: YYYY-MM-DD (date only)
    m = re.search(r"(\d{4})[-._](\d{2})[-._](\d{2})", filename)
    if m:
        year, month, day = m.groups()
        return f"{year}-{month}-{day}", "00:00"

    # Fallback: Drive createdTime ISO string
    if fallback_iso:
        try:
            dt = datetime.fromisoformat(fallback_iso.replace("Z", "+00:00"))
            return dt.strftime("%Y-%m-%d"), dt.strftime("%H:%M")
        except ValueError:
            pass

    now = datetime.now(timezone.utc)
    return now.strftime("%Y-%m-%d"), now.strftime("%H:%M")


def sanitize_slug(slug: str, max_length: int = 64) -> str:
    """Convert an AI-generated slug into a clean ASCII filename segment."""
    cleaned = re.sub(r"[^a-zA-Z0-9_-]+", "-", slug.strip())
    cleaned = re.sub(r"-{2,}", "-", cleaned).strip("-_")
    if not cleaned:
        return "voice-recording"
    return cleaned[:max_length].rstrip("-_")


def build_organized_filename(date_str: str, time_str: str, slug: str, original_ext: str) -> str:
    ext = original_ext.lower() if original_ext.startswith(".") else f".{original_ext.lower()}"
    safe_time = time_str.replace(":", "-") if time_str else "00-00"
    safe_slug = sanitize_slug(slug)
    return f"{date_str}_{safe_time}_{safe_slug}{ext}"


def probe_duration_seconds(file_path: Path) -> float:
    """Return audio duration in seconds using ffprobe."""
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        str(file_path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=True)
    return float(res.stdout.strip())


def prepare_audio_chunks(
    input_path: Path,
    work_dir: Path,
    chunk_seconds: int = 1800,
) -> tuple[float, list[Path]]:
    """Compress speech audio to 32kbps 16kHz mono M4A and split long files into <=chunk_seconds parts."""
    work_dir.mkdir(parents=True, exist_ok=True)
    duration = probe_duration_seconds(input_path)

    compressed = work_dir / "compressed.m4a"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(input_path),
            "-vn",
            "-ac",
            "1",
            "-ar",
            "16000",
            "-c:a",
            "aac",
            "-b:a",
            "32k",
            str(compressed),
        ],
        check=True,
        capture_output=True,
    )

    if duration <= chunk_seconds:
        return duration, [compressed]

    pattern = work_dir / "chunk_%02d.m4a"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(compressed),
            "-f",
            "segment",
            "-segment_time",
            str(chunk_seconds),
            "-c",
            "copy",
            str(pattern),
        ],
        check=True,
        capture_output=True,
    )
    chunks = sorted(work_dir.glob("chunk_*.m4a"))
    return duration, chunks or [compressed]

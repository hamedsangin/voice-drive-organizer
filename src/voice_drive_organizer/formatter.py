"""Formatters for native Google Doc HTML summaries and Google Sheets index rows."""

from __future__ import annotations

import html

from .models import AudioAnalysis

LABELS_FA = {
    "audio_link": "فایل صوتی در گوگل درایو",
    "original_name": "نام فایل اصلی",
    "category": "دسته‌بندی",
    "datetime": "تاریخ و ساعت",
    "duration_size": "مدت زمان / حجم",
    "language": "زبان",
    "when": "کی بوده؟ (زمان و زمینه)",
    "who": "با کی بوده؟ (افراد حاضر و نام‌برده‌شده)",
    "what": "در مورد چی بوده؟ (خلاصه کامل)",
    "key_points": "نکات کلیدی و تصمیم‌ها",
    "keywords": "کلمات کلیدی برای جستجو",
    "minutes": "دقیقه",
    "at_time": "ساعت",
}

LABELS_EN = {
    "audio_link": "Audio File in Google Drive",
    "original_name": "Original Filename",
    "category": "Category",
    "datetime": "Date & Time",
    "duration_size": "Duration / Size",
    "language": "Language(s)",
    "when": "When (Date & Context)",
    "who": "Who (Participants & Mentioned People)",
    "what": "What It Was About (Summary)",
    "key_points": "Key Points & Action Items",
    "keywords": "Search Keywords",
    "minutes": "min",
    "at_time": "at",
}


def render_summary_html(
    analysis: AudioAnalysis,
    *,
    original_filename: str,
    new_filename: str,
    category_display: str,
    date_str: str,
    time_str: str,
    duration_min: float,
    size_mb: float,
    audio_drive_url: str,
    language: str = "fa",
    direction: str = "rtl",
) -> str:
    """Render clean HTML suitable for uploading and converting to a native Google Doc."""
    labels = LABELS_FA if language == "fa" else LABELS_EN
    align = "right" if direction == "rtl" else "left"
    sep = " ، " if language == "fa" else ", "

    def esc(val: object) -> str:
        return html.escape(str(val))

    participants_li = "".join(f"<li>{esc(p)}</li>" for p in analysis.participants) or "<li>—</li>"
    key_points_li = "".join(f"<li>{esc(k)}</li>" for k in analysis.key_points) or "<li>—</li>"
    keywords_str = sep.join(analysis.keywords)
    langs_str = " / ".join(analysis.languages)

    return f"""<!DOCTYPE html>
<html lang="{esc(language)}" dir="{esc(direction)}">
<head>
  <meta charset="utf-8">
  <title>{esc(analysis.title_local)}</title>
</head>
<body style="font-family: Arial, Tahoma, sans-serif; direction: {esc(direction)}; text-align: {align}; line-height: 1.7; color: #1f2937;">
  <h1 style="color:#111827; margin-bottom:4px;">{esc(analysis.title_local)}</h1>
  <p style="color:#4b5563; direction:ltr; text-align:left; margin-top:0;"><b>{esc(analysis.title_en)}</b></p>
  <table border="1" cellpadding="6" cellspacing="0" style="border-collapse:collapse; width:100%; margin:12px 0; border-color:#d1d5db;">
    <tr><td style="background:#f3f4f6;width:28%;"><b>{labels['audio_link']}</b></td><td style="direction:ltr;text-align:left;"><a href="{esc(audio_drive_url)}">{esc(new_filename)}</a></td></tr>
    <tr><td style="background:#f3f4f6;"><b>{labels['original_name']}</b></td><td style="direction:ltr;text-align:left;">{esc(original_filename)}</td></tr>
    <tr><td style="background:#f3f4f6;"><b>{labels['category']}</b></td><td>{esc(category_display)}</td></tr>
    <tr><td style="background:#f3f4f6;"><b>{labels['datetime']}</b></td><td>{esc(date_str)} — {labels['at_time']} {esc(time_str)}</td></tr>
    <tr><td style="background:#f3f4f6;"><b>{labels['duration_size']}</b></td><td>{duration_min:.1f} {labels['minutes']} ({size_mb:.1f} MB)</td></tr>
    <tr><td style="background:#f3f4f6;"><b>{labels['language']}</b></td><td>{esc(langs_str)}</td></tr>
  </table>
  <h2 style="color:#1e40af;">{labels['when']}</h2>
  <p>{esc(analysis.date_context)}</p>
  <h2 style="color:#1e40af;">{labels['who']}</h2>
  <ul>{participants_li}</ul>
  <h2 style="color:#1e40af;">{labels['what']}</h2>
  <p>{esc(analysis.summary)}</p>
  <h2 style="color:#1e40af;">{labels['key_points']}</h2>
  <ul>{key_points_li}</ul>
  <h2 style="color:#1e40af;">{labels['keywords']}</h2>
  <p style="color:#374151;">{esc(keywords_str)}</p>
</body>
</html>"""


def build_sheet_row(
    row_number: int,
    *,
    date_str: str,
    time_str: str,
    duration_min: float,
    category_display: str,
    analysis: AudioAnalysis,
    original_filename: str,
    new_filename: str,
    audio_drive_url: str,
    summary_doc_url: str,
) -> list[object]:
    """Build a row matching the 15-column Master Index Google Sheet schema."""
    return [
        row_number,
        date_str,
        time_str,
        round(duration_min, 1),
        category_display,
        analysis.title_local,
        analysis.title_en,
        " | ".join(analysis.participants),
        analysis.summary,
        " • ".join(analysis.key_points),
        "، ".join(analysis.keywords),
        original_filename,
        new_filename,
        audio_drive_url,
        summary_doc_url,
    ]

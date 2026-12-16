# Voice Drive Organizer

**100% Cloud-Native Voice Recording Organizer, AI Summarizer & Searchable Indexer for Google Drive**  
Powered by **Gemini API**, **Google Drive & Sheets APIs**, and **GitHub Actions** — zero local storage required.

---

## What It Does

Drop any voice recording (`.m4a`, `.mp3`, `.wav`, `.ogg`, etc.) from your phone or computer into a single Google Drive **Inbox** folder (`00_Inbox_New_Recordings`). On schedule (or with one click in GitHub Actions), this cloud pipeline automatically:

1. **Deduplicates** recordings against your existing Google Drive archive (MD5 check — duplicates are safely moved to `99_Duplicates`, never deleted).
2. **Compresses & splits long recordings** (`ffmpeg`, 32 kbps / 16 kHz mono, 30-minute chunks) inside an ephemeral GitHub Actions runner so even 90+ minute lectures are analyzed thoroughly without hitting upload limits.
3. **Analyzes audio with Gemini (`gemini-2.5-flash`)** using Structured Outputs to extract:
   - **When** (`date_context`): date, time, and session/event context
   - **Who** (`participants`): speakers and mentioned people/roles
   - **What** (`summary`): concise structured summary (Persian/RTL or English/LTR)
   - **Key Points** (`key_points`): decisions, action items, references, and takeaways
   - **Search Keywords** (`keywords`): bilingual tags for instant Google Drive full-text search
4. **Organizes in Google Drive**: moves and renames the audio file (`YYYY-MM-DD_HH-MM_topic-slug.m4a`) into the right category folder and saves a matching **native Google Doc summary** right beside it (with a clickable link back to the audio file).
5. **Updates a Master Google Sheet Index**: appends a new searchable row with metadata, keywords, and direct links to both the audio file and its summary doc.

```mermaid
flowchart LR
    A["Phone / Web Upload<br/>to Drive Inbox"] --> B["GitHub Actions Runner<br/>(Scheduled / Manual)"]
    B --> C["MD5 Deduplication<br/>& ffmpeg Chunking"]
    C --> D["Gemini API<br/>Structured Audio Analysis"]
    D --> E["Move & Rename Audio<br/>in Category Folder"]
    D --> F["Create Native Google Doc<br/>Summary (RTL/LTR)"]
    D --> G["Append Row to<br/>Master Google Sheet"]
```

---

## Privacy by Design

- **Zero personal data in Git:** Audio files, credentials, and personal summaries never live in this repository (`.gitignore` blocks all audio formats, `.env`, CSVs, and credential JSONs).
- **100% cloud execution:** Recordings are processed strictly in ephemeral GitHub Actions `/tmp` storage and uploaded back to your private Google Drive.
- **No hardcoded IDs:** All Drive folder IDs, Sheet IDs, and API keys are injected at runtime via GitHub Secrets.

---

## Quick Cloud Setup (GitHub Actions)

### 1. Fork or Push This Repository
Push this repository to GitHub (Public or Private).

### 2. Create Google Drive Folders & Master Sheet
Create a root folder in Google Drive containing:
- An Inbox folder (e.g. `00_Inbox_New_Recordings`)
- A Master Index Google Sheet (optional, recommended) with header columns:
  `ردیف | تاریخ | ساعت | مدت (دقیقه) | دسته‌بندی | عنوان فارسی | عنوان انگلیسی | افراد و سخنران‌ها | خلاصه | نکات کلیدی | کلمات کلیدی | نام فایل اصلی | نام فایل جدید | لینک فایل صوتی | لینک خلاصه`

Copy the IDs from their URLs (`.../folders/<FOLDER_ID>` and `.../spreadsheets/d/<SHEET_ID>/edit`).

### 3. Generate Credentials
- **Gemini API Key:** Create a key at [Google AI Studio](https://aistudio.google.com/apikey).
- **Google Drive OAuth2 Refresh Token** *(recommended for personal My Drive accounts)*:
  1. In Google Cloud Console, enable **Google Drive API** and **Google Sheets API**.
  2. Create an **OAuth Client ID (Desktop app)** and download `client_secret.json`.
  3. Run the one-time helper once to print your JSON secret:
     ```bash
     pip install -e .
     voice-drive-organizer auth-helper --client-secrets client_secret.json
     ```
  4. Delete `client_secret.json` after copying the output to GitHub Secrets.

### 4. Add GitHub Repository Secrets
In your GitHub repo, go to **Settings → Secrets and variables → Actions → Secrets** and add:

| Secret Name | Description |
| :--- | :--- |
| `GEMINI_API_KEY` | Your Gemini API key |
| `DRIVE_ROOT_FOLDER_ID` | Google Drive root archive folder ID |
| `DRIVE_INBOX_FOLDER_ID` | Google Drive `00_Inbox_New_Recordings` folder ID |
| `DRIVE_INDEX_SHEET_ID` | Master Index Google Sheet ID |
| `GOOGLE_OAUTH_CREDENTIALS_JSON` | JSON output from `auth-helper` (personal Drive) |

*(Optional repository Variables under **Settings → Variables**: `GEMINI_MODEL`, `SUMMARY_LANGUAGE` (`fa` or `en`), `SUMMARY_DIRECTION` (`rtl` or `ltr`), `CATEGORIES_CONFIG_PATH`.)*

### 5. Drop New Recordings & Run!
Upload any new voice recording to `00_Inbox_New_Recordings` in Google Drive. GitHub Actions automatically processes it every 6 hours, or trigger it immediately from **Actions → Process Google Drive Voice Inbox → Run workflow**.

---

## CLI Usage (Optional)

```bash
# Process new files in Drive Inbox (dry run without modifying Drive)
voice-drive-organizer process-inbox --dry-run

# Process and file new recordings in Google Drive
voice-drive-organizer process-inbox

# Search across all Drive voice summaries & filenames
voice-drive-organizer search "keyword or speaker name"
```

---

## راهنمای سریع (فارسی)

این ابزار کاملاً ابری طراحی شده تا بدون نیاز به ذخیره لوکال فایل‌ها روی سیستم:
1. هر فایل صوتی جدید (از گوشی یا لپ‌تاپ) را در پوشه `00_Inbox_New_Recordings` در گوگل درایو خود قرار دهید.
2. **GitHub Actions** به‌صورت خودکار (هر ۶ ساعت یا با یک کلیک دستی) فایل جدید را با **Gemini** تحلیل می‌کند، تکراری نبودن آن را چک می‌کند، نام‌گذاری استاندارد انجام می‌دهد، آن را به پوشه موضوعی مناسب منتقل می‌کند، یک **Google Doc** خلاصه (شامل تاریخ، افراد، موضوع، نکات کلیدی، کلمات کلیدی و لینک فایل صوتی) کنارش می‌سازد و یک ردیف جدید به **Google Sheet فهرست جامع** اضافه می‌کند.
3. برای پیدا کردن هر ویسی در آینده، کافی است نام شخص، موضوع یا کلمه کلیدی را مستقیم در نوار جستجوی گوگل درایو یا داخل جدول فهرست جستجو کنید.

---

## Development & Tests

```bash
pip install -e ".[dev]"
pytest -v
```

## License

[MIT](LICENSE)

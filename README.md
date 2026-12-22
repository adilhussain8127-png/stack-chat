# Stack Chat

**Send one message to your whole list on WhatsApp or Gmail — in a single click.**

Stack Chat is a Windows desktop app for small businesses that need to reach a list of people regularly: the same message and files to everyone, without opening a single chat.

![Version](https://img.shields.io/badge/version-2.7-16a34a) ![Platform](https://img.shields.io/badge/platform-Windows-0078d6) ![Python](https://img.shields.io/badge/python-3-3776ab)

---

## Features

- **WhatsApp bulk sending** from your own number — text, photos, videos and documents
  - **Direct mode** — connects in ~1 second with no browser (uses [neonize](https://github.com/krypton-byte/neonize)); scan a QR code once inside the app
  - **Chrome mode** — WhatsApp Web through Selenium, kept as a one-click fallback
- **Gmail bulk sending** with a Gmail App Password — subject, attachments, 500/day counter and size checks
- **Contacts from a database** — SQL Server, MySQL, PostgreSQL, Oracle or SQLite, configured inside the app
- **Secure by default** — saved passwords are encrypted with Windows DPAPI; nothing is stored in plain text
- **Live sending card** — each contact pops up with their name, number and email, gets a ✓ when delivered, and slides away for the next one
- **Personalised messages** — put `{name}` in a message or subject and each contact's name from the database goes in its place
- **Human-like sending** — random gaps between messages, "typing…" shown before each message (Direct mode) and a daily limit
- **Safe by design** — duplicate numbers are removed so nobody gets the same message twice, and only one copy of the app can run at a time
- **Live progress** — delivered / failed counters, progress bar, activity log and a Windows notification when a send finishes
- **Light and dark themes**, country-code handling and quick message templates
- **Single-file `.exe`** — settings and logins live in `%LOCALAPPDATA%\StackChat`, so the app can sit anywhere

## Built with

| Area | Tools |
|---|---|
| Interface | Python, PySide6 (Qt) |
| WhatsApp | neonize (direct protocol), Selenium (WhatsApp Web) |
| Email | smtplib (Gmail SMTP over SSL) |
| Databases | pyodbc / python-tds, mysql-connector, psycopg2 / pg8000, oracledb, sqlite3 |
| Packaging | PyInstaller |

## Project structure

| File | What it does |
|---|---|
| `whatsapp_dashboard_qt.py` | The app window: layout, settings, sending flow |
| `wa_core.py` | Chrome engine, Gmail sender, database loading, encrypted settings |
| `wa_direct.py` | Direct mode engine (no Chrome) |
| `build_qt_exe.bat` | Installs dependencies and builds `StackChat.exe` |
| `version_info.txt` | Version details shown in the exe's Properties |

## Run from source

```bash
pip install -r requirements.txt
python whatsapp_dashboard_qt.py
```

## Build the .exe

Double-click **`build_qt_exe.bat`** on Windows. It installs what's needed and produces `StackChat.exe`.

## Using it responsibly

Stack Chat is meant for messaging **people who know you** — customers, members, family. WhatsApp can ban numbers that send bulk messages to strangers, and its automation (both modes) is unofficial. For large-scale marketing, use the official WhatsApp Business API instead.

---

*Built on Earth by a human called Adil Hussain.*

"""
wa_core - the sending engine and helpers shared by the WhatsApp Sender dashboards.

Contains (unchanged from the dashboard):
  * WhatsAppEngine   - drives WhatsApp Web through Chrome (Selenium)
  * number helpers   - normalize_number, parse_numbers, format_number
  * app settings     - get_app_setting / set_app_setting (app_settings.ini)
  * database helpers - load_db_config / fetch_numbers_from_db (db_config.ini):
                       MySQL, SQL Server, PostgreSQL, Oracle, SQLite
"""

import configparser
import os
import re
import subprocess
import sys
import time
import urllib.parse

try:
    from selenium.webdriver.chrome.options import Options as ChromeOptions
    from selenium.webdriver.chrome.webdriver import WebDriver as ChromeDriver
    from selenium.webdriver.chrome.service import Service as ChromeService
    from selenium.webdriver.common.by import By
    from selenium.webdriver.common.keys import Keys
    from selenium.webdriver.support import expected_conditions as EC
    from selenium.webdriver.support.ui import WebDriverWait
    from selenium.common.exceptions import TimeoutException
    SELENIUM_OK = True
except ImportError:
    SELENIUM_OK = False

# ---------------------------------------------------------------- settings
ACCOUNT_PLACEHOLDER = "Connect to detect"   # shown until the linked number is detected
DEFAULT_COUNTRY_CODE = "91"
LOGIN_TIMEOUT = 120
CHAT_TIMEOUT = 60


DATA_FOLDER_NAME = "StackChat"
_DATA_DIR = None


def exe_dir():
    """Folder the exe (or the .py file) is in."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


def app_dir():
    """Where the app keeps its data (WhatsApp login, settings, log).
    On Windows this is %LOCALAPPDATA%\\StackChat, so the exe works from any folder
    and can be moved without losing the login."""
    global _DATA_DIR
    if _DATA_DIR:
        return _DATA_DIR
    path = exe_dir()
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"),
                                                              "AppData", "Local")
        candidate = os.path.join(base, DATA_FOLDER_NAME)
        try:
            os.makedirs(candidate, exist_ok=True)
            path = candidate
        except OSError:
            pass                      # fall back to the exe's folder
    _DATA_DIR = path
    return path


# Chrome caches that are safe to skip when moving the WhatsApp login
_SKIP_COPY = {"lockfile", "SingletonLock", "SingletonCookie", "SingletonSocket",
              "Cache", "Code Cache", "GPUCache", "GrShaderCache", "ShaderCache",
              "DawnCache", "DawnGraphiteCache", "DawnWebGPUCache", "component_crx_cache"}


def migrate_old_data(log=None):
    """One-time: copy the login/settings that older versions kept next to the exe
    into the data folder. Copies (never moves), so older exes keep working."""
    import shutil
    src, dst = exe_dir(), app_dir()
    if os.path.normcase(os.path.abspath(src)) == os.path.normcase(os.path.abspath(dst)):
        return []
    copied = []
    for name in ("wa_session", "app_settings.ini", "db_config.ini", "activity_log.txt"):
        a, b = os.path.join(src, name), os.path.join(dst, name)
        if not os.path.exists(a) or os.path.exists(b):
            continue
        try:
            if os.path.isdir(a):
                def _copy(s, d):
                    try:
                        shutil.copy2(s, d)
                    except OSError:
                        pass          # a locked/temporary file - skip it
                shutil.copytree(a, b, ignore=lambda _d, names: [n for n in names if n in _SKIP_COPY],
                                copy_function=_copy)
            else:
                shutil.copy2(a, b)
            copied.append(name)
        except Exception:
            pass
    return copied


def set_country_code(code):
    """Country code added to numbers typed without one (10 digits, or 0 + 10 digits).
    Empty = never add one (every number must already include its country code)."""
    global DEFAULT_COUNTRY_CODE
    DEFAULT_COUNTRY_CODE = "".join(ch for ch in str(code or "") if ch.isdigit())[:4]
    return DEFAULT_COUNTRY_CODE


def normalize_number(raw):
    digits = "".join(ch for ch in raw if ch.isdigit())
    if not DEFAULT_COUNTRY_CODE:
        return digits.lstrip("0") if len(digits) == 11 and digits.startswith("0") else digits
    if len(digits) == 10:
        digits = DEFAULT_COUNTRY_CODE + digits
    elif len(digits) == 11 and digits.startswith("0"):
        digits = DEFAULT_COUNTRY_CODE + digits[1:]
    return digits


def format_number(digits):
    if not digits:
        return "Linked account"
    if DEFAULT_COUNTRY_CODE and digits.startswith(DEFAULT_COUNTRY_CODE) and len(digits) == 10 + len(DEFAULT_COUNTRY_CODE):
        return f"+{DEFAULT_COUNTRY_CODE} {digits[len(DEFAULT_COUNTRY_CODE):]}"
    return "+" + digits


def parse_numbers(text, keep_dupes=False):
    """Valid numbers from free text. Repeats are dropped unless keep_dupes (testing)."""
    tokens = re.split(r"[,\n;\t]+", text)
    nums = []
    for t in tokens:
        d = "".join(ch for ch in t if ch.isdigit())
        if len(d) >= 10:
            n = normalize_number(d)
            if keep_dupes or n not in nums:
                nums.append(n)
    return nums


# ================================================================ MySQL
DB_CONFIG_NAME = "db_config.ini"
DB_TEMPLATE = """; Stack Chat - database settings
; Fill these in, set enabled = yes, then open the app (or click Reload from DB).
[database]
enabled      = no
; mysql | mssql | postgres | oracle | sqlite
type         = mysql
host         = localhost
; default ports: mysql 3306, mssql 1433, postgres 5432, oracle 1521 (leave blank for default)
port         =
user         =
password     =
; mysql / mssql / postgres: database name   |  oracle: service name (e.g. XEPDB1)
; sqlite: path to the .db file
database     = your_database
table        = contacts
phone_column = phone
; optional filter, e.g.  status = 'active'
where        =
; optional: your own SELECT (first column must be the phone number).
; If set, table / phone_column / where are ignored.
query        =
; SQL Server only: yes = Windows login (no user/password needed)
trusted_connection = no
; load the numbers automatically when the app opens
auto_load    = yes
"""


APP_SETTINGS_NAME = "app_settings.ini"
SIDEBAR_W = 260   # width of the settings drawer


# ================================================================ Gmail
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")


def parse_emails(text):
    """Finds email addresses in any text; lower-cased, duplicates removed, order kept."""
    out, seen = [], set()
    for m in EMAIL_RE.findall(text or ""):
        e = m.strip(".").lower()
        if e not in seen:
            seen.add(e)
            out.append(e)
    return out


GMAIL_DAILY_LIMIT = 500     # free Gmail allows about 500 recipients a day


def gmail_sent_today():
    return int(get_app_setting("gmail_count_" + time.strftime("%Y%m%d"), "0") or 0)


def gmail_add_sent(n=1):
    key = "gmail_count_" + time.strftime("%Y%m%d")
    set_app_setting(key, str(gmail_sent_today() + n))


def wa_sent_today():
    return int(get_app_setting("wa_count_" + time.strftime("%Y%m%d"), "0") or 0)


def wa_add_sent(n=1):
    key = "wa_count_" + time.strftime("%Y%m%d")
    set_app_setting(key, str(wa_sent_today() + n))


def nice_name(name):
    """'GOLU' -> 'Golu', 'adil hussain' -> 'Adil Hussain'; mixed case is kept as typed."""
    name = (name or "").strip()
    if name and (name.isupper() or name.islower()):
        name = " ".join(w[:1].upper() + w[1:].lower() for w in name.split())
    return name


_NAME_TAG = re.compile(r"\{\s*name\s*\}", re.IGNORECASE)


def has_name_tag(text):
    return bool(_NAME_TAG.search(text or ""))


def fill_name(text, name):
    """Puts the contact's name where {name} is. With no name the tag is dropped
    neatly: 'Hi {name}, ...' becomes 'Hi, ...'."""
    if not text or not has_name_tag(text):
        return text
    name = nice_name(name)
    if name:
        return _NAME_TAG.sub(name, text)
    out = re.sub(r"[ \t]*" + _NAME_TAG.pattern, "", text, flags=re.IGNORECASE)
    out = re.sub(r"^[ \t]*[,;:][ \t]*", "", out, flags=re.MULTILINE)
    return out


def gmail_credentials():
    """(address, app_password) saved in the app, or ("", "")."""
    user = get_app_setting("gmail_user", "") or ""
    token = get_app_setting("gmail_pass_enc", "") or ""
    try:
        pw = unprotect_secret(token) if token else ""
    except Exception:
        pw = ""
    return user.strip(), pw


def save_gmail_credentials(user, app_password):
    set_app_setting("gmail_user", (user or "").strip())
    set_app_setting("gmail_pass_enc", protect_secret((app_password or "").replace(" ", "")))


class GmailSender:
    """Sends email through Gmail's SMTP server with an App Password."""
    HOST, PORT = "smtp.gmail.com", 465

    def __init__(self, user, app_password):
        self.user = (user or "").strip()
        self.password = (app_password or "").replace(" ", "")
        self.server = None

    def connect(self):
        import smtplib
        import ssl
        self.close()
        if not self.user or not self.password:
            raise RuntimeError("Gmail isn't set up yet - add your address and App Password "
                               "in the menu > Gmail account.")
        try:
            self.server = smtplib.SMTP_SSL(self.HOST, self.PORT, timeout=25,
                                           context=ssl.create_default_context())
            self.server.login(self.user, self.password)
        except smtplib.SMTPAuthenticationError:
            self.close()
            raise RuntimeError("Gmail rejected the login. Check the address and use an App "
                               "Password (Google Account > Security > App passwords), "
                               "not your normal password.")
        except OSError as e:
            self.close()
            raise RuntimeError(f"Couldn't reach Gmail: {e}")
        return True

    def close(self):
        if self.server is not None:
            try:
                self.server.quit()
            except Exception:
                pass
        self.server = None

    def _build(self, to, subject, body, files):
        import mimetypes
        from email.message import EmailMessage
        from email.utils import make_msgid
        msg = EmailMessage()
        msg["From"] = self.user
        msg["To"] = to
        msg["Subject"] = subject or ""
        msg["Message-ID"] = make_msgid(domain=self.user.split("@")[-1] or None)
        msg.set_content(body or "")
        for path in files or []:
            ctype, enc = mimetypes.guess_type(path)
            if not ctype or enc:
                ctype = "application/octet-stream"
            main, sub = ctype.split("/", 1)
            with open(path, "rb") as f:
                msg.add_attachment(f.read(), maintype=main, subtype=sub,
                                   filename=os.path.basename(path))
        return msg

    def send(self, to, subject, body, files=None):
        """Returns (ok, reason)."""
        import smtplib
        msg = self._build(to, subject, body, files)
        for attempt in (1, 2):
            try:
                if self.server is None:
                    self.connect()
                refused = self.server.send_message(msg)
                if refused:
                    return False, "address refused by Gmail"
                return True, ""
            except smtplib.SMTPRecipientsRefused:
                return False, "address refused by Gmail"
            except (smtplib.SMTPServerDisconnected, OSError) as e:
                self.close()                 # reconnect once and retry
                if attempt == 2:
                    return False, f"connection lost ({e})"
            except smtplib.SMTPDataError as e:
                return False, f"Gmail refused it ({e.smtp_code}): " \
                              + (e.smtp_error.decode(errors="ignore")[:120] if isinstance(e.smtp_error, bytes) else str(e.smtp_error))
            except smtplib.SMTPException as e:
                return False, str(e).splitlines()[0][:160]
        return False, "unknown error"


def get_app_setting(key, default="yes"):
    cp = configparser.ConfigParser(interpolation=None)
    try:
        cp.read(os.path.join(app_dir(), APP_SETTINGS_NAME), encoding="utf-8")
        return cp.get("app", key, fallback=default)
    except configparser.Error:
        return default


def set_app_setting(key, value):
    path = os.path.join(app_dir(), APP_SETTINGS_NAME)
    cp = configparser.ConfigParser(interpolation=None)
    try:
        cp.read(path, encoding="utf-8")
        if not cp.has_section("app"):
            cp.add_section("app")
        cp.set("app", key, value)
        with open(path, "w", encoding="utf-8") as f:
            cp.write(f)
    except (OSError, configparser.Error):
        pass


# ---------------------------------------------------------------- password protection
def protect_secret(text):
    """Encrypts a password for this Windows user (DPAPI); unreadable on any other PC/user."""
    import base64
    if not text:
        return ""
    data = text.encode("utf-8")
    if os.name == "nt":
        try:
            import ctypes
            from ctypes import wintypes

            class BLOB(ctypes.Structure):
                _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]
            buf = ctypes.create_string_buffer(data, len(data))
            blob_in = BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
            blob_out = BLOB()
            if ctypes.windll.crypt32.CryptProtectData(ctypes.byref(blob_in), "StackChat", None, None,
                                                      None, 0x1, ctypes.byref(blob_out)):
                enc = ctypes.string_at(blob_out.pbData, blob_out.cbData)
                ctypes.windll.kernel32.LocalFree(blob_out.pbData)
                return "dpapi:" + base64.b64encode(enc).decode("ascii")
        except Exception:
            pass
    return "b64:" + base64.b64encode(data).decode("ascii")


def unprotect_secret(token):
    import base64
    token = (token or "").strip()
    if not token:
        return ""
    kind, _, payload = token.partition(":")
    raw = base64.b64decode(payload)
    if kind == "dpapi":
        import ctypes
        from ctypes import wintypes

        class BLOB(ctypes.Structure):
            _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]
        buf = ctypes.create_string_buffer(raw, len(raw))
        blob_in = BLOB(len(raw), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
        blob_out = BLOB()
        if not ctypes.windll.crypt32.CryptUnprotectData(ctypes.byref(blob_in), None, None, None,
                                                        None, 0x1, ctypes.byref(blob_out)):
            raise RuntimeError("The saved database password can't be read on this PC or "
                               "Windows user - enter it again in Database settings.")
        dec = ctypes.string_at(blob_out.pbData, blob_out.cbData)
        ctypes.windll.kernel32.LocalFree(blob_out.pbData)
        return dec.decode("utf-8")
    return raw.decode("utf-8")


DB_FIELDS = ("enabled", "type", "host", "port", "user", "database", "table", "phone_column",
             "email_column", "where", "query", "trusted_connection", "auto_load")


def db_config_path():
    """The db_config.ini the app uses: one next to the exe wins, else the data folder."""
    beside_exe = os.path.join(exe_dir(), DB_CONFIG_NAME)
    return beside_exe if os.path.exists(beside_exe) else os.path.join(app_dir(), DB_CONFIG_NAME)


def save_db_config(values):
    """Writes the settings from the Database settings window. The password is stored
    encrypted (password_enc), never as plain text."""
    path = db_config_path()
    cp = configparser.ConfigParser(interpolation=None)
    cp["database"] = {}
    sec = cp["database"]
    for key in DB_FIELDS:
        sec[key] = str(values.get(key, "") or "").replace("\n", " ").strip()
    pw = values.get("password", "")
    sec["password_enc"] = protect_secret(pw) if pw else ""
    with open(path, "w", encoding="utf-8") as f:
        f.write("; Stack Chat - database settings (edit them in the app: menu > Database settings)\n")
        f.write("; The password is stored encrypted for this Windows user.\n")
        cp.write(f)
    return path


def load_db_config():
    """Returns (section or None, path). Creates a template file the first time.
    A db_config.ini next to the exe takes priority over the one in the data folder."""
    path = db_config_path()
    if not os.path.exists(path):
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(DB_TEMPLATE)
        except OSError:
            pass
        return None, path
    cp = configparser.ConfigParser(interpolation=None,
                                   inline_comment_prefixes=(";", "#"))
    try:
        cp.read(path, encoding="utf-8")
    except configparser.Error:
        return None, path
    for section in ("database", "mysql"):     # [mysql] = files from older versions
        if cp.has_section(section):
            sec = cp[section]
            if not (sec.get("password", "") or "").strip() and sec.get("password_enc", "").strip():
                try:
                    sec["password"] = unprotect_secret(sec.get("password_enc"))
                except Exception:
                    sec["password"] = ""      # Test connection will then report a login error
            return sec, path
    return None, path


DB_TYPES = {
    # type:      (label,                default port)
    "mysql":    ("MySQL",               3306),
    "mssql":    ("SQL Server",          1433),
    "postgres": ("PostgreSQL",          5432),
    "oracle":   ("Oracle",              1521),
    "sqlite":   ("SQLite",              None),
}
_DB_ALIASES = {"mariadb": "mysql", "sqlserver": "mssql", "sql server": "mssql",
               "microsoft sql": "mssql", "postgresql": "postgres", "pg": "postgres",
               "sqlite3": "sqlite"}


def db_type(cfg):
    t = (cfg.get("type", "mysql") or "mysql").strip().lower()
    t = _DB_ALIASES.get(t, t)
    if t not in DB_TYPES:
        raise RuntimeError(f"Unknown database type '{t}'. "
                           "Use mysql, mssql, postgres, oracle or sqlite.")
    return t


def db_label(cfg):
    try:
        return DB_TYPES[db_type(cfg)][0]
    except RuntimeError:
        return "Database"


_PLAIN_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_$#]*(\.[A-Za-z_][A-Za-z0-9_$#]*)?$")


def _ident(name, kind):
    """Quote a table/column name for this database (plain names are left as they are,
    so Oracle/PostgreSQL case rules keep working)."""
    name = name.strip()
    if _PLAIN_NAME.match(name):
        return name
    if kind == "mysql":
        return "`" + name.replace("`", "``") + "`"
    if kind == "mssql":
        return "[" + name.replace("]", "]]") + "]"
    return '"' + name.replace('"', '""') + '"'


def build_db_query(cfg, kind, column_key="phone_column", default_col="phone"):
    query = cfg.get("query", "").strip().rstrip(";")
    if query and column_key == "phone_column":
        return query
    query = (f"SELECT {_ident(cfg.get(column_key, default_col) or default_col, kind)} "
             f"FROM {_ident(cfg.get('table', 'contacts') or 'contacts', kind)}")
    where = cfg.get("where", "").strip()
    if where:
        query += " WHERE " + where
    return query


def _need(module, pip_name, label):
    import importlib
    try:
        return importlib.import_module(module)
    except ImportError:
        raise RuntimeError(f"The {label} driver is not included in this build "
                           f"(pip install {pip_name}, then rebuild).")


def _connect_db(cfg, kind):
    label, default_port = DB_TYPES[kind]
    host = (cfg.get("host", "localhost") or "localhost").strip()
    port_txt = (cfg.get("port", "") or "").strip()
    port = int(port_txt) if port_txt else default_port
    user = cfg.get("user", "") or ""
    password = cfg.get("password", "") or ""
    database = (cfg.get("database", "") or "").strip()

    if kind == "mysql":
        try:
            import mysql.connector as drv
            return drv.connect(host=host, port=port, user=user, password=password,
                               database=database, connection_timeout=8)
        except ImportError:
            drv = _need("pymysql", "mysql-connector-python", label)
            return drv.connect(host=host, port=port, user=user, password=password,
                               database=database, connect_timeout=8)

    trusted = cfg.get("trusted_connection", "no").strip().lower() in ("yes", "true", "1")

    if kind == "mssql":
        try:
            import pyodbc
        except ImportError:
            pyodbc = None
        if pyodbc is None:                       # pure-Python backup driver
            pytds = _need("pytds", "pyodbc", label)
            kw = {"database": database or None, "login_timeout": 8, "timeout": 30}
            if "\\" in host:
                kw["server"], kw["instance"] = host.split("\\", 1)
            else:
                kw["server"], kw["port"] = host, port
            if trusted:
                from pytds.login import SspiAuth
                kw["auth"] = SspiAuth()
            else:
                kw["user"], kw["password"] = user, password
            return pytds.connect(**kw)
        installed = pyodbc.drivers()
        driver = next((d for d in ("ODBC Driver 18 for SQL Server", "ODBC Driver 17 for SQL Server",
                                   "ODBC Driver 13 for SQL Server", "SQL Server Native Client 11.0",
                                   "SQL Server") if d in installed), None)
        if not driver:
            raise RuntimeError("No SQL Server ODBC driver found on this PC. Install "
                               "'ODBC Driver 18 for SQL Server' from Microsoft.")
        server = host if ("\\" in host or "," in host) else f"{host},{port}"
        parts = [f"DRIVER={{{driver}}}", f"SERVER={server}", "TrustServerCertificate=yes"]
        if database:
            parts.append(f"DATABASE={database}")
        if trusted:
            parts.append("Trusted_Connection=yes")
        else:
            parts += [f"UID={user}", "PWD={" + password.replace("}", "}}") + "}"]
        return pyodbc.connect(";".join(parts), timeout=8)

    if kind == "postgres":
        try:
            import psycopg2 as drv
            return drv.connect(host=host, port=port, user=user, password=password,
                               dbname=database, connect_timeout=8)
        except ImportError:                      # pure-Python backup driver
            _need("pg8000", "psycopg2-binary", label)
            import pg8000.dbapi as drv
            return drv.connect(host=host, port=port, user=user, password=password,
                               database=database, timeout=8)

    if kind == "oracle":
        oracledb = _need("oracledb", "oracledb", label)
        return oracledb.connect(user=user, password=password,
                                dsn=f"{host}:{port}/{database}", tcp_connect_timeout=8)

    if kind == "sqlite":
        import sqlite3
        path = database or "contacts.db"
        if not os.path.isabs(path):
            for base in (exe_dir(), app_dir()):
                if os.path.exists(os.path.join(base, path)):
                    path = os.path.join(base, path)
                    break
        if not os.path.exists(path):
            raise RuntimeError(f"SQLite file not found: {path}")
        return sqlite3.connect(path, timeout=8)


def fetch_emails_from_db(cfg):
    """Reads the email column (email_column, default 'email'); returns (emails, rows_read)."""
    kind = db_type(cfg)
    query = build_db_query(cfg, kind, "email_column", "email")
    conn = _connect_db(cfg, kind)
    try:
        cur = conn.cursor()
        cur.execute(query)
        rows = cur.fetchall()
        cur.close()
    finally:
        conn.close()
    text = "\n".join(str(r[0]) for r in rows if r and r[0] is not None)
    return parse_emails(text), len(rows)


def fetch_numbers_from_db(cfg, keep_dupes=False):
    """Runs the query on the configured database and returns (numbers, rows_read)."""
    kind = db_type(cfg)
    query = build_db_query(cfg, kind)
    conn = _connect_db(cfg, kind)
    try:
        cur = conn.cursor()
        cur.execute(query)
        rows = cur.fetchall()
        cur.close()
    finally:
        conn.close()
    text = "\n".join(str(r[0]) for r in rows if r and r[0] is not None)
    return parse_numbers(text, keep_dupes), len(rows)


fetch_numbers_from_mysql = fetch_numbers_from_db     # old name, kept for compatibility


def fetch_contact_details(cfg):
    """Name / phone / email for every contact, used by the "now sending" card.
    Returns {key: {"name", "phone", "email"}} keyed by normalised phone digits and by
    lower-case email. Columns that don't exist are skipped; never raises."""
    kind = db_type(cfg)
    table = _ident(cfg.get("table", "contacts") or "contacts", kind)
    cols = {"name": cfg.get("name_column", "name") or "name",
            "phone": cfg.get("phone_column", "phone") or "phone",
            "email": cfg.get("email_column", "email") or "email"}
    where = cfg.get("where", "").strip()
    tries = (("name", "phone", "email"), ("name", "phone"), ("name", "email"), ("phone", "email"))
    try:
        conn = _connect_db(cfg, kind)
    except Exception:
        return {}
    details = {}
    try:
        for want in tries:
            q = (f"SELECT {', '.join(_ident(cols[w], kind) for w in want)} FROM {table}"
                 + (f" WHERE {where}" if where else ""))
            try:
                cur = conn.cursor()
                cur.execute(q)
                rows = cur.fetchall()
                cur.close()
            except Exception:
                try:
                    conn.rollback()          # PostgreSQL needs this after a failed query
                except Exception:
                    pass
                continue
            for r in rows:
                rec = {k: (str(v).strip() if v is not None else "") for k, v in zip(want, r)}
                rec.setdefault("name", ""); rec.setdefault("phone", ""); rec.setdefault("email", "")
                digits = "".join(ch for ch in rec["phone"] if ch.isdigit())
                if len(digits) >= 10:
                    details[normalize_number(digits)] = rec
                if "@" in rec["email"]:
                    details[rec["email"].lower()] = rec
            break
    finally:
        try:
            conn.close()
        except Exception:
            pass
    return details


# ================================================================ engine
class WhatsAppEngine:
    """Drives WhatsApp Web through Chrome. Runs in a worker thread."""

    def __init__(self, log):
        self.log = log
        self.driver = None
        self.background = True     # hide Chrome after login
        self.inapp_ok = True       # open chats without reloading WhatsApp
        self.account = ""          # number of the linked WhatsApp account (detected)

    def alive(self):
        if not self.driver:
            return False
        try:
            _ = self.driver.title
            return True
        except Exception:
            self.driver = None
            return False

    @staticmethod
    def _profile_locked():
        """True if some Chrome is still holding our wa_session login open.
        Chrome keeps a 'lockfile' there while running; a leftover one from a
        crash can simply be deleted."""
        lock = os.path.join(app_dir(), "wa_session", "lockfile")
        if not os.path.exists(lock):
            return False
        try:
            os.remove(lock)
            return False
        except OSError:
            return True

    def _close_stale_chrome(self):
        """Close Chrome left running (often hidden off-screen) by an earlier session
        that still holds this dashboard's WhatsApp login. Only Chrome using our own
        wa_session folder is touched - your normal Chrome is left alone."""
        if not sys.platform.startswith("win"):
            return
        profile = os.path.join(app_dir(), "wa_session").replace("'", "''")
        script = ("$p = Get-CimInstance Win32_Process -Filter \"Name='chrome.exe'\" | "
                  "Where-Object { $_.CommandLine -and $_.CommandLine.Contains('" + profile + "') }; "
                  "$p | ForEach-Object { Stop-Process -Id $_.ProcessId -Force "
                  "-ErrorAction SilentlyContinue }; ($p | Measure-Object).Count")
        try:
            out = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                                 capture_output=True, text=True, timeout=20,
                                 creationflags=0x08000000)       # CREATE_NO_WINDOW
            count = int((out.stdout or "0").strip().splitlines()[-1] or 0)
        except Exception:
            return
        if count > 0:
            self.log(f"Closed {count} leftover Chrome process(es) from an earlier session.", "info")
            time.sleep(2)

    def connect(self):
        if self.alive():
            return True
        if self._profile_locked():              # instant check; PowerShell only if needed
            self._close_stale_chrome()
        self.log("Starting Chrome...", "info")
        opts = ChromeOptions()
        opts.add_argument(f"--user-data-dir={os.path.join(app_dir(), 'wa_session')}")
        if self.background:
            # open off-screen from the very start - no window pops up
            opts.add_argument("--window-position=-4800,-4800")
            opts.add_argument("--window-size=1366,900")
        else:
            opts.add_argument("--start-maximized")
        # keep WhatsApp running at full speed even when Chrome is minimised
        for flag in ("--disable-background-timer-throttling",
                     "--disable-backgrounding-occluded-windows",
                     "--disable-renderer-backgrounding",
                     "--disable-features=CalculateNativeWinOcclusion"):
            opts.add_argument(flag)
        for flag in ("--disable-extensions", "--disable-default-apps",
                     "--disable-component-update", "--no-default-browser-check"):
            opts.add_argument(flag)
        opts.add_experimental_option("excludeSwitches", ["enable-logging", "enable-automation"])
        # don't wait for every image/script: we poll for WhatsApp being ready ourselves
        opts.page_load_strategy = "eager"

        def make_service(path=None):
            kwargs = {"executable_path": path} if path else {}
            try:
                return ChromeService(log_output=subprocess.DEVNULL, **kwargs)
            except TypeError:
                return ChromeService(**kwargs)

        cached = get_app_setting("chromedriver_path", "")
        try:
            try:
                if cached and os.path.exists(cached):
                    # skip Selenium's driver lookup (saves 1-3 s per start)
                    self.driver = ChromeDriver(service=make_service(cached), options=opts)
                else:
                    raise FileNotFoundError
            except Exception:
                # first run, or Chrome updated and the saved driver no longer fits
                self.driver = ChromeDriver(service=make_service(), options=opts)
            try:
                set_app_setting("chromedriver_path", self.driver.service.path)
            except Exception:
                pass
        except Exception as e:
            msg = str(e).lower()
            if "already in use" in msg or "session not created" in msg:
                self.log("Close ALL Chrome windows and try again.", "error")
            elif "binary" in msg or "cannot find" in msg:
                self.log("Google Chrome is not installed.", "error")
            else:
                self.log(f"Could not start Chrome: {e}", "error")
            self.driver = None
            return False

        self.driver.get("https://web.whatsapp.com")
        if not self.background:
            self.log("If a QR code appears, scan it with your phone:", "warn")
            self.log("WhatsApp > Linked devices > Link a device", "warn")
        if not self._wait_for_login(LOGIN_TIMEOUT):
            self.log("Login timed out - click Connect and scan again.", "error")
            return False
        self.log("WhatsApp connected!", "success")
        self.account = self.detect_account()
        if self.account:
            self.log(f"Logged in as {format_number(self.account)}", "success")
        self.inapp_ok = True
        if self.background:
            self.hide()
            self.log("Chrome is running in the background (use 'Show Chrome' to see it).", "info")
        return True

    DETECT_ACCOUNT_JS = """
        var re = /(\\d{8,15})(?::\\d+)?@(c\\.us|s\\.whatsapp\\.net)/;
        var keys = ['last-wid-md', 'last-wid'];
        for (var i = 0; i < localStorage.length; i++) {
            var k = localStorage.key(i);
            if (k && k.toLowerCase().indexOf('wid') !== -1 && keys.indexOf(k) === -1) keys.push(k);
        }
        for (var j = 0; j < keys.length; j++) {
            var v = localStorage.getItem(keys[j]);
            if (v && v.length < 300) { var m = v.match(re); if (m) return m[1]; }
        }
        return '';
    """

    def detect_account(self):
        """Read the linked account's own number from WhatsApp Web's storage."""
        for _ in range(8):
            try:
                num = self.driver.execute_script(self.DETECT_ACCOUNT_JS) or ""
                if num:
                    return num
            except Exception:
                pass
            time.sleep(1)
        return ""

    QR_SELECTORS = ["canvas[aria-label*='scan' i]", "div[data-ref] canvas",
                    "[data-testid='qrcode']"]

    def _wait_for_login(self, timeout):
        """Wait for the chat list. In background mode Chrome stays hidden and is
        brought forward only if WhatsApp asks for a QR scan."""
        start = time.time()
        shown = not self.background
        while time.time() - start < timeout:
            try:
                if self.driver.find_elements(By.ID, "pane-side"):
                    return True
                if not shown:
                    qr = any(self.driver.find_elements(By.CSS_SELECTOR, s)
                             for s in self.QR_SELECTORS)
                    if qr or time.time() - start > 25:
                        self.show()
                        shown = True
                        self.log("Scan the QR code in the Chrome window: "
                                 "WhatsApp > Linked devices > Link a device", "warn")
            except Exception:
                pass
            time.sleep(0.3)
        return False

    # ---- show / hide the Chrome window ---------------------------------
    def hide(self):
        """Move Chrome off-screen. Unlike minimising, the page keeps rendering
        normally, so WhatsApp's menus and file previews still work."""
        if self.alive():
            try:
                self.driver.set_window_rect(x=-4800, y=-4800, width=1366, height=900)
            except Exception:
                try:
                    self.driver.minimize_window()
                except Exception:
                    pass

    def show(self):
        if self.alive():
            try:
                self.driver.set_window_rect(x=40, y=40, width=1366, height=900)
                self.driver.maximize_window()
                self.driver.switch_to.window(self.driver.current_window_handle)
            except Exception:
                pass

    # WhatsApp Web changes its page often, so try several ways to find things.
    COMPOSE_SELECTORS = [
        "footer div[contenteditable='true']",
        "div[contenteditable='true'][data-tab='10']",
        "div[role='textbox'][aria-label*='message' i]",
        "div[contenteditable='true'][aria-placeholder*='message' i]",
        "div[contenteditable='true'][title*='message' i]",
    ]
    SEND_SELECTORS = [
        "button[aria-label='Send']",
        "div[role='button'][aria-label='Send']",
        "span[data-icon='send']",
        "span[data-icon='wds-ic-send-filled']",
        "span[data-icon*='send']",
    ]

    def _find_visible(self, selectors):
        for sel in selectors:
            try:
                for el in self.driver.find_elements(By.CSS_SELECTOR, sel):
                    if el.is_displayed():
                        return el
            except Exception:
                continue
        return None

    def _invalid_popup(self):
        """True only if WhatsApp shows the 'number is invalid' popup."""
        try:
            for d in self.driver.find_elements(By.CSS_SELECTOR, "div[role='dialog']"):
                t = d.text.lower()
                if "invalid" in t or "not on whatsapp" in t or "isn't on whatsapp" in t:
                    return True
        except Exception:
            pass
        try:
            body = self.driver.find_element(By.TAG_NAME, "body").text.lower()
            return "phone number shared via url is invalid" in body
        except Exception:
            return False

    def _screenshot(self, number):
        name = f"debug_{number}.png"
        try:
            self.driver.save_screenshot(os.path.join(app_dir(), name))
            return name
        except Exception:
            return None

    ATTACH_SELECTORS = [
        "button[title='Attach']",
        "div[title='Attach']",
        "[aria-label='Attach']",
        "span[data-icon='plus-rounded']",
        "span[data-icon='plus']",
        "span[data-icon='attach-menu-plus']",
        "span[data-icon='clip']",
    ]
    PENDING_SELECTORS = ["span[data-icon='msg-time']", "span[data-icon='status-time']"]
    MEDIA_EXT = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".mp4", ".3gp",
                 ".mov", ".avi", ".mkv"}

    def _click(self, el):
        self.driver.execute_script(
            "var b = arguments[0].closest('button,[role=button]') || arguments[0];"
            "b.click();", el)

    def _chat_pane(self):
        """The open conversation panel. Searching only here (not the chat list)
        stops other chats' stuck messages from slowing every send down."""
        try:
            panes = self.driver.find_elements(By.CSS_SELECTOR, "#main")
            return panes[0] if panes else None
        except Exception:
            return None

    def _pending_in_chat(self):
        pane = self._chat_pane()
        root = pane if pane is not None else self.driver
        for sel in self.PENDING_SELECTORS:
            try:
                for el in root.find_elements(By.CSS_SELECTOR, sel):
                    if el.is_displayed():
                        return True
            except Exception:
                continue
        return False

    def _wait_until_sent(self, timeout=180):
        """Wait until no message in this chat shows the 'pending' clock icon,
        so we don't leave the chat while something is still uploading."""
        time.sleep(0.6)
        unscoped = self._chat_pane() is None
        if unscoped:
            timeout = min(timeout, 20)        # can't scope the search: don't wait long
        end = time.time() + timeout
        while time.time() < end:
            if not self._pending_in_chat():
                return True
            time.sleep(0.5)
        return unscoped        # unscoped: can't tell, so don't report a failure

    def _dismiss_popups(self):
        try:
            self.driver.find_element(By.TAG_NAME, "body").send_keys(Keys.ESCAPE)
        except Exception:
            pass

    def _close_extra_tabs(self, main):
        try:
            for h in self.driver.window_handles:
                if h != main:
                    self.driver.switch_to.window(h)
                    self.driver.close()
            self.driver.switch_to.window(main)
        except Exception:
            pass

    def _open_chat_inapp(self, number, message):
        """Open the chat inside the already-loaded WhatsApp page by clicking
        a wa.me link (much faster than reloading). Returns ready/invalid/None."""
        if "web.whatsapp.com" not in (self.driver.current_url or ""):
            return None
        probe = message.strip()[:20]
        # Safety: if the open chat already holds this text (e.g. a failed send),
        # we couldn't tell old chat from new one - use the safe reload instead.
        box = self._find_visible(self.COMPOSE_SELECTORS)
        if not probe or (box and box.text.strip()):
            return None
        main = self.driver.current_window_handle
        link = ("https://api.whatsapp.com/send?phone=" + number +
                "&text=" + urllib.parse.quote(message))
        self.driver.execute_script("""
            var a = document.createElement('a');
            a.href = arguments[0]; a.target = '_blank'; a.rel = 'noopener';
            a.style.display = 'none'; a.id = '__wa_sender_link';
            document.body.appendChild(a); a.click(); a.remove();
        """, link)
        time.sleep(0.6)
        if len(self.driver.window_handles) > 1:      # WhatsApp didn't catch the link
            self._close_extra_tabs(main)
            self.inapp_ok = False
            return None
        end = time.time() + 12
        while time.time() < end:
            time.sleep(0.4)
            if self._invalid_popup():
                self._dismiss_popups()
                return "invalid"
            box = self._find_visible(self.COMPOSE_SELECTORS)
            if box and probe and probe in box.text:
                return "ready"
        return None

    def _open_chat(self, number, message):
        if message and self.inapp_ok:
            try:
                state = self._open_chat_inapp(number, message)
                if state:
                    return state
            except Exception:
                pass
        return self._reload_chat(number, message)

    def _reload_chat(self, number, message=""):
        """Open the chat with a full page load (slower, but always works)."""
        url = "https://web.whatsapp.com/send?phone=" + number
        if message:
            url += "&text=" + urllib.parse.quote(message)
        self.driver.get(url)
        deadline = time.time() + CHAT_TIMEOUT
        while time.time() < deadline:
            time.sleep(0.5)
            if self._invalid_popup():
                self._dismiss_popups()
                return "invalid"
            box = self._find_visible(self.COMPOSE_SELECTORS)
            if message:
                if self._find_visible(self.SEND_SELECTORS) or (box and box.text.strip()):
                    return "ready"
            elif box:
                return "ready"
        return "timeout"

    def _send_text(self):
        time.sleep(0.5)
        btn = self._find_visible(self.SEND_SELECTORS)
        if btn:
            self._click(btn)
        else:
            box = self._find_visible(self.COMPOSE_SELECTORS)
            if not box:
                return False
            box.send_keys(Keys.ENTER)
        self._wait_until_sent(30)
        return True

    # Stops WhatsApp's menu items from opening the Windows file dialog and
    # remembers which hidden file input they tried to open, so we can fill it.
    PATCH_FILE_DIALOG_JS = """
        window.__lastFileInput = null;
        if (!window.__noFileDialog) {
            window.__noFileDialog = true;
            var orig = HTMLInputElement.prototype.click;
            HTMLInputElement.prototype.click = function () {
                if (this.type === 'file') {
                    if (!this.isConnected) {
                        this.style.display = 'none';
                        document.body.appendChild(this);
                    }
                    window.__lastFileInput = this;
                    return;
                }
                return orig.apply(this, arguments);
            };
        }
    """
    MENU_LABELS = {
        "doc": ["Document"],
        "media": ["Photos & videos", "Photos & Videos", "Photos and videos"],
    }

    def _input_from_menu(self, kind):
        """Click 'Document' / 'Photos & videos' in the attach menu and return
        the file input it belongs to (or None if the menu wasn't found)."""
        for label in self.MENU_LABELS[kind]:
            try:
                items = self.driver.find_elements(
                    By.XPATH, f"//*[normalize-space(text())='{label}']")
            except Exception:
                continue
            for it in items:
                try:
                    if not it.is_displayed():
                        continue
                    self.driver.execute_script(
                        "var b = arguments[0].closest('li,button,[role=button],[role=menuitem]')"
                        " || arguments[0]; b.click();", it)
                except Exception:
                    continue
                end = time.time() + 5
                while time.time() < end:
                    time.sleep(0.3)
                    inp = self.driver.execute_script("return window.__lastFileInput;")
                    if inp:
                        return inp
        return None

    def _reset_input(self, inp):
        """WhatsApp reuses the same hidden file input. If it already holds the
        same file, choosing it again doesn't count as a change - so empty it."""
        try:
            self.driver.execute_script("arguments[0].value = '';", inp)
        except Exception:
            pass

    def _finish_file_send(self, files, kind, doc_before=None):
        if not self._wait_until_sent(180):
            return False, "upload took too long"
        if kind == "doc" and self._doc_confirmed(files, doc_before) is False:
            # Can't see it yet - but the preview did close, so it was most likely
            # sent. Don't retry (that could send it twice); just flag it.
            diag = getattr(self, "last_doc_check", "")
            self.log("Couldn't confirm the document in the chat - please check it arrived."
                     + (f"  [{diag}]" if diag else ""), "warn")
        return True, ""

    def _send_files(self, files, kind):
        try:
            self.driver.execute_script(self.PATCH_FILE_DIALOG_JS)
        except Exception:
            pass
        btn = self._find_visible(self.ATTACH_SELECTORS)
        if not btn:
            return False, "attach button not found"
        self._click(btn)
        time.sleep(1)

        menu_input = self._input_from_menu(kind)
        if menu_input is not None:
            before = self._count_outgoing()
            doc_before = self._stem_counts(files) if kind == "doc" else None
            self._reset_input(menu_input)
            menu_input.send_keys("\n".join(files))
            self._wait_for_preview()
            end = time.time() + 45
            while time.time() < end:
                if self._unsupported_popup():
                    return False, "WhatsApp says this file type is not supported"
                if self._press_preview_send(before):
                    return self._finish_file_send(files, kind, doc_before)
                time.sleep(1)
            return False, "could not press Send on the file preview"

        # Fallback: older layout where the inputs are already on the page
        inputs = []
        end = time.time() + 10
        while time.time() < end and not inputs:
            time.sleep(0.5)
            inputs = self.driver.find_elements(By.CSS_SELECTOR, "input[type='file']")
        if not inputs:
            return False, "file picker not found"

        chosen = None
        for inp in inputs:
            accept = (inp.get_attribute("accept") or "").lower()
            if kind == "media" and "video" in accept:
                chosen = inp
                break
            if kind == "doc" and (accept in ("", "*") or "image" not in accept):
                chosen = inp
                break
        chosen = chosen or inputs[0]
        before = self._count_outgoing()
        doc_before = self._stem_counts(files) if kind == "doc" else None
        self._reset_input(chosen)
        chosen.send_keys("\n".join(files))

        self._wait_for_preview()
        end = time.time() + 45
        while time.time() < end:
            if self._press_preview_send(before):
                return self._finish_file_send(files, kind, doc_before)
            time.sleep(1)
        try:
            self.driver.find_element(By.TAG_NAME, "body").send_keys(Keys.ESCAPE)
        except Exception:
            pass
        return False, "could not press Send on the file preview"

    # -- helpers for the attachment preview -------------------------------
    PREVIEW_SEND_SELECTORS = [
        "[aria-label='Send' i]",
        "[role='button'][aria-label*='send' i]",
        "button[aria-label*='send' i]",
        "[data-icon='send']",
        "[data-icon*='send' i]",
        "[data-testid*='send' i]",
    ]

    def _unsupported_popup(self):
        try:
            for d in self.driver.find_elements(By.CSS_SELECTOR, "div[role='dialog']"):
                t = d.text.lower()
                if "not supported" in t:
                    return True
        except Exception:
            pass
        return False

    def _wait_for_preview(self, timeout=15):
        """Instead of a fixed pause, continue as soon as the preview's Send shows."""
        end = time.time() + timeout
        while time.time() < end:
            if self._unsupported_popup() or self._find_visible(self.PREVIEW_SEND_SELECTORS):
                return
            time.sleep(0.3)

    def _count_outgoing(self):
        try:
            pane = self._chat_pane()
            root = pane if pane is not None else self.driver
            n = len(root.find_elements(By.CSS_SELECTOR, "[data-id^='true_']"))
            if n == 0:
                n = len(root.find_elements(By.CSS_SELECTOR, "div.message-out"))
            return n
        except Exception:
            return -1

    STEM_COUNT_JS = """
        var m = document.querySelector('#main');
        if (!m) return null;
        var t = (m.innerText || '').toLowerCase();
        return arguments[0].map(function (s) { return t.split(s).length - 1; });
    """

    @staticmethod
    def _stems(files):
        return [os.path.splitext(os.path.basename(f))[0][:18].lower() for f in files]

    # Before sending a file: tag every outgoing message already in the chat.
    # After: look for the file name in outgoing messages WITHOUT the tag (= new ones).
    # Doesn't depend on WhatsApp's internal ids, and still works when WhatsApp
    # unloads older copies of the same file from the page.
    OUT_SEL = "[data-id^='true_'], [data-id*='true_'], div.message-out, [class*='message-out']"
    MARK_OUT_JS = """
        var m = document.querySelector('#main');
        if (!m) return null;
        var outs = m.querySelectorAll(arguments[0]);
        for (var i = 0; i < outs.length; i++) outs[i].setAttribute('data-sc-seen', '1');
        return outs.length;
    """
    NEW_OUT_HAS_JS = """
        var m = document.querySelector('#main');
        if (!m) return null;
        var outs = m.querySelectorAll(arguments[1]);
        var t = '';
        var fresh = 0;
        for (var i = 0; i < outs.length; i++) {
            if (!outs[i].hasAttribute('data-sc-seen')) { t += ' ' + (outs[i].innerText || ''); fresh++; }
        }
        t = t.toLowerCase();
        var all = (m.innerText || '').toLowerCase();
        return {outs: outs.length, fresh: fresh,
                seen: arguments[0].map(function (s) { return t.indexOf(s) >= 0; }),
                inChat: arguments[0].map(function (s) { return all.indexOf(s) >= 0; })};
    """

    def _stem_counts(self, files):
        """Snapshot before sending: (name counts in the chat, outgoing messages tagged)."""
        try:
            counts = self.driver.execute_script(self.STEM_COUNT_JS, self._stems(files))
        except Exception:
            counts = None
        try:
            tagged = self.driver.execute_script(self.MARK_OUT_JS, self.OUT_SEL)
        except Exception:
            tagged = None
        if counts is None and tagged is None:
            return None
        return (counts, tagged)

    def _doc_confirmed(self, files, before, timeout=6):
        """True / False if we could check; None if the chat couldn't be read.
        Sets self.last_doc_check to a short diagnostic string for the log."""
        self.last_doc_check = ""
        if before is None:
            return None
        counts_before, _tagged = before
        stems = self._stems(files)
        end = time.time() + timeout
        readable = False
        info = None
        while time.time() < end:
            try:
                info = self.driver.execute_script(self.NEW_OUT_HAS_JS, stems, self.OUT_SEL)
            except Exception:
                info = None
            if info:
                readable = True
                if info.get("seen") and all(info["seen"]):
                    return True
            if counts_before is not None:
                try:
                    now = self.driver.execute_script(self.STEM_COUNT_JS, stems)
                except Exception:
                    now = None
                if now is not None:
                    readable = True
                    if all(a > b for a, b in zip(now, counts_before)):
                        return True
            time.sleep(0.4)
        if info:
            self.last_doc_check = (f"out={info.get('outs')}, new={info.get('fresh')}, "
                                   f"name_in_chat={'yes' if all(info.get('inChat') or [False]) else 'no'}")
        return False if readable else None

    def _went_through(self, before, el=None, wait=4):
        """True if a new outgoing message appeared, or the clicked button vanished
        (the preview closed). A clock icon elsewhere is NOT proof - it may belong
        to the text message sent just before."""
        end = time.time() + wait
        while time.time() < end:
            time.sleep(0.4)
            if before >= 0 and self._count_outgoing() > before:
                return True
            if el is not None:
                try:
                    if not el.is_displayed():
                        return True
                except Exception:      # element gone from the page = preview closed
                    return True
        return False

    def _press_preview_send(self, before):
        # 1) known Send buttons (newest matches first)
        for sel in self.PREVIEW_SEND_SELECTORS:
            try:
                els = [e for e in self.driver.find_elements(By.CSS_SELECTOR, sel)
                       if e.is_displayed()]
            except Exception:
                continue
            for el in reversed(els):          # preview button is usually last in the page
                try:
                    self._click(el)
                except Exception:
                    continue
                if self._went_through(before, el):
                    return True

        # 2) an <svg> whose title says "send"
        try:
            titles = self.driver.find_elements(
                By.XPATH, "//*[name()='svg']/*[name()='title']"
                          "[contains(translate(., 'SEND', 'send'), 'send')]/..")
            for svg in reversed(titles):
                if svg.is_displayed():
                    self._click(svg)
                    if self._went_through(before, svg):
                        return True
        except Exception:
            pass

        # 3) press Enter (sends from the caption box)
        try:
            from selenium.webdriver.common.action_chains import ActionChains
            ActionChains(self.driver).send_keys(Keys.ENTER).perform()
            if self._went_through(before):
                return True
        except Exception:
            pass

        # 4) last resort: the round button furthest to the bottom-right of the screen
        try:
            clicked = self.driver.execute_script("""
                var best = null, score = -1;
                document.querySelectorAll('button,[role=button]').forEach(function (b) {
                    var r = b.getBoundingClientRect();
                    if (r.width < 36 || r.width > 100 || Math.abs(r.width - r.height) > 12) return;
                    if (r.bottom > window.innerHeight || r.right > window.innerWidth) return;
                    var label = ((b.getAttribute('aria-label') || '') + ' ' +
                                 (b.innerHTML.match(/data-icon="([^"]+)"/) || ['',''])[1]).toLowerCase();
                    if (/voice|record|mic|ptt|emoji|attach|plus/.test(label)) return;
                    var s = r.right + r.bottom;
                    if (s > score) { score = s; best = b; }
                });
                if (best) { best.click(); return true; }
                return false;
            """)
            if clicked and self._went_through(before):
                return True
        except Exception:
            pass
        return False

    def send(self, number, message, attachments=()):
        state = self._open_chat(number, message)
        if state == "invalid":
            return False, "number is not on WhatsApp"
        if state != "ready":
            shot = self._screenshot(number)
            extra = f" (screenshot saved as {shot})" if shot else ""
            return False, "chat did not open in time" + extra

        if message and not self._send_text():
            return False, "could not send text"

        if attachments:
            media = [p for p in attachments
                     if os.path.splitext(p)[1].lower() in self.MEDIA_EXT]
            docs = [p for p in attachments if p not in media]
            for group, kind in ((media, "media"), (docs, "doc")):
                if group:
                    ok, why = self._send_files(group, kind)
                    if not ok and "not supported" not in why:
                        # retry once on a freshly loaded chat
                        self.log(f"Retrying file for +{number} after reloading the chat...", "warn")
                        self._dismiss_popups()
                        if self._reload_chat(number) == "ready":
                            ok, why = self._send_files(group, kind)
                    if not ok:
                        shot = self._screenshot(number)
                        extra = f" (screenshot saved as {shot})" if shot else ""
                        return False, ("text sent, but " if message else "") + why + extra
        return True, "sent"

    def quit(self, timeout=6):
        """Close Chrome. Waits at most `timeout` seconds, then force-closes it."""
        driver, self.driver = self.driver, None
        if not driver:
            return
        try:
            pid = driver.service.process.pid
        except Exception:
            pid = None
        import threading

        def _q():
            try:
                driver.quit()
            except Exception:
                pass
        t = threading.Thread(target=_q, daemon=True)
        t.start()
        t.join(timeout)
        if t.is_alive() and pid and os.name == "nt":
            try:   # kill chromedriver and the Chrome windows it started
                subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"],
                               capture_output=True, timeout=10,
                               creationflags=0x08000000)   # CREATE_NO_WINDOW
            except Exception:
                pass

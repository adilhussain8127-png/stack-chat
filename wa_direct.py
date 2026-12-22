"""Direct WhatsApp engine for Stack Chat - no Chrome (beta).

Talks to WhatsApp directly through the `neonize` library (WhatsApp Web's own
protocol, the same one a linked device uses). It has the same methods as the
Chrome engine in wa_core.py, so the dashboard can switch between the two.

neonize is imported only when Direct mode is used, so if it is missing or
broken the Chrome engine keeps working exactly as before.
"""
import io
import mimetypes
import os
import random
import sys
import threading
import time

from wa_core import app_dir, LOGIN_TIMEOUT, format_number

SESSION_FILE = "wa_direct.sqlite3"          # login for Direct mode (separate from Chrome's)

IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp"}
VIDEO_EXT = {".mp4", ".3gp"}
AUDIO_EXT = {".mp3", ".ogg", ".opus", ".m4a", ".aac"}


def neonize_status():
    """(True, '') if neonize can be loaded, else (False, reason)."""
    _quiet_streams()
    try:
        import neonize.client  # noqa: F401
        return True, ""
    except Exception as e:                       # missing, or its DLL failed to load
        return False, (str(e).splitlines() or ["unknown error"])[0]


def _quiet_streams():
    """A windowed .exe has no console: give libraries somewhere harmless to print."""
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w")


def _qr_png(data):
    """QR data from WhatsApp -> PNG bytes for the dashboard to show."""
    try:
        import segno
        buf = io.BytesIO()
        segno.make_qr(data).save(buf, kind="png", scale=8, border=2)
        return buf.getvalue()
    except Exception:
        pass
    try:
        import qrcode
        buf = io.BytesIO()
        qrcode.make(data).save(buf, format="PNG")
        return buf.getvalue()
    except Exception:
        return b""


def mp4_info(path):
    """(seconds, width, height) read straight from an MP4/3GP file - no ffmpeg needed.
    Any value it can't find comes back as 0."""
    import struct
    secs = width = height = 0
    try:
        with open(path, "rb") as f:
            data = f.read()
    except OSError:
        return 0, 0, 0

    def boxes(start, end):
        i = start
        while i + 8 <= end:
            size, kind = struct.unpack(">I4s", data[i:i + 8])
            hdr = 8
            if size == 1:
                size = struct.unpack(">Q", data[i + 8:i + 16])[0]
                hdr = 16
            elif size == 0:
                size = end - i
            if size < hdr:
                return
            yield kind, i + hdr, i + size
            i += size

    for kind, b, e in boxes(0, len(data)):
        if kind != b"moov":
            continue
        for k2, b2, e2 in boxes(b, e):
            if k2 == b"mvhd":
                ver = data[b2]
                if ver == 1:
                    ts, dur = struct.unpack(">IQ", data[b2 + 20:b2 + 32])
                else:
                    ts, dur = struct.unpack(">II", data[b2 + 12:b2 + 20])
                if ts:
                    secs = int(round(dur / ts))
            elif k2 == b"trak" and not width:
                for k3, b3, e3 in boxes(b2, e2):
                    if k3 == b"tkhd":
                        w, h = struct.unpack(">II", data[e3 - 8:e3])
                        if w >> 16 and h >> 16:
                            width, height = w >> 16, h >> 16
    return secs, width, height


def _flag(obj, name):
    """Read a bool that may be a property or a method, depending on neonize version."""
    try:
        v = getattr(obj, name)
        return bool(v() if callable(v) else v)
    except Exception:
        return False


class DirectEngine:
    """WhatsApp without Chrome. Runs in a worker thread, like WhatsAppEngine."""

    kind = "direct"

    def __init__(self, log):
        self.log = log
        self.client = None
        self.account = ""
        self.background = True       # kept so the dashboard can treat both engines alike
        self.on_qr = None            # callback(png_bytes) - dashboard shows the QR
        self.on_login = None         # callback() - dashboard closes the QR window
        self.cancel = False
        self._run_error = ""
        self._thread = None
        self._told_no_ffmpeg = False
        self.typing = True           # show "online" + "typing…" before each text message
        self.on_typing = None        # callback(bool) - dashboard shows "Typing…" on the card
        self._online = False

    # ------------------------------------------------------------ connection
    def alive(self):
        c = self.client
        return bool(c) and _flag(c, "is_connected") and _flag(c, "is_logged_in")

    def _make_client(self):
        from neonize.client import NewClient
        db = os.path.join(app_dir(), SESSION_FILE)
        try:
            client = NewClient("StackChat", database=db)
        except TypeError:                         # older neonize: the name is the db path
            client = NewClient(db)

        def on_qr(_client, data):
            png = _qr_png(data)
            if self.on_qr and png:
                self.on_qr(png)
            elif not png:
                self.log("Couldn't draw the QR code (segno is missing).", "error")

        register = getattr(client, "qr", None)
        if register is None:
            register = getattr(getattr(client, "event", None), "qr", None)
        if register is not None:
            register(on_qr)
        return client

    def _run(self):
        try:
            self.client.connect()                 # may block for the whole session
        except Exception as e:
            self._run_error = (str(e).splitlines() or ["connection failed"])[0]

    def connect(self):
        if self.alive():
            return True
        ok, why = neonize_status()
        if not ok:
            self.log(f"Direct mode isn't available on this PC ({why}). "
                     "Switch Direct mode off to use Chrome.", "error")
            return False
        self.cancel = False
        self._run_error = ""
        if self.client is None or self._thread is None or not self._thread.is_alive():
            self.log("Connecting to WhatsApp directly (no Chrome)...", "info")
            try:
                self.client = self._make_client()
            except Exception as e:
                self.log(f"Could not start Direct mode: {e}", "error")
                self.client = None
                return False
            self._thread = threading.Thread(target=self._run, daemon=True)
            self._thread.start()

        start = time.time()
        while time.time() - start < LOGIN_TIMEOUT:
            if self.cancel:
                self.log("Linking cancelled.", "warn")
                if not _flag(self.client, "is_logged_in"):
                    self.quit()                   # stop asking for QR codes
                return False
            if self.alive():
                break
            if self._run_error:
                self.log(f"WhatsApp connection failed: {self._run_error}", "error")
                self.client = None
                return False
            time.sleep(0.3)
        else:
            self.log("Login timed out - click Connect and scan the QR code again.", "error")
            if not _flag(self.client, "is_logged_in"):
                self.quit()
            return False

        if self.on_login:
            self.on_login()
        self.log("WhatsApp connected (Direct mode)!", "success")
        self.account = self._detect_account()
        if self.account:
            self.log(f"Logged in as {format_number(self.account)}", "success")
        return True

    def _detect_account(self):
        for _ in range(10):
            try:
                me = self.client.get_me()
                for path in (("JID", "User"), ("jid", "User"), ("ID", "User")):
                    obj = me
                    for part in path:
                        obj = getattr(obj, part, None)
                    if obj:
                        return str(obj).split(":")[0]
            except Exception:
                pass
            time.sleep(0.5)
        return ""

    # Chrome-only actions: nothing to show or hide in Direct mode
    def hide(self):
        pass

    def show(self):
        self.log("Direct mode has no Chrome window.", "info")

    # ------------------------------------------------------------ sending
    def _jid(self, number):
        from neonize.utils import build_jid
        try:
            res = self.client.is_on_whatsapp("+" + number)
            if res:
                r = res[0]
                if hasattr(r, "IsIn") and not r.IsIn:
                    return None
                jid = getattr(r, "JID", None)
                if jid is not None and getattr(jid, "User", ""):
                    return jid
        except Exception:
            pass                                   # check unavailable - just try sending
        return build_jid(number)

    def _send_file(self, jid, path):
        if not os.path.exists(path):
            raise FileNotFoundError("file not found - was it moved or renamed?")
        ext = os.path.splitext(path)[1].lower()
        c = self.client
        if ext in IMAGE_EXT:
            return c.send_image(jid, path)
        if ext in VIDEO_EXT or ext in AUDIO_EXT:
            if not self._told_no_ffmpeg:
                try:
                    return (c.send_video if ext in VIDEO_EXT else c.send_audio)(jid, path)
                except OSError:
                    self._told_no_ffmpeg = True      # neonize wants ffmpeg - build it ourselves
            try:
                return self._send_media_manual(jid, path, video=ext in VIDEO_EXT)
            except Exception as e:
                self.log(f"Couldn't send {os.path.basename(path)} as "
                         f"{'a video' if ext in VIDEO_EXT else 'audio'} ({e}) - "
                         "sending it as a file instead.", "warn")
        return self._send_document(jid, path)

    def _send_media_manual(self, jid, path, video=True):
        """Video/audio message built without ffmpeg: upload the file, then send it
        with the length and size read from the file itself (no preview picture)."""
        from neonize.proto.waE2E.WAWebProtobufsE2E_pb2 import (Message, VideoMessage,
                                                                 AudioMessage)
        with open(path, "rb") as f:
            data = f.read()
        media_type = None
        try:
            from neonize.utils.enum import MediaType
            media_type = MediaType.MediaVideo if video else MediaType.MediaAudio
        except Exception:
            pass
        up = self.client.upload(data, media_type) if media_type is not None \
            else self.client.upload(data)

        def pick(*names):
            for n in names:
                v = getattr(up, n, None)
                if v:
                    return v
            return None

        fields = dict(URL=pick("url", "URL"), directPath=pick("DirectPath", "directPath"),
                      mediaKey=pick("MediaKey", "mediaKey"),
                      fileEncSHA256=pick("FileEncSHA256", "fileEncSHA256"),
                      fileSHA256=pick("FileSHA256", "fileSHA256"),
                      fileLength=pick("FileLength", "fileLength") or len(data),
                      mediaKeyTimestamp=int(time.time()))
        if not fields["URL"] or not fields["mediaKey"]:
            raise RuntimeError("upload gave no link")
        ext = os.path.splitext(path)[1].lower()
        if video:
            secs, width, height = mp4_info(path)
            fields["mimetype"] = "video/3gpp" if ext == ".3gp" else "video/mp4"
            if secs:
                fields["seconds"] = secs
            if width and height:
                fields["width"], fields["height"] = width, height
            msg = Message(videoMessage=VideoMessage(**{k: v for k, v in fields.items() if v is not None}))
        else:
            mimes = {".mp3": "audio/mpeg", ".ogg": "audio/ogg; codecs=opus",
                     ".opus": "audio/ogg; codecs=opus", ".m4a": "audio/mp4", ".aac": "audio/aac"}
            fields["mimetype"] = mimes.get(ext, "audio/mpeg")
            msg = Message(audioMessage=AudioMessage(**{k: v for k, v in fields.items() if v is not None}))
        return self.client.send_message(jid, msg)

    def _send_document(self, jid, path):
        c = self.client
        name = os.path.basename(path)
        mime = mimetypes.guess_type(path)[0] or "application/octet-stream"
        try:
            return c.send_document(jid, path, filename=name, mimetype=mime)
        except TypeError:
            with open(path, "rb") as f:
                return c.send_document(jid, f.read(), filename=name, mimetype=mime)

    def _reconnect(self):
        """WhatsApp sometimes drops the link; it normally comes back by itself."""
        self.log("WhatsApp connection dropped - reconnecting...", "warn")
        for _ in range(40):                         # up to ~20 s of automatic reconnect
            if self.alive():
                self.log("Reconnected.", "success")
                return True
            time.sleep(0.5)
        self.quit()                                  # start fresh (login is saved)
        return self.connect()

    def _show_typing(self, jid, text):
        """Shows "typing…" in the contact's chat for 1–3 s, a bit longer for long
        messages, like a person writing it. Never stops the message from going."""
        if not (self.typing and text):
            return
        try:
            from neonize.utils.enum import ChatPresence, ChatPresenceMedia, Presence
        except Exception:
            return
        c = self.client
        if not self._online:                     # "typing…" only shows while online
            try:
                c.send_presence(Presence.AVAILABLE)
                self._online = True
            except Exception:
                return
        try:
            c.send_chat_presence(jid, ChatPresence.CHAT_PRESENCE_COMPOSING,
                                 ChatPresenceMedia.CHAT_PRESENCE_MEDIA_TEXT)
        except Exception:
            return
        if self.on_typing:
            self.on_typing(True)
        time.sleep(random.uniform(1.0, 3.0) + min(len(text) / 60.0, 3.0))
        try:
            c.send_chat_presence(jid, ChatPresence.CHAT_PRESENCE_PAUSED,
                                 ChatPresenceMedia.CHAT_PRESENCE_MEDIA_TEXT)
        except Exception:
            pass
        if self.on_typing:
            self.on_typing(False)

    def go_offline(self):
        """After a run: show offline again, so your phone keeps getting notifications."""
        if not self._online or not self.client:
            self._online = False
            return
        try:
            from neonize.utils.enum import Presence
            self.client.send_presence(Presence.UNAVAILABLE)
        except Exception:
            pass
        self._online = False

    def send(self, number, message, attachments=()):
        if not self.alive() and not self._reconnect():
            return False, "WhatsApp is not connected"
        jid = self._jid(number)
        if jid is None:
            return False, "number is not on WhatsApp"
        if message:
            self._show_typing(jid, message)
            try:
                self.client.send_message(jid, message)
            except Exception as e:
                return False, "could not send text: " + (str(e).splitlines() or ["error"])[0]
        for path in attachments or ():
            try:
                self._send_file(jid, path)
            except Exception as e:
                why = (str(e).splitlines() or ["error"])[0]
                return False, (("text sent, but " if message else "")
                               + f"could not send {os.path.basename(path)}: {why}")
        return True, "sent"

    # ------------------------------------------------------------ shutdown
    def quit(self, timeout=4):
        self._online = False
        client, self.client = self.client, None
        if not client:
            return

        def _d():
            try:
                client.disconnect()
            except Exception:
                pass
        t = threading.Thread(target=_d, daemon=True)
        t.start()
        t.join(timeout)

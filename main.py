import base64
import ctypes
from ctypes import wintypes
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import os
import random
import re
import secrets
import shlex
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox
import urllib.parse

import customtkinter as ctk
import requests
import websocket

try:
    import winreg
except ImportError:
    winreg = None

try:
    import psutil
except ImportError:
    psutil = None

try:
    import win32con
    import win32gui
    import win32process
except ImportError:
    win32con = None
    win32gui = None
    win32process = None

try:
    from PIL import Image, ImageDraw, ImageGrab
except ImportError:
    Image = None
    ImageDraw = None
    ImageGrab = None

try:
    import pystray
except ImportError:
    pystray = None


# ==================== ĐƯỜNG DẪN & HẰNG SỐ ====================
if getattr(sys, "frozen", False):
    APP_DIR = os.path.dirname(sys.executable)
else:
    APP_DIR = os.path.dirname(os.path.abspath(__file__))

ACCOUNTS_FILE = os.path.join(APP_DIR, "accounts.dat")
SECRETS_FILE = os.path.join(APP_DIR, "secrets.dat")
SETTINGS_FILE = os.path.join(APP_DIR, "settings.json")
RECENT_GAMES_FILE = os.path.join(APP_DIR, "recent_games.json")

APP_NAME = "SafeRBX Manager"
INSTANCE_GUARD_MUTEX = "Local\\SafeRBXManager_InstanceGuard_v1"
USER_AGENT = "Roblox/WinInet"
MAX_HEARTBEAT_BYTES = 2 * 1024 * 1024  # 2 MB
MAX_API_BODY_BYTES = 64 * 1024         # 64 KB
MAX_STATUS_LEN = 160
ALLOWED_DISCORD_HOSTS = {
    "discord.com",
    "discordapp.com",
    "canary.discord.com",
    "ptb.discord.com",
}
ALLOWED_LOOPBACK_HOSTS = {"127.0.0.1", "localhost"}
JOB_UUID_RE = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
)

DEFAULT_SETTINGS = {
    "auto_rejoin_enabled": True,
    "rejoin_delay_seconds": 12,
    "rejoin_max_attempts": 0,
    "rejoin_any_server": False,
    "rejoin_cooldown_seconds": 60,
    "check_interval_seconds": 15,
    "detect_crash": True,
    "detect_disconnect": True,
    "detect_kick": True,
    "heartbeat_timeout": 60,
    "heartbeat_max_retries": 2,
    "notify_on_rejoin": True,
    "notify_on_fail": True,
    "cookie_check_interval": 300,
    "launch_on_startup": False,
    "minimize_to_tray": False,
    "theme": "dark",
    "window_title_enabled": True,
    "window_title_template": "Roblox - {username}",
    "window_title_pid_wait": 25,
    "window_title_refresh_seconds": 120,
    "window_title_aggressive_detection": True,
    "multi_roblox_enabled": True,
    "multi_roblox_mutex_name": "ROBLOX_singletonMutex",
    "multi_roblox_hold_singleton_event": False,  # Bật thêm CreateEventW nếu bản Roblox trên máy yêu cầu
    "webhook_enabled": False,
    "webhook_url": "",
    "webhook_interval_seconds": 300,
    "webhook_include_screenshot": False,
    "webhook_fullscreen_fallback": False,
    "webhook_include_process_details": True,
    "webhook_include_accounts": True,
    "webhook_send_on_join": False,
    "webhook_send_on_rejoin": True,
    "webhook_send_on_kill": True,
    "webhook_mention": "",
    "join_all_delay": 10,
    "script_folder": "",
    "autoexec_enabled": False,
    "autoexec_path": "",
    "autoexec_args": "",
    "autoexec_delay": 5,
    "web_api_enabled": False,
    "web_api_host": "127.0.0.1",
    "web_api_port": 7963,
    "web_api_key": "",
    "fps_unlocker_enabled": False,
    "fps_unlocker_target": 240,
    "instance_guard_enabled": True,
    "track_recent_games": True,
    "shuffle_jobid_on_join": False,
    "shuffle_min_players": 1,
    "launch_queue_settle_seconds": 5,
    "launch_queue_max_wait_seconds": 600,
}

SECRET_SETTING_KEYS = ("webhook_url", "web_api_key")


# ==================== 1. WINDOWS DPAPI, WIN32 & GHI NGUYÊN TỬ ====================
class DATA_BLOB(ctypes.Structure):
    _fields_ = [
        ("cbData", wintypes.DWORD),
        ("pbData", ctypes.POINTER(ctypes.c_char)),
    ]


_IS_WINDOWS = sys.platform == "win32"
ERROR_ALREADY_EXISTS = 183
WM_SETTEXT = 0x000C
SMTO_ABORTIFHUNG = 0x0002

if _IS_WINDOWS:
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    user32 = ctypes.WinDLL("user32", use_last_error=True)

    crypt32.CryptProtectData.argtypes = [
        ctypes.POINTER(DATA_BLOB), wintypes.LPCWSTR, ctypes.POINTER(DATA_BLOB),
        wintypes.LPVOID, wintypes.LPVOID, wintypes.DWORD, ctypes.POINTER(DATA_BLOB),
    ]
    crypt32.CryptProtectData.restype = wintypes.BOOL

    crypt32.CryptUnprotectData.argtypes = [
        ctypes.POINTER(DATA_BLOB), ctypes.POINTER(wintypes.LPWSTR), ctypes.POINTER(DATA_BLOB),
        wintypes.LPVOID, wintypes.LPVOID, wintypes.DWORD, ctypes.POINTER(DATA_BLOB),
    ]
    crypt32.CryptUnprotectData.restype = wintypes.BOOL

    kernel32.LocalFree.argtypes = [wintypes.HLOCAL]
    kernel32.LocalFree.restype = wintypes.HLOCAL

    kernel32.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
    kernel32.CreateMutexW.restype = wintypes.HANDLE

    kernel32.CreateEventW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR]
    kernel32.CreateEventW.restype = wintypes.HANDLE

    kernel32.ReleaseMutex.argtypes = [wintypes.HANDLE]
    kernel32.ReleaseMutex.restype = wintypes.BOOL

    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL

    # Dùng c_size_t / c_ssize_t thay cho ULONG_PTR để tương thích mọi bản Python Windows 32/64-bit
    user32.SendMessageTimeoutW.argtypes = [
        wintypes.HWND, wintypes.UINT, ctypes.c_size_t, wintypes.LPCWSTR,
        wintypes.UINT, wintypes.UINT, ctypes.POINTER(ctypes.c_size_t),
    ]
    user32.SendMessageTimeoutW.restype = ctypes.c_ssize_t


def dpapi_encrypt(raw_data: bytes) -> bytes:
    if not _IS_WINDOWS:
        raise RuntimeError("Windows DPAPI chỉ hoạt động trên Windows.")
    buf = ctypes.create_string_buffer(raw_data, len(raw_data))
    blob_in = DATA_BLOB(len(raw_data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    blob_out = DATA_BLOB()
    if not crypt32.CryptProtectData(
        ctypes.byref(blob_in), APP_NAME, None, None, None, 0, ctypes.byref(blob_out)
    ):
        raise RuntimeError("Không thể mã hóa dữ liệu bằng Windows DPAPI.")
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        kernel32.LocalFree(blob_out.pbData)


def dpapi_decrypt(encrypted_data: bytes) -> bytes:
    if not _IS_WINDOWS:
        raise RuntimeError("Windows DPAPI chỉ hoạt động trên Windows.")
    buf = ctypes.create_string_buffer(encrypted_data, len(encrypted_data))
    blob_in = DATA_BLOB(len(encrypted_data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    blob_out = DATA_BLOB()
    if not crypt32.CryptUnprotectData(
        ctypes.byref(blob_in), None, None, None, None, 0, ctypes.byref(blob_out)
    ):
        raise RuntimeError("Không thể giải mã tệp bảo mật (có thể thuộc máy/user khác).")
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        kernel32.LocalFree(blob_out.pbData)


def atomic_write_bytes(path: str, data: bytes) -> None:
    tmp_path = f"{path}.{os.getpid()}.{random.randint(1000, 9999)}.tmp"
    try:
        with open(tmp_path, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, path)
    finally:
        if os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass


def atomic_write_json(path: str, payload: dict | list) -> None:
    raw = json.dumps(payload, indent=2, ensure_ascii=False).encode("utf-8")
    atomic_write_bytes(path, raw)


def save_dpapi_json(path: str, payload: dict | list) -> None:
    raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    encrypted = base64.b64encode(dpapi_encrypt(raw))
    atomic_write_bytes(path, encrypted)


def load_dpapi_json(path: str, fallback: dict | list):
    if not os.path.exists(path):
        return fallback
    try:
        with open(path, "rb") as f:
            encrypted = base64.b64decode(f.read())
        return json.loads(dpapi_decrypt(encrypted).decode("utf-8"))
    except Exception:
        return fallback


# ==================== 2. TIỆN ÍCH LỌC & XÁC THỰC BẢO MẬT ====================
def sanitize_text(value: object, max_len: int = MAX_STATUS_LEN) -> str:
    if not isinstance(value, str):
        return ""
    cleaned = re.sub(r"[\x00-\x1f\x7f]", " ", value).strip()
    return cleaned[:max_len]


def sanitize_digits(value: object) -> str:
    s = str(value or "").strip()
    return s if s.isdigit() else ""


def sanitize_job_id(value: object) -> str:
    s = sanitize_text(value, 80)
    if not s:
        return ""
    return s if JOB_UUID_RE.match(s) else ""


def redact_sensitive(text: str) -> str:
    if not text:
        return ""
    text = re.sub(r"_\|WARNING:[^\"'\s,;]+", "[REDACTED_COOKIE]", text)
    text = re.sub(r"(gameinfo:)[^\s+]+", r"\1[REDACTED_TICKET]", text, flags=re.IGNORECASE)
    text = re.sub(r"(api/webhooks/\d+/)[^\s/?#\"']+", r"\1[REDACTED_TOKEN]", text, flags=re.IGNORECASE)
    text = re.sub(r"(X-API-Key['\"]?\s*[:=]\s*['\"]?)[^\s,'\"]+", r"\1[REDACTED_KEY]", text, flags=re.IGNORECASE)
    return text


def is_valid_discord_webhook(url: str) -> bool:
    url = (url or "").strip()
    if not url:
        return False
    try:
        parsed = urllib.parse.urlparse(url)
        return (
            parsed.scheme == "https"
            and (parsed.hostname or "").lower() in ALLOWED_DISCORD_HOSTS
            and parsed.path.startswith("/api/webhooks/")
            and len(parsed.path.split("/")) >= 5
            and not parsed.username
            and not parsed.password
        )
    except Exception:
        return False


def is_loopback_host(host: str) -> bool:
    return (host or "").strip().lower() in ALLOWED_LOOPBACK_HOSTS


def sanitize_mention(mention: str) -> str:
    mention = (mention or "").strip()
    if mention in ("@here", "@everyone"):
        return mention
    if re.fullmatch(r"<@!?\d{15,22}>", mention) or re.fullmatch(r"<@&\d{15,22}>", mention):
        return mention
    return ""


def clamp_int(value: object, minimum: int, maximum: int, default: int) -> int:
    try:
        n = int(value)
        return max(minimum, min(maximum, n))
    except Exception:
        return default


# ==================== 3. QUẢN LÝ CÀI ĐẶT, SECRETS & ACCOUNTS ====================
def load_secrets() -> dict:
    data = load_dpapi_json(SECRETS_FILE, {})
    if not isinstance(data, dict):
        data = {}
    return {
        "webhook_url": str(data.get("webhook_url", "")).strip(),
        "web_api_key": str(data.get("web_api_key", "")).strip(),
    }


def save_secrets(sec: dict) -> None:
    save_dpapi_json(
        SECRETS_FILE,
        {
            "webhook_url": str(sec.get("webhook_url", "")).strip(),
            "web_api_key": str(sec.get("web_api_key", "")).strip(),
        },
    )


def load_settings_and_secrets() -> tuple[dict, dict]:
    settings = dict(DEFAULT_SETTINGS)
    sec = load_secrets()
    migrated = False

    if os.path.exists(SETTINGS_FILE):
        try:
            with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            if isinstance(loaded, dict):
                for key, val in loaded.items():
                    if key in SECRET_SETTING_KEYS:
                        val_str = str(val or "").strip()
                        if val_str:
                            sec[key] = val_str
                            migrated = True
                        settings[key] = ""
                    elif key in DEFAULT_SETTINGS:
                        settings[key] = val
        except Exception:
            pass

    if not is_loopback_host(str(settings.get("web_api_host", "127.0.0.1"))):
        settings["web_api_host"] = "127.0.0.1"

    if settings.get("web_api_enabled") and not sec.get("web_api_key"):
        sec["web_api_key"] = secrets.token_urlsafe(32)
        migrated = True

    if migrated or not os.path.exists(SETTINGS_FILE):
        save_secrets(sec)
        save_settings(settings)

    return settings, sec


def save_settings(settings: dict) -> None:
    clean = dict(DEFAULT_SETTINGS)
    for k in DEFAULT_SETTINGS:
        if k in SECRET_SETTING_KEYS:
            clean[k] = ""
        elif k in settings:
            clean[k] = settings[k]
    if not is_loopback_host(str(clean.get("web_api_host", "127.0.0.1"))):
        clean["web_api_host"] = "127.0.0.1"
    atomic_write_json(SETTINGS_FILE, clean)


def load_accounts() -> list[dict]:
    data = load_dpapi_json(ACCOUNTS_FILE, [])
    if not isinstance(data, list):
        return []
    result = []
    for item in data:
        if isinstance(item, dict) and item.get("id") and item.get("cookie"):
            item.setdefault("auto_rejoin", True)
            item.setdefault("place_id", "")
            item.setdefault("job_id", "")
            result.append(item)
    return result


def save_accounts(accounts: list[dict]) -> None:
    save_dpapi_json(ACCOUNTS_FILE, accounts)


def load_recent_games() -> list[dict]:
    if not os.path.exists(RECENT_GAMES_FILE):
        return []
    try:
        with open(RECENT_GAMES_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, list):
            return []
        valid = []
        for g in data[:15]:
            if isinstance(g, dict) and sanitize_digits(g.get("place_id")):
                valid.append({
                    "place_id": sanitize_digits(g.get("place_id")),
                    "job_id": sanitize_job_id(g.get("job_id", "")),
                    "label": sanitize_text(g.get("label", ""), 60),
                })
        return valid
    except Exception:
        return []


def save_recent_games(games: list[dict]) -> None:
    atomic_write_json(RECENT_GAMES_FILE, games[:15])


# ==================== 4. MUTEX & EVENT: INSTANCE GUARD & MULTI-INSTANCE ====================
class InstanceGuard:
    def __init__(self, mutex_name: str = INSTANCE_GUARD_MUTEX):
        self.mutex_name = mutex_name
        self._handle = None

    def acquire(self) -> bool:
        if not _IS_WINDOWS:
            return True
        ctypes.set_last_error(0)
        handle = kernel32.CreateMutexW(None, False, self.mutex_name)
        last_err = ctypes.get_last_error()
        if not handle:
            return True
        if last_err == ERROR_ALREADY_EXISTS:
            kernel32.CloseHandle(handle)
            return False
        self._handle = handle
        return True

    def release(self) -> None:
        if _IS_WINDOWS and self._handle:
            kernel32.CloseHandle(self._handle)
            self._handle = None


class MultiInstanceManager:
    """
    Giữ các khóa Singleton trên 1 luồng daemon cố định để quyền sở hữu Mutex
    không bị Windows đánh dấu Abandoned khi luồng gọi tạm thời kết thúc.
    Quan trọng:
      - ROBLOX_singletonMutex  -> CreateMutexW
      - ROBLOX_singletonEvent  -> CreateEventW (KHÔNG dùng CreateMutexW!)
    """

    def __init__(self):
        self._thread: threading.Thread | None = None
        self._stop_event = threading.Event()
        self._ready_event = threading.Event()
        self._lock = threading.Lock()
        self.enabled: bool = False
        self.mutex_name: str = "ROBLOX_singletonMutex"
        self.hold_event: bool = False
        self.last_error: str = ""
        self.already_existed: list[str] = []

    def enable(
        self,
        mutex_name: str = "ROBLOX_singletonMutex",
        hold_event: bool = False,
    ) -> tuple[bool, str]:
        mutex_name = sanitize_text(mutex_name, 80) or "ROBLOX_singletonMutex"
        hold_event = bool(hold_event)

        with self._lock:
            if (
                self.enabled
                and self._thread is not None
                and self._thread.is_alive()
                and self.mutex_name == mutex_name
                and self.hold_event == hold_event
            ):
                mode_txt = "Mutex + Event" if hold_event else "Mutex"
                return True, f"Đang giữ khóa ({mode_txt}: {mutex_name})."

        self.disable()
        if not _IS_WINDOWS:
            return False, "Multi-Roblox chỉ hỗ trợ trên Windows."

        with self._lock:
            stop_evt = threading.Event()
            ready_evt = threading.Event()
            self._stop_event = stop_evt
            self._ready_event = ready_evt
            self.mutex_name = mutex_name
            self.hold_event = hold_event
            self.last_error = ""
            self.already_existed = []

            t = threading.Thread(
                target=self._owner_loop,
                args=(mutex_name, hold_event, stop_evt, ready_evt),
                daemon=True,
                name="SafeRBX-SingletonOwner",
            )
            self._thread = t
            t.start()

        ready_evt.wait(timeout=3.0)
        with self._lock:
            if self.already_existed:
                names = ", ".join(self.already_existed)
                return False, (
                    f"Khóa [{names}] đang bị tiến trình khác (thường là Roblox đang mở sẵn) chiếm giữ. "
                    "Hãy bấm 'Đóng hết RBX' rồi bật lại Multi-Roblox."
                )
            if not self.enabled:
                return False, self.last_error or "Không thể tạo khóa Multi-Roblox."
            mode_txt = "Mutex + Event" if self.hold_event else "Mutex"
            return True, f"Đã bật Multi-Roblox ({mode_txt}: {self.mutex_name})."

    def _owner_loop(
        self,
        mutex_name: str,
        hold_event: bool,
        stop_evt: threading.Event,
        ready_evt: threading.Event,
    ) -> None:
        handles: list[tuple[str, int, bool]] = []  # (kind, handle, owned)
        existed: list[str] = []
        cur = threading.current_thread()
        try:
            ctypes.set_last_error(0)
            m_handle = kernel32.CreateMutexW(None, True, mutex_name)
            m_err = ctypes.get_last_error()
            if not m_handle:
                with self._lock:
                    self.last_error = f"CreateMutexW({mutex_name}) lỗi mã {m_err}."
                    self.enabled = False
                return
            m_owned = m_err != ERROR_ALREADY_EXISTS
            handles.append(("mutex", m_handle, m_owned))
            if not m_owned:
                existed.append(mutex_name)

            if hold_event:
                ctypes.set_last_error(0)
                # Manual-reset = True, InitialState = False; đúng kiểu Kernel Event
                e_handle = kernel32.CreateEventW(None, True, False, "ROBLOX_singletonEvent")
                e_err = ctypes.get_last_error()
                if not e_handle:
                    with self._lock:
                        self.last_error = f"CreateEventW(ROBLOX_singletonEvent) lỗi mã {e_err}."
                        self.enabled = False
                    return
                e_owned = e_err != ERROR_ALREADY_EXISTS
                handles.append(("event", e_handle, e_owned))
                if not e_owned:
                    existed.append("ROBLOX_singletonEvent")

            with self._lock:
                self.already_existed = list(existed)
                self.enabled = len(existed) == 0

            ready_evt.set()
            if existed:
                return
            stop_evt.wait()
        finally:
            for kind, h, owned in handles:
                try:
                    if kind == "mutex" and owned:
                        kernel32.ReleaseMutex(h)
                except Exception:
                    pass
                try:
                    kernel32.CloseHandle(h)
                except Exception:
                    pass
            if not ready_evt.is_set():
                ready_evt.set()
            with self._lock:
                if self._thread is None or self._thread is cur:
                    self.enabled = False

    def disable(self) -> None:
        with self._lock:
            t = self._thread
            evt = self._stop_event
            self._thread = None
        if t is not None and t.is_alive():
            evt.set()
            t.join(timeout=2.0)
        with self._lock:
            self.enabled = False
            self.already_existed = []


# ==================== 5. ROBLOX API, LAUNCH & ĐĂNG NHẬP TỰ ĐỘNG ====================
def normalize_cookie(raw_cookie: str) -> str:
    cookie = (raw_cookie or "").strip()
    if cookie.startswith(".ROBLOSECURITY="):
        cookie = cookie[len(".ROBLOSECURITY="):].strip()
    if cookie.endswith(";"):
        cookie = cookie[:-1].strip()
    return cookie


def validate_cookie(cookie: str) -> dict:
    cookie = normalize_cookie(cookie)
    if len(cookie) < 40:
        raise ValueError("Cookie không đúng định dạng hoặc quá ngắn.")
    headers = {"Cookie": f".ROBLOSECURITY={cookie}"}
    resp = requests.get(
        "https://users.roblox.com/v1/users/authenticated",
        headers=headers,
        timeout=12,
    )
    if resp.status_code != 200:
        raise ValueError(f"Cookie không hợp lệ hoặc đã hết hạn (HTTP {resp.status_code}).")
    data = resp.json()
    return {
        "id": int(data["id"]),
        "name": str(data["name"]),
        "displayName": str(data.get("displayName", data["name"])),
        "cookie": cookie,
    }


def get_auth_ticket(cookie: str) -> str:
    url = "https://auth.roblox.com/v1/authentication-ticket"
    headers = {
        "Cookie": f".ROBLOSECURITY={cookie}",
        "Referer": "https://www.roblox.com/",
        "User-Agent": USER_AGENT,
        "Content-Type": "application/json",
    }
    first_resp = requests.post(url, headers=headers, json={}, timeout=12)
    csrf_token = first_resp.headers.get("x-csrf-token")
    if not csrf_token:
        raise RuntimeError(
            f"Không lấy được X-CSRF-TOKEN (HTTP {first_resp.status_code}). Cookie có thể đã hết hạn."
        )

    headers["X-CSRF-TOKEN"] = csrf_token
    second_resp = requests.post(url, headers=headers, json={}, timeout=12)
    ticket = second_resp.headers.get("rbx-authentication-ticket")
    if not ticket:
        raise RuntimeError(f"Lấy Authentication Ticket thất bại (HTTP {second_resp.status_code}).")
    return ticket


def fetch_shuffled_job_id(place_id: str, min_players: int = 1) -> str:
    place_id = sanitize_digits(place_id)
    if not place_id:
        return ""
    min_players = max(0, int(min_players))
    url = f"https://games.roblox.com/v1/games/{place_id}/servers/Public?sortOrder=Asc&limit=100"
    resp = requests.get(url, timeout=10)
    if resp.status_code != 200:
        return ""
    servers = resp.json().get("data", [])
    candidates = [
        s.get("id", "")
        for s in servers
        if isinstance(s, dict)
        and sanitize_job_id(s.get("id", ""))
        and int(s.get("playing", 0)) >= min_players
        and int(s.get("playing", 0)) < int(s.get("maxPlayers", 0))
    ]
    return random.choice(candidates) if candidates else ""


def build_launch_uri(ticket: str, place_id: str, job_id: str, browser_tracker_id: int) -> str:
    launch_time = int(time.time() * 1000)
    place_id = sanitize_digits(place_id)
    job_id = sanitize_job_id(job_id)

    if place_id:
        if job_id:
            launcher_url = (
                f"https://assetgame.roblox.com/game/PlaceLauncher.ashx?"
                f"request=RequestGameJob&browserTrackerId={browser_tracker_id}"
                f"&placeId={place_id}&gameId={urllib.parse.quote(job_id, safe='')}"
                f"&isPlayTogetherGame=false"
            )
        else:
            launcher_url = (
                f"https://assetgame.roblox.com/game/PlaceLauncher.ashx?"
                f"request=RequestGame&browserTrackerId={browser_tracker_id}"
                f"&placeId={place_id}&isPlayTogetherGame=false"
            )
        encoded = urllib.parse.quote(launcher_url, safe="")
        return (
            f"roblox-player:1+launchmode:play+gameinfo:{ticket}"
            f"+launchtime:{launch_time}"
            f"+placelauncherurl:{encoded}"
            f"+browsertrackerid:{browser_tracker_id}"
            f"+robloxLocale:en_us+gameLocale:en_us+LaunchExp:InApp"
        )
    return (
        f"roblox-player:1+launchmode:app+gameinfo:{ticket}"
        f"+launchtime:{launch_time}"
        f"+browsertrackerid:{browser_tracker_id}"
        f"+robloxLocale:en_us+gameLocale:en_us+LaunchExp:InApp"
    )


def launch_roblox(cookie: str, place_id: str = "", job_id: str = "") -> int:
    ticket = get_auth_ticket(cookie)
    browser_tracker_id = random.randint(10000000000, 99999999999)
    uri = build_launch_uri(ticket, place_id, job_id, browser_tracker_id)
    if _IS_WINDOWS:
        os.startfile(uri)
    else:
        raise RuntimeError("Chỉ hỗ trợ khởi chạy Roblox trên Windows.")
    return browser_tracker_id


def find_browser_exe() -> str | None:
    candidates = [
        os.path.expandvars(r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"),
        os.path.expandvars(r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"),
        os.path.expandvars(r"%LocalAppData%\Microsoft\Edge\Application\msedge.exe"),
        os.path.expandvars(r"%ProgramFiles%\Google\Chrome\Application\chrome.exe"),
        os.path.expandvars(r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"),
        os.path.expandvars(r"%LocalAppData%\Google\Chrome\Application\chrome.exe"),
    ]
    for path in candidates:
        if os.path.isfile(path):
            return path
    return None


def get_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def browser_login_for_cookie() -> dict:
    browser_exe = find_browser_exe()
    if not browser_exe:
        raise RuntimeError("Không tìm thấy Microsoft Edge hoặc Google Chrome trên máy.")

    port = get_free_port()
    temp_dir = tempfile.mkdtemp(prefix="saferbx_login_")
    proc = None
    ws = None
    try:
        proc = subprocess.Popen(
            [
                browser_exe,
                f"--remote-debugging-port={port}",
                "--remote-debugging-address=127.0.0.1",
                f"--user-data-dir={temp_dir}",
                "--no-first-run",
                "--no-default-browser-check",
                "--disable-extensions",
                "--window-size=520,700",
                "--app=https://www.roblox.com/login",
            ],
            shell=False,
        )

        ws_url = None
        for _ in range(30):
            try:
                r = requests.get(f"http://127.0.0.1:{port}/json/version", timeout=1)
                if r.status_code == 200:
                    ws_url = r.json().get("webSocketDebuggerUrl")
                    if ws_url:
                        break
            except Exception:
                pass
            time.sleep(0.5)

        if not ws_url:
            raise RuntimeError("Không thể kết nối tới cửa sổ đăng nhập.")

        ws = websocket.create_connection(ws_url, timeout=5, suppress_origin=True)
        req_id = 1
        deadline = time.time() + 300

        while time.time() < deadline:
            try:
                ws.send(json.dumps({"id": req_id, "method": "Storage.getCookies", "params": {}}))
                while True:
                    msg = json.loads(ws.recv())
                    if msg.get("id") == req_id:
                        break
                req_id += 1
            except Exception:
                raise RuntimeError("Cửa sổ đăng nhập đã bị đóng trước khi hoàn tất.")

            for c in msg.get("result", {}).get("cookies", []):
                if c.get("name") == ".ROBLOSECURITY" and "roblox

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
    import win32gui
    import win32process
except ImportError:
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


# ==================== DUONG DAN & HANG SO ====================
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
MAX_HEARTBEAT_BYTES = 2 * 1024 * 1024
MAX_API_BODY_BYTES = 64 * 1024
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

HEARTBEAT_LUA_CONTENT = r"""--[[
  heartbeat.lua - Cap nhat trang thai moi giay cho SafeRBX Manager
  Dat tep nay vao: <thu muc executor>/autoexec/heartbeat.lua
]]

if not game:IsLoaded() then
    game.Loaded:Wait()
end

local HttpService = game:GetService("HttpService")
local Players = game:GetService("Players")
local lp = Players.LocalPlayer or Players.PlayerAdded:Wait()

local FILE_NAME = "heartbeat.json"
local currentStatus = ""

local function sanitize(text)
    if type(text) ~= "string" then
        return ""
    end
    local cleaned = text:gsub("[%c]", " ")
    if #cleaned > 160 then
        cleaned = cleaned:sub(1, 160)
    end
    return cleaned
end

getgenv().SafeRBXSetStatus = function(text)
    if text == nil then
        currentStatus = ""
    else
        currentStatus = sanitize(tostring(text))
    end
end

local function writeHeartbeat(isAlive)
    if type(writefile) ~= "function" then
        return
    end
    local data = { accounts = {} }
    if type(readfile) == "function" then
        local ok, raw = pcall(readfile, FILE_NAME)
        if ok and type(raw) == "string" and #raw > 0 and #raw < 1048576 then
            local dok, decoded = pcall(function()
                return HttpService:JSONDecode(raw)
            end)
            if dok and type(decoded) == "table" and type(decoded.accounts) == "table" then
                data = decoded
            end
        end
    end

    data.accounts[lp.Name] = {
        ts = os.time(),
        place = tostring(game.PlaceId),
        job = tostring(game.JobId),
        alive = isAlive,
        status = currentStatus,
    }

    pcall(function()
        writefile(FILE_NAME, HttpService:JSONEncode(data))
    end)
end

Players.PlayerRemoving:Connect(function(plr)
    if plr == lp then
        writeHeartbeat(false)
    end
end)

while true do
    writeHeartbeat(true)
    task.wait(1)
end
"""

STATUS_EXAMPLE_LUA_CONTENT = r"""local timeout = 10
local elapsed = 0
while type(getgenv().SafeRBXSetStatus) ~= "function" and elapsed < timeout do
    task.wait(0.5)
    elapsed = elapsed + 0.5
end

if type(getgenv().SafeRBXSetStatus) ~= "function" then
    warn("[Status] SafeRBXSetStatus chua san sang - hay chay heartbeat.lua truoc!")
    return
end

local SafeRBXSetStatus = getgenv().SafeRBXSetStatus
local lp = game:GetService("Players").LocalPlayer

SafeRBXSetStatus("Dang tai game...")
task.wait(3)
SafeRBXSetStatus("Dang choi")

local coins = 0
while task.wait(5) do
    coins = coins + math.random(10, 50)
    SafeRBXSetStatus(string.format("Coins: %d | Player: %s", coins, lp.Name))
end
"""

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
    "multi_roblox_hold_singleton_event": False,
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


# ==================== 1. WINDOWS DPAPI, WIN32 & GHI NGUYEN TU ====================
class DATA_BLOB(ctypes.Structure):
    _fields_ = [
        ("cbData", wintypes.DWORD),
        ("pbData", ctypes.POINTER(ctypes.c_char)),
    ]


_IS_WINDOWS = sys.platform == "win32"
ERROR_ACCESS_DENIED = 5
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
        if blob_out.pbData:
            kernel32.LocalFree(ctypes.cast(blob_out.pbData, wintypes.HLOCAL))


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
        if blob_out.pbData:
            kernel32.LocalFree(ctypes.cast(blob_out.pbData, wintypes.HLOCAL))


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


# ==================== 2. TIEN ICH LOC & XAC THUC ====================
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


# ==================== 3. CAI DAT, SECRETS & ACCOUNTS ====================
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


# ==================== 4. INSTANCE GUARD & MULTI-INSTANCE ====================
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
        handles: list[tuple[str, int, bool]] = []
        existed: list[str] = []
        cur = threading.current_thread()
        try:
            ctypes.set_last_error(0)
            m_handle = kernel32.CreateMutexW(None, True, mutex_name)
            m_err = ctypes.get_last_error()
            if not m_handle:
                with self._lock:
                    if m_err == ERROR_ACCESS_DENIED:
                        self.last_error = "Bị từ chối quyền tạo Mutex (có thể Roblox đang chạy bằng quyền Admin)."
                    else:
                        self.last_error = f"CreateMutexW({mutex_name}) lỗi mã {m_err}."
                    self.enabled = False
                return
            m_owned = m_err != ERROR_ALREADY_EXISTS
            handles.append(("mutex", m_handle, m_owned))
            if not m_owned:
                existed.append(mutex_name)

            if hold_event:
                ctypes.set_last_error(0)
                e_handle = kernel32.CreateEventW(None, True, False, "ROBLOX_singletonEvent")
                e_err = ctypes.get_last_error()
                if not e_handle:
                    with self._lock:
                        if e_err == ERROR_ACCESS_DENIED:
                            self.last_error = "Bị từ chối quyền tạo ROBLOX_singletonEvent (kiểm tra quyền Admin)."
                        else:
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


# ==================== 5. ROBLOX API, LAUNCH & AUTO-LOGIN ====================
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


def _cdp_call(ws, req_id: int, method: str, params: dict | None = None) -> dict:
    ws.send(json.dumps({"id": req_id, "method": method, "params": params or {}}))
    while True:
        msg = json.loads(ws.recv())
        if msg.get("id") == req_id:
            return msg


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
        use_page_fallback = False
        deadline = time.time() + 300

        while time.time() < deadline:
            if proc.poll() is not None:
                raise RuntimeError("Cửa sổ đăng nhập đã bị đóng trước khi hoàn tất.")

            cookies = []
            if not use_page_fallback:
                try:
                    msg = _cdp_call(ws, req_id, "Storage.getCookies")
                    req_id += 1
                    if "error" in msg:
                        use_page_fallback = True
                    else:
                        cookies = msg.get("result", {}).get("cookies", [])
                except Exception:
                    if proc.poll() is not None:
                        raise RuntimeError("Cửa sổ đăng nhập đã bị đóng trước khi hoàn tất.")
                    use_page_fallback = True

            if use_page_fallback:
                try:
                    targets = requests.get(f"http://127.0.0.1:{port}/json/list", timeout=1).json()
                    page_ws_url = next(
                        (
                            t.get("webSocketDebuggerUrl")
                            for t in targets
                            if t.get("type") == "page" and t.get("webSocketDebuggerUrl")
                        ),
                        None,
                    )
                    if page_ws_url:
                        pws = websocket.create_connection(page_ws_url, timeout=3, suppress_origin=True)
                        try:
                            pmsg = _cdp_call(pws, req_id, "Network.getAllCookies")
                            req_id += 1
                            cookies = pmsg.get("result", {}).get("cookies", [])
                        finally:
                            pws.close()
                except Exception:
                    pass

            for c in cookies:
                if c.get("name") == ".ROBLOSECURITY" and "roblox.com" in c.get("domain", ""):
                    value = c.get("value", "")
                    if len(value) > 50:
                        try:
                            return validate_cookie(value)
                        except Exception:
                            pass
            time.sleep(1.2)

        raise RuntimeError("Hết thời gian chờ đăng nhập (5 phút).")
    finally:
        if ws is not None:
            try:
                ws.send(json.dumps({"id": 99999, "method": "Browser.close"}))
            except Exception:
                pass
            try:
                ws.close()
            except Exception:
                pass
        if proc is not None and proc.poll() is None:
            try:
                proc.terminate()
                proc.wait(timeout=2)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
        time.sleep(0.4)
        shutil.rmtree(temp_dir, ignore_errors=True)


# ==================== 6. TIEN ICH WINDOWS ====================
def set_launch_on_startup(enabled: bool) -> tuple[bool, str]:
    if not _IS_WINDOWS or winreg is None:
        return False, "Chỉ hỗ trợ trên Windows."
    key_path = r"Software\Microsoft\Windows\CurrentVersion\Run"
    cmd = (
        f'"{sys.executable}"'
        if getattr(sys, "frozen", False)
        else f'"{sys.executable}" "{os.path.abspath(__file__)}"'
    )
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_SET_VALUE) as key:
            if enabled:
                winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, cmd)
            else:
                try:
                    winreg.DeleteValue(key, APP_NAME)
                except FileNotFoundError:
                    pass
        return True, "Đã cập nhật khởi động cùng Windows."
    except Exception as e:
        return False, f"Không thể cập nhật Registry: {e}"


def apply_fps_unlocker(enabled: bool, target_fps: int) -> tuple[bool, str]:
    if not _IS_WINDOWS:
        return False, "Chỉ hỗ trợ trên Windows."
    versions_dir = os.path.expandvars(r"%LocalAppData%\Roblox\Versions")
    if not os.path.isdir(versions_dir):
        return False, "Chưa thấy thư mục Roblox Versions."

    target_fps = clamp_int(target_fps, 30, 1000, 240)
    updated = 0
    errors = 0
    try:
        entries = os.listdir(versions_dir)
    except OSError as e:
        return False, f"Không đọc được thư mục Roblox Versions: {e}"

    for entry in entries:
        folder = os.path.join(versions_dir, entry)
        exe_path = os.path.join(folder, "RobloxPlayerBeta.exe")
        if not os.path.isfile(exe_path):
            continue
        cs_dir = os.path.join(folder, "ClientSettings")
        cfg_path = os.path.join(cs_dir, "ClientAppSettings.json")
        try:
            data = {}
            if os.path.isfile(cfg_path):
                with open(cfg_path, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                if isinstance(loaded, dict):
                    data = loaded
            if enabled:
                os.makedirs(cs_dir, exist_ok=True)
                data["DFIntTaskSchedulerTargetFps"] = target_fps
                atomic_write_json(cfg_path, data)
                updated += 1
            elif os.path.isfile(cfg_path) and "DFIntTaskSchedulerTargetFps" in data:
                data.pop("DFIntTaskSchedulerTargetFps", None)
                atomic_write_json(cfg_path, data)
                updated += 1
        except (OSError, PermissionError, json.JSONDecodeError):
            errors += 1

    if updated == 0 and errors == 0:
        return True, "FPS Unlocker: không có thay đổi cần ghi."
    if errors > 0 and updated == 0:
        return False, f"FPS Unlocker: không đủ quyền ghi ({errors} thư mục)."
    state = f"bật ({target_fps} FPS)" if enabled else "tắt"
    return True, f"Đã {state} ClientAppSettings.json ({updated} thư mục)."


def get_roblox_pids() -> dict[int, float]:
    pids: dict[int, float] = {}
    if psutil is None:
        return pids
    for proc in psutil.process_iter(["pid", "name", "create_time"]):
        try:
            name = (proc.info.get("name") or "").lower()
            if name == "robloxplayerbeta.exe":
                pids[int(proc.info["pid"])] = float(proc.info.get("create_time") or 0.0)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return pids


def verify_roblox_pid(pid: int | None, expected_ctime: float | None = None) -> bool:
    if not pid or psutil is None:
        return False
    pid_i = int(pid)
    try:
        proc = psutil.Process(pid_i)
        if not proc.is_running():
            return False
        if proc.name().lower() != "robloxplayerbeta.exe":
            return False
        if expected_ctime and expected_ctime > 0:
            if abs(proc.create_time() - expected_ctime) > 3.0:
                return False
        return True
    except psutil.NoSuchProcess:
        return False
    except psutil.AccessDenied:
        try:
            return psutil.pid_exists(pid_i)
        except Exception:
            return True


def kill_all_roblox_processes() -> tuple[int, int]:
    if psutil is None:
        return 0, 0
    killed = 0
    failed = 0
    procs = []
    for proc in psutil.process_iter(["pid", "name"]):
        try:
            if (proc.info.get("name") or "").lower() == "robloxplayerbeta.exe":
                proc.terminate()
                procs.append(proc)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            failed += 1
    if procs:
        gone, alive = psutil.wait_procs(procs, timeout=3.0)
        killed += len(gone)
        for p in alive:
            try:
                p.kill()
                killed += 1
            except Exception:
                failed += 1
    return killed, failed


def get_roblox_hwnds() -> dict[int, int]:
    result: dict[int, int] = {}
    if not _IS_WINDOWS or win32gui is None or win32process is None:
        return result
    r_pids = set(get_roblox_pids().keys())
    if not r_pids:
        return result

    def enum_cb(hwnd, _):
        try:
            if not win32gui.IsWindowVisible(hwnd):
                return
            _, pid = win32process.GetWindowThreadProcessId(hwnd)
            if pid in r_pids:
                title = win32gui.GetWindowText(hwnd)
                if title is not None:
                    result[int(hwnd)] = int(pid)
        except Exception:
            pass

    try:
        win32gui.EnumWindows(enum_cb, None)
    except Exception:
        pass
    return result


def get_hwnd_for_pid(pid: int) -> int | None:
    if not _IS_WINDOWS or win32gui is None or win32process is None:
        return None
    found = []

    def enum_cb(hwnd, _):
        try:
            if not win32gui.IsWindowVisible(hwnd):
                return
            _, wp = win32process.GetWindowThreadProcessId(hwnd)
            if int(wp) == int(pid):
                rect = win32gui.GetWindowRect(hwnd)
                area = max(0, rect[2] - rect[0]) * max(0, rect[3] - rect[1])
                found.append((area, int(hwnd)))
        except Exception:
            pass

    try:
        win32gui.EnumWindows(enum_cb, None)
    except Exception:
        pass
    if not found:
        return None
    found.sort(reverse=True)
    return found[0][1]


def find_pid_by_tracker_id(browser_tracker_id: int) -> int | None:
    if not browser_tracker_id or psutil is None:
        return None
    needle = str(browser_tracker_id)
    for proc in psutil.process_iter(["pid", "name"]):
        try:
            if (proc.info.get("name") or "").lower() != "robloxplayerbeta.exe":
                continue
            cmdline = " ".join(proc.cmdline() or [])
            if needle in cmdline:
                return int(proc.info["pid"])
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return None


def set_roblox_window_title(hwnd: int, title: str) -> bool:
    if not _IS_WINDOWS or win32gui is None or not hwnd:
        return False
    try:
        if win32gui.IsWindow(hwnd):
            safe_title = sanitize_text(title, 120)
            result = ctypes.c_size_t(0)
            ok = user32.SendMessageTimeoutW(
                int(hwnd),
                WM_SETTEXT,
                0,
                safe_title,
                SMTO_ABORTIFHUNG,
                1000,
                ctypes.byref(result),
            )
            return bool(ok)
    except Exception:
        pass
    return False


def format_window_title(template: str, acc: dict) -> str:
    tpl = sanitize_text(template or "Roblox - {username}", 100) or "Roblox - {username}"
    try:
        return tpl.format(
            username=acc.get("name", ""),
            displayname=acc.get("displayName", acc.get("name", "")),
            id=acc.get("id", ""),
        )[:120]
    except Exception:
        return f"Roblox - {acc.get('name', '')}"[:120]


def kill_roblox_pid(pid: int, expected_ctime: float | None = None) -> tuple[bool, str]:
    if not verify_roblox_pid(pid, expected_ctime):
        return False, "PID không còn hợp lệ hoặc không phải RobloxPlayerBeta.exe."
    try:
        proc = psutil.Process(int(pid))
        proc.terminate()
        try:
            proc.wait(timeout=4)
        except psutil.TimeoutExpired:
            proc.kill()
        return True, f"Đã tắt Roblox PID {pid}."
    except Exception as e:
        return False, f"Lỗi khi tắt PID {pid}: {e}"


def find_session_log_path(launch_ts: float, used_paths: set[str]) -> str | None:
    if not _IS_WINDOWS:
        return None
    log_dir = os.path.expandvars(r"%LocalAppData%\Roblox\logs")
    if not os.path.isdir(log_dir):
        return None
    try:
        candidates = []
        for f in os.listdir(log_dir):
            if not f.lower().endswith(".log"):
                continue
            p = os.path.join(log_dir, f)
            if p in used_paths:
                continue
            try:
                ctime = os.path.getctime(p)
                mtime = os.path.getmtime(p)
                if max(ctime, mtime) >= launch_ts - 2.0:
                    candidates.append((mtime, p))
            except OSError:
                continue
        if not candidates:
            return None
        candidates.sort(key=lambda item: item[0], reverse=True)
        return candidates[0][1]
    except OSError:
        return None


def scan_log_for_disconnect_or_kick(
    log_path: str, min_mtime: float, start_offset: int
) -> tuple[str | None, int]:
    if not log_path or not os.path.isfile(log_path):
        return None, start_offset
    try:
        if os.path.getmtime(log_path) < min_mtime:
            return None, start_offset
        size = os.path.getsize(log_path)
        if size <= start_offset:
            return None, start_offset
        read_start = max(start_offset, size - 16384)
        with open(log_path, "rb") as f:
            f.seek(read_start)
            tail = f.read(size - read_start).decode("utf-8", errors="ignore").lower()
    except OSError:
        return None, start_offset

    kick_patterns = (
        "you were kicked",
        "kicked from this experience",
        "error code: 267",
        "error code: 268",
        "error code: 266",
    )
    disconnect_patterns = (
        "lost connection to the game server",
        "connection lost",
        "disconnected from game",
        "error code: 277",
        "error code: 279",
        "error code: 275",
    )
    if any(p in tail for p in kick_patterns):
        return "kick", size
    if any(p in tail for p in disconnect_patterns):
        return "disconnect", size
    return None, size


# ==================== 7. HEARTBEAT / STATUS IPC ====================
def resolve_heartbeat_path(script_folder: str) -> str | None:
    folder = (script_folder or "").strip()
    if not folder or not os.path.isdir(folder):
        return None
    candidates = [
        os.path.join(folder, "heartbeat.json"),
        os.path.join(folder, "workspace", "heartbeat.json"),
    ]
    base_real = os.path.realpath(folder)
    for path in candidates:
        real = os.path.realpath(path)
        if real.startswith(base_real) and os.path.isfile(real):
            return real
    return None


def read_heartbeat_map(script_folder: str) -> tuple[dict[str, dict], str | None]:
    path = resolve_heartbeat_path(script_folder)
    if not path:
        return {}, None
    try:
        if os.path.getsize(path) > MAX_HEARTBEAT_BYTES:
            return {}, path
        with open(path, "r", encoding="utf-8") as f:
            raw = json.load(f)
        if not isinstance(raw, dict):
            return {}, path
        accounts_node = raw.get("accounts", {})
        if not isinstance(accounts_node, dict):
            return {}, path

        cleaned: dict[str, dict] = {}
        for username, entry in accounts_node.items():
            if not isinstance(username, str) or not isinstance(entry, dict):
                continue
            try:
                ts = float(entry.get("ts", 0))
            except Exception:
                ts = 0.0
            cleaned[username.strip().lower()] = {
                "username": sanitize_text(username, 40),
                "ts": ts,
                "place": sanitize_digits(entry.get("place", "")),
                "job": sanitize_job_id(entry.get("job", "")),
                "alive": bool(entry.get("alive", False)),
                "status": sanitize_text(entry.get("status", ""), MAX_STATUS_LEN),
            }
        return cleaned, path
    except Exception:
        return {}, path


# ==================== 8. DISCORD WEBHOOK ====================
def capture_window_png(hwnd: int | None, fullscreen_fallback: bool = False) -> bytes | None:
    if ImageGrab is None or not _IS_WINDOWS:
        return None
    img = None
    if hwnd and win32gui is not None:
        try:
            if win32gui.IsWindow(hwnd) and not win32gui.IsIconic(hwnd):
                rect = win32gui.GetWindowRect(hwnd)
                if rect[2] - rect[0] > 40 and rect[3] - rect[1] > 40:
                    img = ImageGrab.grab(bbox=rect, all_screens=True)
        except Exception:
            img = None
    if img is None and fullscreen_fallback:
        try:
            img = ImageGrab.grab(all_screens=True)
        except Exception:
            img = None
    if img is None:
        return None
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def send_discord_webhook(
    webhook_url: str,
    title: str,
    description: str,
    mention: str = "",
    png_bytes: bytes | None = None,
    color: int = 0x1E88E5,
) -> tuple[bool, str]:
    if not is_valid_discord_webhook(webhook_url):
        return False, "URL Discord Webhook không hợp lệ (chỉ nhận https://discord.com/api/webhooks/...)."

    content = sanitize_mention(mention)
    allowed_mentions = {"parse": ["everyone"] if content in ("@here", "@everyone") else []}
    if re.fullmatch(r"<@!?\d+>", content):
        allowed_mentions["users"] = [re.sub(r"\D", "", content)]
    if re.fullmatch(r"<@&\d+>", content):
        allowed_mentions["roles"] = [re.sub(r"\D", "", content)]

    embed = {
        "title": sanitize_text(title, 200),
        "description": redact_sensitive(description)[:3800],
        "color": color,
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    payload: dict = {
        "content": content,
        "allowed_mentions": allowed_mentions,
        "embeds": [embed],
    }

    try:
        if png_bytes:
            embed["image"] = {"url": "attachment://status.png"}
            files = {"file": ("status.png", png_bytes, "image/png")}
            resp = requests.post(
                webhook_url,
                data={"payload_json": json.dumps(payload)},
                files=files,
                timeout=15,
            )
        else:
            resp = requests.post(webhook_url, json=payload, timeout=15)

        if resp.status_code in (200, 204):
            return True, "Đã gửi Webhook."
        if resp.status_code == 429:
            return False, "Webhook bị giới hạn tốc độ (HTTP 429)."
        return False, f"Webhook lỗi HTTP {resp.status_code}."
    except Exception as e:
        return False, f"Lỗi gửi Webhook: {redact_sensitive(str(e))}"


# ==================== 9. LOCAL WEB API ====================
class LocalAPIServer:
    def __init__(self, app_ref):
        self.app = app_ref
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    def start(self, host: str, port: int) -> tuple[bool, str]:
        self.stop()
        if not is_loopback_host(host):
            return False, "Vì lý do bảo mật, Web API chỉ cho phép host 127.0.0.1 hoặc localhost."
        port = clamp_int(port, 1024, 65535, 7963)
        app_ref = self.app

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format, *args):
                return

            def _send_json(self, code: int, obj: dict):
                body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)

            def _authorized(self) -> bool:
                expected = app_ref.secrets.get("web_api_key", "")
                provided = self.headers.get("X-API-Key", "")
                if not expected or not provided:
                    return False
                return hmac.compare_digest(provided.encode("utf-8"), expected.encode("utf-8"))

            def _read_json_body(self) -> dict | None:
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                except ValueError:
                    return None
                if length < 0 or length > MAX_API_BODY_BYTES:
                    return None
                if length == 0:
                    return {}
                try:
                    data = json.loads(self.rfile.read(length).decode("utf-8"))
                    return data if isinstance(data, dict) else None
                except Exception:
                    return None

            def do_GET(self):
                if not self._authorized():
                    self._send_json(401, {"error": "Unauthorized"})
                    return
                if self.path == "/api/status":
                    self._send_json(200, app_ref.api_get_status())
                elif self.path == "/api/accounts":
                    self._send_json(200, {"accounts": app_ref.api_get_accounts()})
                else:
                    self._send_json(404, {"error": "Not found"})

            def do_POST(self):
                if not self._authorized():
                    self._send_json(401, {"error": "Unauthorized"})
                    return
                body = self._read_json_body()
                if body is None:
                    self._send_json(400, {"error": "Invalid JSON body"})
                    return
                if self.path == "/api/launch":
                    ok, msg = app_ref.api_launch(body)
                    self._send_json(200 if ok else 400, {"ok": ok, "message": msg})
                elif self.path == "/api/kill":
                    ok, msg = app_ref.api_kill(body)
                    self._send_json(200 if ok else 400, {"ok": ok, "message": msg})
                elif self.path == "/api/rejoin/toggle":
                    ok, msg = app_ref.api_toggle_rejoin(body)
                    self._send_json(200 if ok else 400, {"ok": ok, "message": msg})
                else:
                    self._send_json(404, {"error": "Not found"})

        try:
            self._server = ThreadingHTTPServer((host, port), Handler)
            self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
            self._thread.start()
            return True, f"Web API đang chạy tại http://{host}:{port}"
        except Exception as e:
            self._server = None
            return False, f"Không thể mở Web API: {e}"

    def stop(self) -> None:
        if self._server is not None:
            try:
                self._server.shutdown()
                self._server.server_close()
            except Exception:
                pass
            self._server = None


# ==================== 10. GIAO DIEN CHINH ====================
class SafeRBXManagerApp(ctk.CTk):
    def __init__(self, instance_guard: InstanceGuard):
        super().__init__()
        self.instance_guard = instance_guard
        self.settings, self.secrets = load_settings_and_secrets()
        self.accounts: list[dict] = load_accounts()
        self.recent_games: list[dict] = load_recent_games()

        ctk.set_appearance_mode(str(self.settings.get("theme", "dark")))
        ctk.set_default_color_theme("blue")

        self.title(APP_NAME)
        self.geometry("1080x700")
        self.minsize(1020, 640)

        self.data_lock = threading.RLock()
        self.launch_lock = threading.Lock()
        self.stop_event = threading.Event()
        self.multi_manager = MultiInstanceManager()
        self.api_server = LocalAPIServer(self)
        self.tray_icon = None

        self.sessions: dict[int, dict] = {}
        self.check_vars: dict[int, ctk.BooleanVar] = {}
        self.card_refs: dict[int, dict] = {}
        self.login_in_progress = False
        self.last_webhook_report_ts = 0.0
        self.last_cookie_check_ts = 0.0
        self.settings_widgets: dict[str, tk.Variable | ctk.CTkBaseClass] = {}
        self.network_widgets: dict[str, tk.Variable | ctk.CTkBaseClass] = {}

        self._build_ui()
        self._refresh_account_list()
        self._refresh_recent_dropdown()
        self._log("Khởi động SafeRBX Manager.")

        if self.settings.get("multi_roblox_enabled"):
            self._apply_multi_roblox(True, show_alert=False)

        if self.settings.get("fps_unlocker_enabled"):
            _, msg = apply_fps_unlocker(True, int(self.settings.get("fps_unlocker_target", 240)))
            self._log(msg)

        if self.settings.get("web_api_enabled"):
            _, msg = self.api_server.start(
                str(self.settings.get("web_api_host", "127.0.0.1")),
                int(self.settings.get("web_api_port", 7963)),
            )
            self._log(msg)

        threading.Thread(target=self._monitor_loop, daemon=True).start()
        self.protocol("WM_DELETE_WINDOW", self._on_window_close)

    def _log(self, msg: str) -> None:
        safe = redact_sensitive(str(msg))
        stamp = time.strftime("%H:%M:%S")
        line = f"[{stamp}] {safe}"
        self.after(0, lambda: self._append_log_ui(line))
        self.after(0, lambda: self.status_bar.configure(text=safe[:145]))

    def _append_log_ui(self, line: str) -> None:
        if hasattr(self, "log_box") and self.log_box.winfo_exists():
            self.log_box.configure(state="normal")
            self.log_box.insert("end", line + "\n")
            if int(self.log_box.index("end-1c").split(".")[0]) > 400:
                self.log_box.delete("1.0", "2.0")
            self.log_box.see("end")
            self.log_box.configure(state="disabled")

    def _session(self, uid: int) -> dict:
        with self.data_lock:
            if uid not in self.sessions:
                self.sessions[uid] = {
                    "pid": None,
                    "ctime": 0.0,
                    "hwnd": None,
                    "launch_ts": 0.0,
                    "last_rejoin_ts": 0.0,
                    "attempts": 0,
                    "hb_retries": 0,
                    "hb_seen": False,
                    "hb_state": "N/A",
                    "hb_status": "",
                    "cookie_state": "Chưa kiểm tra",
                    "log_path": None,
                    "log_offset": 0,
                    "place_id": "",
                    "job_id": "",
                    "rejoin_pending": False,
                    "cancel": threading.Event(),
                }
            return self.sessions[uid]

    def _copy_clipboard(self, value: str, label: str) -> None:
        self.clipboard_clear()
        self.clipboard_append(value)
        self.update()
        self._log(f"Đã sao chép {label}.")

    def _set_multi_badge(self, text: str, color: str) -> None:
        self.after(0, lambda: self.multi_badge.configure(text=text, text_color=color))

    def _build_ui(self) -> None:
        self.tabs = ctk.CTkTabview(self)
        self.tabs.pack(fill="both", expand=True, padx=12, pady=(10, 4))

        self.tab_accounts = self.tabs.add("Tài khoản")
        self.tab_settings = self.tabs.add("Cài đặt")
        self.tab_network = self.tabs.add("Webhook & API")
        self.tab_logs = self.tabs.add("Nhật ký")

        self._build_accounts_tab()
        self._build_settings_tab()
        self._build_network_tab()
        self._build_logs_tab()

        self.status_bar = ctk.CTkLabel(self, text="Sẵn sàng.", anchor="w")
        self.status_bar.pack(fill="x", padx=18, pady=(2, 8))

    def _build_accounts_tab(self) -> None:
        top = ctk.CTkFrame(self.tab_accounts)
        top.pack(fill="x", padx=8, pady=(6, 4))

        self.multi_var = ctk.BooleanVar(value=bool(self.settings.get("multi_roblox_enabled")))
        ctk.CTkSwitch(
            top,
            text="Multi-Roblox",
            variable=self.multi_var,
            command=lambda: self._apply_multi_roblox(self.multi_var.get(), show_alert=True),
        ).pack(side="left", padx=(10, 8), pady=10)

        self.multi_badge = ctk.CTkLabel(top, text="● Chưa bật", text_color="gray", width=130, anchor="w")
        self.multi_badge.pack(side="left", padx=(0, 8), pady=10)

        self.global_rejoin_var = ctk.BooleanVar(value=bool(self.settings.get("auto_rejoin_enabled")))
        ctk.CTkSwitch(
            top,
            text="Auto Rejoin",
            variable=self.global_rejoin_var,
            command=self._on_global_rejoin_toggle,
        ).pack(side="left", padx=(0, 8), pady=10)

        ctk.CTkButton(
            top, text="Heartbeat Debug", width=122, fg_color="#5e35b1", hover_color="#4527a0",
            command=self._show_heartbeat_debug,
        ).pack(side="right", padx=(4, 10), pady=10)

        ctk.CTkButton(
            top, text="+ Dán Cookie", width=102, fg_color="#455a64", hover_color="#37474f",
            command=self._open_add_cookie_dialog,
        ).pack(side="right", padx=4, pady=10)

        self.auto_login_btn = ctk.CTkButton(
            top, text="+ Đăng nhập lấy Cookie", width=168, fg_color="#1565c0", hover_color="#0d47a1",
            command=self._start_auto_login,
        )
        self.auto_login_btn.pack(side="right", padx=4, pady=10)

        game = ctk.CTkFrame(self.tab_accounts)
        game.pack(fill="x", padx=8, pady=4)

        ctk.CTkLabel(game, text="Place ID:").pack(side="left", padx=(10, 4), pady=8)
        self.place_entry = ctk.CTkEntry(game, width=130, placeholder_text="VD: 2753915549")
        self.place_entry.pack(side="left", padx=4, pady=8)

        ctk.CTkLabel(game, text="Job ID:").pack(side="left", padx=(6, 4), pady=8)
        self.job_entry = ctk.CTkEntry(game, width=155, placeholder_text="Để trống = ngẫu nhiên")
        self.job_entry.pack(side="left", padx=4, pady=8)

        self.recent_var = ctk.StringVar(value="Game gần đây...")
        self.recent_menu = ctk.CTkOptionMenu(
            game, width=140, variable=self.recent_var, values=["Game gần đây..."],
            command=self._on_pick_recent_game,
        )
        self.recent_menu.pack(side="left", padx=6, pady=8)

        ctk.CTkButton(
            game, text="Đóng hết RBX", width=102, fg_color="#8e24aa", hover_color="#6a1b9a",
            command=self._cleanup_stuck_roblox,
        ).pack(side="right", padx=(4, 10), pady=8)

        ctk.CTkButton(
            game, text="Kill đã chọn", width=90, fg_color="#b71c1c", hover_color="#7f0000",
            command=self._kill_selected,
        ).pack(side="right", padx=4, pady=8)

        ctk.CTkButton(
            game, text="Vào Game", width=88, fg_color="#2e7d32", hover_color="#1b5e20",
            command=self._launch_selected,
        ).pack(side="right", padx=4, pady=8)

        ctk.CTkButton(
            game, text="Chọn hết", width=76, fg_color="#37474f",
            command=self._toggle_select_all,
        ).pack(side="right", padx=4, pady=8)

        self.account_list = ctk.CTkScrollableFrame(
            self.tab_accounts, label_text="Danh sách tài khoản (chuột phải vào dòng để mở menu nhanh)"
        )
        self.account_list.pack(fill="both", expand=True, padx=8, pady=(6, 6))

    def _build_settings_tab(self) -> None:
        scroll = ctk.CTkScrollableFrame(self.tab_settings)
        scroll.pack(fill="both", expand=True, padx=8, pady=6)

        def section(title: str):
            lbl = ctk.CTkLabel(scroll, text=title, font=ctk.CTkFont(size=14, weight="bold"))
            lbl.pack(anchor="w", padx=10, pady=(12, 4))

        def add_bool(key: str, label: str):
            var = ctk.BooleanVar(value=bool(self.settings.get(key)))
            ctk.CTkCheckBox(scroll, text=label, variable=var).pack(anchor="w", padx=18, pady=3)
            self.settings_widgets[key] = var

        def add_entry(key: str, label: str, width: int = 240, browse: str = ""):
            row = ctk.CTkFrame(scroll, fg_color="transparent")
            row.pack(fill="x", padx=18, pady=3)
            ctk.CTkLabel(row, text=label, width=320, anchor="w").pack(side="left")
            entry = ctk.CTkEntry(row, width=width)
            entry.insert(0, str(self.settings.get(key, "")))
            entry.pack(side="left", padx=6)
            if browse == "dir":
                ctk.CTkButton(
                    row, text="Chọn thư mục", width=110,
                    command=lambda e=entry: self._browse_dir(e),
                ).pack(side="left", padx=4)
            elif browse == "exe":
                ctk.CTkButton(
                    row, text="Chọn tệp .exe", width=110,
                    command=lambda e=entry: self._browse_exe(e),
                ).pack(side="left", padx=4)
            self.settings_widgets[key] = entry

        section("1. Auto Rejoin & Giám sát")
        add_bool("auto_rejoin_enabled", "Bật Auto Rejoin toàn cục")
        add_entry("rejoin_delay_seconds", "Độ trễ trước khi rejoin (giây):", 110)
        add_entry("rejoin_max_attempts", "Số lần rejoin tối đa (0 = không giới hạn):", 110)
        add_bool("rejoin_any_server", "Rejoin server ngẫu nhiên (bỏ qua Job ID cũ)")
        add_entry("rejoin_cooldown_seconds", "Cooldown giữa 2 lần rejoin (giây):", 110)
        add_entry("check_interval_seconds", "Chu kỳ kiểm tra nền (giây):", 110)
        add_bool("detect_crash", "Phát hiện crash (tiến trình Roblox tắt)")
        add_bool("detect_disconnect", "Phát hiện disconnect (log mới + heartbeat)")
        add_bool("detect_kick", "Phát hiện kick (log mới)")
        add_entry("heartbeat_timeout", "Heartbeat timeout (giây):", 110)
        add_entry("heartbeat_max_retries", "Số lần chờ retry heartbeat trước khi rejoin:", 110)
        add_bool("notify_on_rejoin", "Thông báo khi rejoin")
        add_bool("notify_on_fail", "Thông báo khi rejoin thất bại")

        section("2. Cookie, Giao diện & Khởi động")
        add_entry("cookie_check_interval", "Chu kỳ kiểm tra cookie (giây):", 110)
        add_bool("launch_on_startup", "Tự mở cùng Windows (HKCU Run)")
        add_bool("minimize_to_tray", "Thu nhỏ xuống khay hệ thống khi bấm đóng")
        row_t = ctk.CTkFrame(scroll, fg_color="transparent")
        row_t.pack(fill="x", padx=18, pady=3)
        ctk.CTkLabel(row_t, text="Giao diện (Theme):", width=320, anchor="w").pack(side="left")
        theme_var = ctk.StringVar(value=str(self.settings.get("theme", "dark")))
        ctk.CTkOptionMenu(row_t, values=["dark", "light", "system"], variable=theme_var, width=130).pack(
            side="left", padx=6
        )
        self.settings_widgets["theme"] = theme_var

        section("3. Roblox Windows & Multi-Instance")
        add_bool("window_title_enabled", "Đổi tên cửa sổ Roblox theo username")
        add_entry("window_title_template", "Mẫu tiêu đề ({username}, {displayname}, {id}):", 260)
        add_entry("window_title_pid_wait", "Thời gian chờ dò PID sau khi mở (giây):", 110)
        add_entry("window_title_refresh_seconds", "Thời gian giữ làm mới tiêu đề (giây):", 110)
        add_bool("window_title_aggressive_detection", "Dò PID dự phòng bằng snapshot mới nhất")
        add_bool("multi_roblox_enabled", "Bật Multi-Roblox (giữ Mutex trên luồng cố định)")
        add_entry("multi_roblox_mutex_name", "Tên Mutex Multi-Roblox:", 260)
        add_bool(
            "multi_roblox_hold_singleton_event",
            "Giữ thêm ROBLOX_singletonEvent (CreateEventW — bật nếu Mutex-only chưa đủ)",
        )
        add_bool("instance_guard_enabled", "Instance Guard (chỉ cho phép 1 app quản lý chạy)")

        section("4. Hàng đợi mở game & Đảo server")
        add_entry("join_all_delay", "Độ trễ giữa các acc khi Join All (giây):", 110)
        add_entry("launch_queue_settle_seconds", "Thời gian ổn định sau khi dò PID (giây):", 110)
        add_entry("launch_queue_max_wait_seconds", "Thời gian chờ hàng đợi tối đa (giây):", 110)
        add_bool("track_recent_games", "Lưu danh sách game mở gần đây")
        add_bool("shuffle_jobid_on_join", "Đảo Job ID server công khai khi vào game")
        add_entry("shuffle_min_players", "Số người chơi tối thiểu khi đảo server:", 110)

        section("5. Script / Heartbeat (Output Folder)")
        ctk.CTkLabel(
            scroll,
            text="Chọn thư mục gốc của executor (KHÔNG chọn thư mục autoexec). App đọc heartbeat.json hoặc workspace/heartbeat.json.",
            text_color="gray",
        ).pack(anchor="w", padx=18, pady=(0, 3))
        add_entry("script_folder", "Output Folder:", 320, browse="dir")
        ctk.CTkButton(
            scroll, text="Xuất heartbeat.lua & status_example.lua", width=265,
            fg_color="#5e35b1", hover_color="#4527a0",
            command=self._export_lua_scripts,
        ).pack(anchor="w", padx=18, pady=(4, 6))

        section("6. Autoexec Companion (shell=False)")
        add_bool("autoexec_enabled", "Tự mở ứng dụng phụ trợ sau khi khởi chạy")
        add_entry("autoexec_path", "Đường dẫn tệp .exe phụ trợ:", 320, browse="exe")
        add_entry("autoexec_args", "Tham số dòng lệnh:", 260)
        add_entry("autoexec_delay", "Độ trễ mở Autoexec (giây):", 110)

        section("7. FPS Unlocker (qua ClientAppSettings.json)")
        add_bool("fps_unlocker_enabled", "Bật ghi DFIntTaskSchedulerTargetFps")
        add_entry("fps_unlocker_target", "FPS mục tiêu (30–1000):", 110)

        ctk.CTkButton(
            scroll, text="Lưu toàn bộ cài đặt", width=210, height=38,
            fg_color="#2e7d32", hover_color="#1b5e20",
            command=self._save_settings_from_ui,
        ).pack(anchor="w", padx=18, pady=(16, 18))

    def _build_network_tab(self) -> None:
        scroll = ctk.CTkScrollableFrame(self.tab_network)
        scroll.pack(fill="both", expand=True, padx=8, pady=6)

        ctk.CTkLabel(
            scroll, text="Discord Webhook (URL mã hóa DPAPI)", font=ctk.CTkFont(size=14, weight="bold")
        ).pack(anchor="w", padx=12, pady=(10, 4))
        wh_en = ctk.BooleanVar(value=bool(self.settings.get("webhook_enabled")))
        ctk.CTkCheckBox(scroll, text="Bật gửi báo cáo Discord Webhook", variable=wh_en).pack(anchor="w", padx=18, pady=3)
        self.network_widgets["webhook_enabled"] = wh_en

        row_wh = ctk.CTkFrame(scroll, fg_color="transparent")
        row_wh.pack(fill="x", padx=18, pady=3)
        ctk.CTkLabel(row_wh, text="Webhook URL (chỉ https://discord.com):", width=270, anchor="w").pack(side="left")
        wh_url = ctk.CTkEntry(row_wh, width=410, show="*")
        wh_url.insert(0, self.secrets.get("webhook_url", ""))
        wh_url.pack(side="left", padx=6)
        self.network_widgets["webhook_url"] = wh_url

        for key, lbl in (
            ("webhook_include_screenshot", "Đính kèm ảnh chụp cửa sổ Roblox (mặc định tắt vì riêng tư)"),
            ("webhook_fullscreen_fallback", "Chụp toàn màn hình nếu không thấy cửa sổ Roblox"),
            ("webhook_include_process_details", "Kèm thông tin RAM/CPU/PID (không kèm cmdline/ticket)"),
            ("webhook_include_accounts", "Kèm danh sách username/status (không kèm cookie)"),
            ("webhook_send_on_join", "Gửi thông báo khi vào game"),
            ("webhook_send_on_rejoin", "Gửi thông báo khi Auto Rejoin"),
            ("webhook_send_on_kill", "Gửi thông báo khi Kill Tab"),
        ):
            v = ctk.BooleanVar(value=bool(self.settings.get(key)))
            ctk.CTkCheckBox(scroll, text=lbl, variable=v).pack(anchor="w", padx=18, pady=2)
            self.network_widgets[key] = v

        row_wi = ctk.CTkFrame(scroll, fg_color="transparent")
        row_wi.pack(fill="x", padx=18, pady=4)
        ctk.CTkLabel(row_wi, text="Chu kỳ gửi báo cáo (giây):", width=270, anchor="w").pack(side="left")
        wh_int = ctk.CTkEntry(row_wi, width=100)
        wh_int.insert(0, str(self.settings.get("webhook_interval_seconds", 300)))
        wh_int.pack(side="left", padx=6)
        self.network_widgets["webhook_interval_seconds"] = wh_int

        row_wm = ctk.CTkFrame(scroll, fg_color="transparent")
        row_wm.pack(fill="x", padx=18, pady=4)
        ctk.CTkLabel(row_wm, text="Mention (@here / <@id>, tùy chọn):", width=270, anchor="w").pack(side="left")
        wh_m = ctk.CTkEntry(row_wm, width=200)
        wh_m.insert(0, str(self.settings.get("webhook_mention", "")))
        wh_m.pack(side="left", padx=6)
        self.network_widgets["webhook_mention"] = wh_m

        ctk.CTkButton(
            scroll, text="Gửi thử Webhook", width=160, fg_color="#1565c0",
            command=self._test_webhook,
        ).pack(anchor="w", padx=18, pady=(6, 12))

        ctk.CTkLabel(
            scroll,
            text="Local Web API (chỉ 127.0.0.1 + header X-API-Key, mã hóa DPAPI)",
            font=ctk.CTkFont(size=14, weight="bold"),
        ).pack(anchor="w", padx=12, pady=(12, 4))

        api_en = ctk.BooleanVar(value=bool(self.settings.get("web_api_enabled")))
        ctk.CTkCheckBox(scroll, text="Bật Local Web API", variable=api_en).pack(anchor="w", padx=18, pady=3)
        self.network_widgets["web_api_enabled"] = api_en

        row_ah = ctk.CTkFrame(scroll, fg_color="transparent")
        row_ah.pack(fill="x", padx=18, pady=3)
        ctk.CTkLabel(row_ah, text="Host (khóa loopback):", width=270, anchor="w").pack(side="left")
        ah = ctk.CTkEntry(row_ah, width=160)
        ah.insert(0, str(self.settings.get("web_api_host", "127.0.0.1")))
        ah.pack(side="left", padx=6)
        self.network_widgets["web_api_host"] = ah

        row_ap = ctk.CTkFrame(scroll, fg_color="transparent")
        row_ap.pack(fill="x", padx=18, pady=3)
        ctk.CTkLabel(row_ap, text="Port (1024–65535):", width=270, anchor="w").pack(side="left")
        ap = ctk.CTkEntry(row_ap, width=100)
        ap.insert(0, str(self.settings.get("web_api_port", 7963)))
        ap.pack(side="left", padx=6)
        self.network_widgets["web_api_port"] = ap

        row_ak = ctk.CTkFrame(scroll, fg_color="transparent")
        row_ak.pack(fill="x", padx=18, pady=3)
        ctk.CTkLabel(row_ak, text="API Key (DPAPI):", width=270, anchor="w").pack(side="left")
        ak = ctk.CTkEntry(row_ak, width=320, show="*")
        ak.insert(0, self.secrets.get("web_api_key", ""))
        ak.pack(side="left", padx=6)
        self.network_widgets["web_api_key"] = ak

        ctk.CTkButton(row_ak, text="Tạo key mới", width=95, command=lambda: self._regen_api_key(ak)).pack(
            side="left", padx=4
        )
        ctk.CTkButton(row_ak, text="Copy", width=65, command=lambda: self._copy_clipboard(ak.get(), "API Key")).pack(
            side="left", padx=2
        )

        ctk.CTkLabel(
            scroll,
            text="Endpoints: GET /api/status • GET /api/accounts (không trả cookie) • POST /api/launch • POST /api/kill • POST /api/rejoin/toggle",
            text_color="gray",
        ).pack(anchor="w", padx=18, pady=(6, 4))

        ctk.CTkButton(
            scroll, text="Lưu Webhook & API", width=210, height=38,
            fg_color="#2e7d32", hover_color="#1b5e20",
            command=self._save_network_from_ui,
        ).pack(anchor="w", padx=18, pady=(12, 16))

    def _build_logs_tab(self) -> None:
        self.log_box = ctk.CTkTextbox(self.tab_logs, wrap="word", state="disabled")
        self.log_box.pack(fill="both", expand=True, padx=10, pady=10)
        ctk.CTkButton(
            self.tab_logs, text="Xóa nhật ký hiển thị", width=160, fg_color="#455a64",
            command=self._clear_logs,
        ).pack(anchor="e", padx=12, pady=(0, 8))

    def _clear_logs(self) -> None:
        self.log_box.configure(state="normal")
        self.log_box.delete("1.0", "end")
        self.log_box.configure(state="disabled")

    def _browse_dir(self, entry: ctk.CTkEntry) -> None:
        path = filedialog.askdirectory(title="Chọn thư mục gốc executor")
        if path:
            entry.delete(0, "end")
            entry.insert(0, path)

    def _browse_exe(self, entry: ctk.CTkEntry) -> None:
        path = filedialog.askopenfilename(
            title="Chọn tệp thực thi phụ trợ",
            filetypes=[("Executable", "*.exe"), ("All files", "*.*")],
        )
        if path:
            entry.delete(0, "end")
            entry.insert(0, path)

    def _export_lua_scripts(self) -> None:
        widget = self.settings_widgets.get("script_folder")
        folder = widget.get().strip() if isinstance(widget, ctk.CTkEntry) else ""
        if folder and os.path.isdir(folder):
            autoexec_dir = os.path.join(folder, "autoexec")
            try:
                os.makedirs(autoexec_dir, exist_ok=True)
            except OSError as e:
                messagebox.showerror("Lỗi tạo thư mục", str(e))
                return
            hb_path = os.path.join(autoexec_dir, "heartbeat.lua")
            ex_path = os.path.join(folder, "status_example.lua")
        else:
            hb_path = os.path.join(APP_DIR, "heartbeat.lua")
            ex_path = os.path.join(APP_DIR, "status_example.lua")
        try:
            atomic_write_bytes(hb_path, HEARTBEAT_LUA_CONTENT.encode("utf-8"))
            atomic_write_bytes(ex_path, STATUS_EXAMPLE_LUA_CONTENT.encode("utf-8"))
            self._log(f"Đã xuất heartbeat.lua -> {hb_path}")
            messagebox.showinfo("Đã xuất script Lua", f"Đã lưu:\n- {hb_path}\n- {ex_path}")
        except Exception as e:
            messagebox.showerror("Lỗi xuất tệp", str(e))

    def _regen_api_key(self, entry: ctk.CTkEntry) -> None:
        new_key = secrets.token_urlsafe(32)
        entry.delete(0, "end")
        entry.insert(0, new_key)
        self._log("Đã tạo API Key ngẫu nhiên mới (bấm Lưu Webhook & API để áp dụng).")

    def _save_settings_from_ui(self) -> None:
        w = self.settings_widgets
        int_bounds = {
            "rejoin_delay_seconds": (1, 600, 12),
            "rejoin_max_attempts": (0, 1000, 0),
            "rejoin_cooldown_seconds": (0, 3600, 60),
            "check_interval_seconds": (5, 300, 15),
            "heartbeat_timeout": (10, 600, 60),
            "heartbeat_max_retries": (0, 20, 2),
            "cookie_check_interval": (60, 86400, 300),
            "window_title_pid_wait": (5, 90, 25),
            "window_title_refresh_seconds": (10, 600, 120),
            "join_all_delay": (2, 120, 10),
            "launch_queue_settle_seconds": (1, 45, 5),
            "launch_queue_max_wait_seconds": (30, 3600, 600),
            "autoexec_delay": (0, 120, 5),
            "fps_unlocker_target": (30, 1000, 240),
            "shuffle_min_players": (0, 100, 1),
        }
        with self.data_lock:
            for key, widget in w.items():
                if isinstance(widget, (ctk.BooleanVar, tk.BooleanVar)):
                    self.settings[key] = bool(widget.get())
                elif isinstance(widget, (ctk.StringVar, tk.StringVar)):
                    self.settings[key] = str(widget.get())
                elif isinstance(widget, ctk.CTkEntry):
                    raw = widget.get().strip()
                    if key in int_bounds:
                        mn, mx, df = int_bounds[key]
                        self.settings[key] = clamp_int(raw, mn, mx, df)
                    else:
                        self.settings[key] = raw
            save_settings(self.settings)

        ctk.set_appearance_mode(str(self.settings.get("theme", "dark")))
        self.global_rejoin_var.set(bool(self.settings.get("auto_rejoin_enabled")))
        self.multi_var.set(bool(self.settings.get("multi_roblox_enabled")))
        self._apply_multi_roblox(bool(self.settings.get("multi_roblox_enabled")), show_alert=False)
        self._on_global_rejoin_toggle(save=False)

        ok_s, msg_s = set_launch_on_startup(bool(self.settings.get("launch_on_startup")))
        if not ok_s:
            self._log(msg_s)

        _, msg_f = apply_fps_unlocker(
            bool(self.settings.get("fps_unlocker_enabled")),
            int(self.settings.get("fps_unlocker_target", 240)),
        )
        self._log(msg_f)
        self._log("Đã lưu settings.json.")

    def _save_network_from_ui(self) -> None:
        nw = self.network_widgets
        wh_url = nw["webhook_url"].get().strip()
        if wh_url and not is_valid_discord_webhook(wh_url):
            messagebox.showerror(
                "Webhook không hợp lệ",
                "URL phải dùng HTTPS và thuộc tên miền Discord chính thức (/api/webhooks/...).",
            )
            return

        host = nw["web_api_host"].get().strip()
        if not is_loopback_host(host):
            messagebox.showerror(
                "Host không được phép",
                "Vì lý do bảo mật, Web API chỉ cho phép chạy trên 127.0.0.1 hoặc localhost.",
            )
            return

        api_key = nw["web_api_key"].get().strip()
        if nw["web_api_enabled"].get() and len(api_key) < 16:
            api_key = secrets.token_urlsafe(32)
            nw["web_api_key"].delete(0, "end")
            nw["web_api_key"].insert(0, api_key)

        with self.data_lock:
            for key, widget in nw.items():
                if key in SECRET_SETTING_KEYS:
                    continue
                if isinstance(widget, (ctk.BooleanVar, tk.BooleanVar)):
                    self.settings[key] = bool(widget.get())
                elif isinstance(widget, ctk.CTkEntry):
                    val = widget.get().strip()
                    if key == "webhook_interval_seconds":
                        self.settings[key] = clamp_int(val, 30, 86400, 300)
                    elif key == "web_api_port":
                        self.settings[key] = clamp_int(val, 1024, 65535, 7963)
                    elif key == "webhook_mention":
                        self.settings[key] = sanitize_mention(val)
                    else:
                        self.settings[key] = val

            self.secrets["webhook_url"] = wh_url
            self.secrets["web_api_key"] = api_key
            save_secrets(self.secrets)
            save_settings(self.settings)

        if self.settings.get("web_api_enabled"):
            _, msg = self.api_server.start(host, int(self.settings.get("web_api_port", 7963)))
            self._log(msg)
        else:
            self.api_server.stop()
            self._log("Đã tắt Local Web API.")
        self._log("Đã lưu Webhook & API (các khóa nhạy cảm đã mã hóa DPAPI).")

    def _test_webhook(self) -> None:
        url = self.network_widgets["webhook_url"].get().strip()
        mention = sanitize_mention(self.network_widgets["webhook_mention"].get().strip())
        inc_ss = bool(self.network_widgets["webhook_include_screenshot"].get())
        full_fb = bool(self.network_widgets["webhook_fullscreen_fallback"].get())

        def worker():
            png = None
            if inc_ss:
                hwnds = list(get_roblox_hwnds().keys())
                png = capture_window_png(hwnds[0] if hwnds else None, fullscreen_fallback=full_fb)
            _, msg = send_discord_webhook(
                url,
                "SafeRBX Manager — Kiểm tra kết nối",
                f"Webhook hoạt động bình thường. Tổng tài khoản đã lưu: {len(self.accounts)}.",
                mention=mention,
                png_bytes=png,
            )
            self._log(msg)

        threading.Thread(target=worker, daemon=True).start()

    def _apply_multi_roblox(self, enable: bool, show_alert: bool = False) -> bool:
        mutex_name = str(self.settings.get("multi_roblox_mutex_name", "ROBLOX_singletonMutex"))
        hold_event = bool(self.settings.get("multi_roblox_hold_singleton_event", False))

        if enable:
            ok, msg = self.multi_manager.enable(mutex_name, hold_event=hold_event)
            self._log(msg)
            if ok:
                mode = "Mutex+Event" if hold_event else "Mutex"
                self._set_multi_badge(f"● Đang giữ ({mode})", "#66bb6a")
                self.after(0, lambda: self.multi_var.set(True))
                with self.data_lock:
                    self.settings["multi_roblox_enabled"] = True
                    save_settings(self.settings)
                return True
            self._set_multi_badge("● Xung đột khóa!", "#ef5350")
            self.after(0, lambda: self.multi_var.set(False))
            if show_alert:
                self.after(0, lambda m=msg: messagebox.showwarning("Multi-Roblox chưa bật được", m))
            return False

        self.multi_manager.disable()
        self._set_multi_badge("● Đang tắt", "gray")
        self.after(0, lambda: self.multi_var.set(False))
        with self.data_lock:
            self.settings["multi_roblox_enabled"] = False
            save_settings(self.settings)
        self._log("Đã tắt Multi-Roblox.")
        return True

    def _cleanup_stuck_roblox(self) -> None:
        pids = get_roblox_pids()
        if not pids:
            self._log("Không có tiến trình RobloxPlayerBeta.exe nào đang chạy.")
            self._apply_multi_roblox(True, show_alert=True)
            return

        if not messagebox.askyesno(
            "Đóng toàn bộ Roblox?",
            f"Tìm thấy {len(pids)} tiến trình RobloxPlayerBeta.exe đang chạy.\n"
            "Đóng hết để giải phóng khóa Singleton rồi bật lại Multi-Roblox?",
        ):
            return

        def worker():
            killed, failed = kill_all_roblox_processes()
            self._log(f"Đã đóng {killed} tiến trình Roblox" + (f" (lỗi {failed})" if failed else "") + ".")
            with self.data_lock:
                for sess in self.sessions.values():
                    sess["pid"] = None
                    sess["ctime"] = 0.0
                    sess["hwnd"] = None
                    sess["log_path"] = None
                    sess["log_offset"] = 0
                uids = list(self.card_refs.keys())
            for uid in uids:
                self._update_card_subtitle(uid)
            time.sleep(0.8)
            self._apply_multi_roblox(True, show_alert=True)

        threading.Thread(target=worker, daemon=True).start()

    def _on_global_rejoin_toggle(self, save: bool = True) -> None:
        enabled = bool(self.global_rejoin_var.get())
        with self.data_lock:
            self.settings["auto_rejoin_enabled"] = enabled
            if save:
                save_settings(self.settings)
            if not enabled:
                for sess in self.sessions.values():
                    sess["cancel"].set()
                    sess["rejoin_pending"] = False
            else:
                for sess in self.sessions.values():
                    sess["cancel"].clear()
        self._log(f"Auto Rejoin toàn cục: {'BẬT' if enabled else 'TẮT'}.")

    def _on_account_rejoin_toggle(self, uid: int, enabled: bool) -> None:
        with self.data_lock:
            for acc in self.accounts:
                if acc["id"] == uid:
                    acc["auto_rejoin"] = bool(enabled)
                    break
            save_accounts(self.accounts)
            sess = self._session(uid)
            if not enabled:
                sess["cancel"].set()
                sess["rejoin_pending"] = False
            else:
                sess["cancel"].clear()
        self._log(f"Auto Rejoin tài khoản {uid}: {'BẬT' if enabled else 'TẮT'}.")

    def _refresh_recent_dropdown(self) -> None:
        values = ["Game gần đây..."]
        for g in self.recent_games:
            lbl = g.get("label") or g["place_id"]
            if g.get("job_id"):
                values.append(f"{g['place_id']} | {g['job_id'][:10]}...")
            else:
                values.append(f"{g['place_id']} ({lbl})" if lbl != g["place_id"] else g["place_id"])
        self.recent_menu.configure(values=values)
        self.recent_var.set("Game gần đây...")

    def _on_pick_recent_game(self, choice: str) -> None:
        if choice == "Game gần đây...":
            return
        place = choice.split()[0].strip()
        for g in self.recent_games:
            if g["place_id"] == place:
                self.place_entry.delete(0, "end")
                self.place_entry.insert(0, g["place_id"])
                self.job_entry.delete(0, "end")
                if g.get("job_id"):
                    self.job_entry.insert(0, g["job_id"])
                break

    def _record_recent_game(self, place_id: str, job_id: str) -> None:
        if not self.settings.get("track_recent_games") or not sanitize_digits(place_id):
            return
        with self.data_lock:
            self.recent_games = [
                g for g in self.recent_games
                if not (g["place_id"] == place_id and g.get("job_id", "") == job_id)
            ]
            self.recent_games.insert(0, {"place_id": place_id, "job_id": job_id, "label": place_id})
            self.recent_games = self.recent_games[:15]
            save_recent_games(self.recent_games)
        self.after(0, self._refresh_recent_dropdown)

    def _toggle_select_all(self) -> None:
        if not self.check_vars:
            return
        target = not all(v.get() for v in self.check_vars.values())
        for v in self.check_vars.values():
            v.set(target)

    def _refresh_account_list(self) -> None:
        for w in self.account_list.winfo_children():
            w.destroy()
        self.check_vars.clear()
        self.card_refs.clear()

        if not self.accounts:
            ctk.CTkLabel(
                self.account_list,
                text="Chưa có tài khoản. Bấm '+ Đăng nhập lấy Cookie' hoặc '+ Dán Cookie' để bắt đầu.",
                text_color="gray",
            ).pack(pady=36)
            return

        for acc in self.accounts:
            uid = int(acc["id"])
            sess = self._session(uid)
            card = ctk.CTkFrame(self.account_list)
            card.pack(fill="x", padx=6, pady=4)

            cvar = ctk.BooleanVar(value=False)
            self.check_vars[uid] = cvar
            ctk.CTkCheckBox(card, text="", variable=cvar, width=22).pack(side="left", padx=(8, 4), pady=8)

            info_col = ctk.CTkFrame(card, fg_color="transparent")
            info_col.pack(side="left", fill="x", expand=True, padx=4, pady=4)

            top_lbl = ctk.CTkLabel(
                info_col,
                text=f"{acc['displayName']} (@{acc['name']})  •  ID: {uid}",
                font=ctk.CTkFont(size=13, weight="bold"),
                anchor="w",
            )
            top_lbl.pack(fill="x")

            sub_lbl = ctk.CTkLabel(
                info_col,
                text=self._format_card_subtitle(sess),
                text_color="#b0bec5",
                font=ctk.CTkFont(size=11),
                anchor="w",
            )
            sub_lbl.pack(fill="x")

            menu = tk.Menu(self, tearoff=0)
            menu.add_command(label="Mở Roblox", command=lambda a=acc: self._queue_launch([a]))
            menu.add_command(label="Kill Roblox Tab", command=lambda a=acc: self._kill_account_async(a))
            menu.add_separator()
            menu.add_command(label="Copy User ID", command=lambda u=uid: self._copy_clipboard(str(u), "User ID"))
            menu.add_command(
                label="Copy Cookie", command=lambda a=acc: self._copy_clipboard(a["cookie"], f"cookie @{a['name']}")
            )
            menu.add_separator()
            menu.add_command(label="Xóa tài khoản", command=lambda u=uid: self._delete_account(u))

            def show_ctx(event, m=menu):
                try:
                    m.tk_popup(event.x_root, event.y_root)
                finally:
                    m.grab_release()

            for wid in (card, info_col, top_lbl, sub_lbl):
                wid.bind("<Button-3>", show_ctx)

            ctk.CTkButton(
                card, text="Xóa", width=50, fg_color="#6d4c41", hover_color="#4e342e",
                command=lambda u=uid: self._delete_account(u),
            ).pack(side="right", padx=(3, 8), pady=8)

            ctk.CTkButton(
                card, text="Copy Cookie", width=86, fg_color="#37474f", hover_color="#263238",
                command=lambda a=acc: self._copy_clipboard(a["cookie"], f"cookie @{a['name']}"),
            ).pack(side="right", padx=3, pady=8)

            ctk.CTkButton(
                card, text="Kill", width=52, fg_color="#b71c1c", hover_color="#7f0000",
                command=lambda a=acc: self._kill_account_async(a),
            ).pack(side="right", padx=3, pady=8)

            ctk.CTkButton(
                card, text="Mở", width=52,
                command=lambda a=acc: self._queue_launch([a]),
            ).pack(side="right", padx=3, pady=8)

            auto_var = ctk.BooleanVar(value=bool(acc.get("auto_rejoin", True)))
            ctk.CTkSwitch(
                card, text="Auto", width=66, variable=auto_var,
                command=lambda u=uid, v=auto_var: self._on_account_rejoin_toggle(u, v.get()),
            ).pack(side="right", padx=(6, 6), pady=8)

            self.card_refs[uid] = {"sub_lbl": sub_lbl}

    def _format_card_subtitle(self, sess: dict) -> str:
        pid_txt = f"PID: {sess['pid']}" if sess.get("pid") else "Chưa mở"
        hb_txt = f"HB: {sess.get('hb_state', 'N/A')}"
        ck_txt = f"Cookie: {sess.get('cookie_state', 'Chưa kiểm tra')}"
        extra = f"  •  {sess['hb_status']}" if sess.get("hb_status") else ""
        return f"{pid_txt}  •  {hb_txt}  •  {ck_txt}{extra}"

    def _update_card_subtitle(self, uid: int) -> None:
        def apply():
            ref = self.card_refs.get(uid)
            if ref and ref["sub_lbl"].winfo_exists():
                ref["sub_lbl"].configure(text=self._format_card_subtitle(self._session(uid)))
        self.after(0, apply)

    def _start_auto_login(self) -> None:
        if self.login_in_progress:
            return
        self.login_in_progress = True
        self.auto_login_btn.configure(state="disabled", text="Đang chờ đăng nhập...")
        self._log("Đã mở cửa sổ đăng nhập Roblox chính thức. Không lưu mật khẩu.")

        def worker():
            try:
                acc = browser_login_for_cookie()
                self._upsert_account(acc)
                self.after(0, lambda: self._show_captured_dialog(acc))
                self._log(f"Đã lấy thành công ID & Cookie của @{acc['name']}.")
            except Exception as e:
                self._log(f"Đăng nhập không hoàn tất: {e}")
            finally:
                self.login_in_progress = False
                self.after(
                    0, lambda: self.auto_login_btn.configure(state="normal", text="+ Đăng nhập lấy Cookie")
                )

        threading.Thread(target=worker, daemon=True).start()

    def _upsert_account(self, new_acc: dict) -> None:
        with self.data_lock:
            old_auto = True
            for a in self.accounts:
                if a["id"] == new_acc["id"]:
                    old_auto = bool(a.get("auto_rejoin", True))
                    break
            new_acc["auto_rejoin"] = old_auto
            new_acc.setdefault("place_id", "")
            new_acc.setdefault("job_id", "")
            self.accounts = [a for a in self.accounts if a["id"] != new_acc["id"]]
            self.accounts.append(new_acc)
            save_accounts(self.accounts)
            self._session(int(new_acc["id"]))["cookie_state"] = "Hợp lệ"
        self.after(0, self._refresh_account_list)

    def _show_captured_dialog(self, acc: dict) -> None:
        d = ctk.CTkToplevel(self)
        d.title("Đã lấy thành công ID & Cookie")
        d.geometry("500x230")
        d.grab_set()
        ctk.CTkLabel(
            d, text=f"{acc['displayName']} (@{acc['name']})", font=ctk.CTkFont(size=14, weight="bold")
        ).pack(anchor="w", padx=16, pady=(16, 8))

        r1 = ctk.CTkFrame(d)
        r1.pack(fill="x", padx=16, pady=4)
        ctk.CTkLabel(r1, text=f"User ID: {acc['id']}", anchor="w").pack(side="left", padx=10, pady=8, fill="x", expand=True)
        ctk.CTkButton(r1, text="Copy ID", width=95, command=lambda: self._copy_clipboard(str(acc["id"]), "User ID")).pack(
            side="right", padx=8, pady=6
        )

        r2 = ctk.CTkFrame(d)
        r2.pack(fill="x", padx=16, pady=4)
        ctk.CTkLabel(r2, text=f"Cookie: {acc['cookie'][:36]}...", anchor="w").pack(
            side="left", padx=10, pady=8, fill="x", expand=True
        )
        ctk.CTkButton(
            r2, text="Copy Cookie", width=95, command=lambda: self._copy_clipboard(acc["cookie"], "Cookie")
        ).pack(side="right", padx=8, pady=6)

        ctk.CTkButton(d, text="Đóng", width=110, command=d.destroy).pack(pady=14)

    def _open_add_cookie_dialog(self) -> None:
        d = ctk.CTkToplevel(self)
        d.title("Thêm tài khoản bằng Cookie")
        d.geometry("460x200")
        d.grab_set()
        ctk.CTkLabel(d, text="Dán cookie .ROBLOSECURITY:", anchor="w").pack(fill="x", padx=16, pady=(16, 6))
        entry = ctk.CTkEntry(d, show="*", placeholder_text="_|WARNING:-DO-NOT-SHARE-THIS...")
        entry.pack(fill="x", padx=16, pady=6)
        lbl = ctk.CTkLabel(d, text="", text_color="orange")
        lbl.pack(pady=4)

        def submit():
            raw = entry.get().strip()
            if not raw:
                lbl.configure(text="Vui lòng nhập cookie.")
                return
            lbl.configure(text="Đang xác thực với Roblox...")

            def worker():
                try:
                    acc = validate_cookie(raw)
                    self._upsert_account(acc)
                    self.after(0, d.destroy)
                    self._log(f"Đã thêm tài khoản @{acc['name']}.")
                except Exception as e:
                    self.after(0, lambda: lbl.configure(text=str(e)))

            threading.Thread(target=worker, daemon=True).start()

        ctk.CTkButton(d, text="Xác thực & Lưu", command=submit).pack(pady=10)

    def _delete_account(self, uid: int) -> None:
        with self.data_lock:
            sess = self.sessions.pop(uid, None)
            if sess:
                sess["cancel"].set()
            self.accounts = [a for a in self.accounts if a["id"] != uid]
            save_accounts(self.accounts)
        self._refresh_account_list()
        self._log(f"Đã xóa tài khoản ID {uid}.")

    def _launch_selected(self) -> None:
        selected = [a for a in self.accounts if self.check_vars.get(a["id"]) and self.check_vars[a["id"]].get()]
        if not selected:
            messagebox.showwarning("Chưa chọn tài khoản", "Hãy tích chọn ít nhất 1 tài khoản.")
            return
        self._queue_launch(selected)

    def _queue_launch(
        self,
        accounts: list[dict],
        override_place: str | None = None,
        override_job: str | None = None,
        reason: str = "join",
    ) -> None:
        raw_place = self.place_entry.get() if override_place is None else override_place
        raw_job = self.job_entry.get() if override_job is None else override_job
        place_id = sanitize_digits(raw_place)
        job_id = sanitize_job_id(raw_job)
        if str(raw_job or "").strip() and not job_id:
            self._log("Job ID không đúng định dạng UUID -> bỏ qua Job ID.")

        def worker():
            max_wait = clamp_int(self.settings.get("launch_queue_max_wait_seconds", 600), 30, 3600, 600)
            delay = clamp_int(self.settings.get("join_all_delay", 10), 2, 120, 10)
            settle = clamp_int(self.settings.get("launch_queue_settle_seconds", 5), 1, 45, 5)

            if (len(accounts) > 1 or len(get_roblox_pids()) >= 1) and not self.multi_manager.enabled:
                ok_m = self._apply_multi_roblox(True, show_alert=(reason == "join"))
                if not ok_m and (len(accounts) > 1 or len(get_roblox_pids()) >= 1):
                    self._log("Dừng mở hàng loạt vì khóa Multi-Roblox chưa sẵn sàng.")
                    return

            acquired = self.launch_lock.acquire(timeout=max_wait)
            if not acquired:
                self._log("Hết thời gian chờ hàng đợi khởi chạy.")
                return
            try:
                for idx, acc in enumerate(accounts, start=1):
                    if self.stop_event.is_set():
                        return
                    uid = int(acc["id"])
                    sess = self._session(uid)

                    if reason == "rejoin":
                        if not self.settings.get("auto_rejoin_enabled") or not acc.get("auto_rejoin", True):
                            continue
                    elif reason == "join" and verify_roblox_pid(sess.get("pid"), sess.get("ctime")):
                        self._log(f"Bỏ qua @{acc['name']} (đang chạy PID {sess['pid']}).")
                        continue

                    target_job = job_id
                    if place_id and self.settings.get("shuffle_jobid_on_join") and not (
                        reason == "rejoin" and not self.settings.get("rejoin_any_server")
                    ):
                        shuffled = fetch_shuffled_job_id(place_id, int(self.settings.get("shuffle_min_players", 1)))
                        if shuffled:
                            target_job = shuffled
                    if reason == "rejoin" and self.settings.get("rejoin_any_server"):
                        target_job = ""

                    try:
                        pre_pids = get_roblox_pids()
                        pre_hwnds = get_roblox_hwnds()
                        with self.data_lock:
                            used_logs = {
                                s["log_path"] for s in self.sessions.values() if s.get("log_path")
                            }
                        self._log(f"[{idx}/{len(accounts)}] Đang mở @{acc['name']} ({reason})...")
                        launch_ts = time.time()
                        tracker_id = launch_roblox(acc["cookie"], place_id, target_job)

                        with self.data_lock:
                            sess["launch_ts"] = launch_ts
                            sess["place_id"] = place_id
                            sess["job_id"] = target_job
                            sess["hb_seen"] = False
                            sess["hb_retries"] = 0
                            sess["rejoin_pending"] = False
                            sess["log_path"] = None
                            sess["log_offset"] = 0
                            if reason == "rejoin":
                                sess["last_rejoin_ts"] = launch_ts
                                sess["attempts"] += 1
                            else:
                                sess["attempts"] = 0

                        if place_id:
                            self._record_recent_game(place_id, target_job)

                        pid, hwnd = self._detect_launched_client(acc, tracker_id, pre_pids, pre_hwnds)
                        if pid:
                            log_path = find_session_log_path(launch_ts, used_logs)
                            log_size = 0
                            if log_path and os.path.isfile(log_path):
                                try:
                                    log_size = os.path.getsize(log_path)
                                except OSError:
                                    log_size = 0
                            with self.data_lock:
                                sess["pid"] = pid
                                sess["ctime"] = get_roblox_pids().get(pid, time.time())
                                sess["hwnd"] = hwnd
                                sess["log_path"] = log_path
                                sess["log_offset"] = log_size
                            self._log(f"Đã map @{acc['name']} -> PID {pid}" + (f", HWND {hwnd}" if hwnd else ""))
                            if self.settings.get("window_title_enabled"):
                                threading.Thread(
                                    target=self._refresh_window_title_loop,
                                    args=(acc, pid, hwnd),
                                    daemon=True,
                                ).start()
                        else:
                            self._log(
                                f"Chưa dò được PID của @{acc['name']} sau {self.settings.get('window_title_pid_wait', 25)}s."
                            )
                        self._update_card_subtitle(uid)

                        if reason == "join" and self.settings.get("webhook_enabled") and self.settings.get("webhook_send_on_join"):
                            self._send_event_webhook(f"Vào game: @{acc['name']}", f"Place: {place_id or 'App'} | PID: {pid or '?'}")
                        elif reason == "rejoin" and self.settings.get("webhook_enabled") and self.settings.get("webhook_send_on_rejoin"):
                            self._send_event_webhook(f"Auto Rejoin: @{acc['name']}", f"Lần thử: {sess['attempts']} | Place: {place_id or 'App'}")

                        if self.settings.get("autoexec_enabled") and self.settings.get("autoexec_path"):
                            threading.Thread(target=self._run_autoexec_safe, daemon=True).start()

                        if settle > 0:
                            time.sleep(settle)
                        if idx < len(accounts) and delay > 0:
                            time.sleep(delay)
                    except Exception as e:
                        self._log(f"Lỗi khởi chạy @{acc['name']}: {e}")
                        if reason == "rejoin" and self.settings.get("notify_on_fail") and self.settings.get("webhook_enabled"):
                            self._send_event_webhook(f"Rejoin lỗi: @{acc['name']}", str(e), color=0xD32F2F)
            finally:
                self.launch_lock.release()

        threading.Thread(target=worker, daemon=True).start()

    def _detect_launched_client(
        self, acc: dict, tracker_id: int, pre_pids: dict[int, float], pre_hwnds: dict[int, int]
    ) -> tuple[int | None, int | None]:
        wait_s = clamp_int(self.settings.get("window_title_pid_wait", 25), 5, 90, 25)
        aggressive = bool(self.settings.get("window_title_aggressive_detection", True))
        deadline = time.time() + wait_s
        found_pid = None
        found_hwnd = None

        while time.time() < deadline and not self.stop_event.is_set():
            p1 = find_pid_by_tracker_id(tracker_id)
            if p1:
                found_pid = p1
                found_hwnd = get_hwnd_for_pid(p1)
                break

            cur_pids = get_roblox_pids()
            new_pids = [p for p in cur_pids if p not in pre_pids]
            if len(new_pids) == 1 or (aggressive and new_pids):
                new_pids.sort(key=lambda p: cur_pids[p], reverse=True)
                found_pid = new_pids[0]
                found_hwnd = get_hwnd_for_pid(found_pid)
                if found_hwnd:
                    break

            cur_hwnds = get_roblox_hwnds()
            new_hwnds = [h for h in cur_hwnds if h not in pre_hwnds]
            if new_hwnds:
                found_hwnd = new_hwnds[0]
                found_pid = cur_hwnds[found_hwnd]
                break

            time.sleep(0.8)

        if not found_pid:
            sess = self._session(int(acc["id"]))
            if verify_roblox_pid(sess.get("pid"), sess.get("ctime")):
                found_pid = sess["pid"]
                found_hwnd = get_hwnd_for_pid(found_pid)
            elif win32gui is not None:
                name_low = acc["name"].lower()
                for hwnd, pid in get_roblox_hwnds().items():
                    try:
                        if name_low in win32gui.GetWindowText(hwnd).lower():
                            found_hwnd = hwnd
                            found_pid = pid
                            break
                    except Exception:
                        pass
        return found_pid, found_hwnd

    def _refresh_window_title_loop(self, acc: dict, pid: int, hwnd: int | None) -> None:
        title = format_window_title(str(self.settings.get("window_title_template", "Roblox - {username}")), acc)
        refresh_s = clamp_int(self.settings.get("window_title_refresh_seconds", 120), 10, 600, 120)
        end_ts = time.time() + refresh_s
        while time.time() < end_ts and not self.stop_event.is_set():
            if not self.settings.get("window_title_enabled"):
                return
            if not verify_roblox_pid(pid):
                return
            h = hwnd or get_hwnd_for_pid(pid)
            if h and win32gui and win32gui.IsWindow(h):
                hwnd = h
                set_roblox_window_title(h, title)
            else:
                hwnd = get_hwnd_for_pid(pid)
            time.sleep(3.0)

    def _run_autoexec_safe(self) -> None:
        exe_path = str(self.settings.get("autoexec_path", "")).strip()
        if not exe_path or not os.path.isfile(exe_path) or not exe_path.lower().endswith(".exe"):
            self._log("Autoexec bị bỏ qua: đường dẫn tệp .exe không hợp lệ.")
            return
        exe_path = os.path.abspath(exe_path)
        delay = clamp_int(self.settings.get("autoexec_delay", 5), 0, 120, 5)
        time.sleep(delay)
        if not self.settings.get("autoexec_enabled") or self.stop_event.is_set():
            return
        args_str = str(self.settings.get("autoexec_args", "")).strip()
        cmd = [exe_path]
        if args_str:
            try:
                cmd.extend(shlex.split(args_str, posix=False))
            except Exception:
                self._log("Autoexec: không phân tích được tham số dòng lệnh.")
                return
        try:
            subprocess.Popen(cmd, cwd=os.path.dirname(exe_path), shell=False)
            self._log(f"Đã chạy Autoexec phụ trợ: {os.path.basename(exe_path)}")
        except Exception as e:
            self._log(f"Lỗi chạy Autoexec: {e}")

    def _resolve_safe_pid_for_kill(self, acc: dict) -> tuple[int | None, str]:
        sess = self._session(int(acc["id"]))
        if verify_roblox_pid(sess.get("pid"), sess.get("ctime")):
            return int(sess["pid"]), "mapped_pid"
        if _IS_WINDOWS and win32gui and win32process and sess.get("hwnd"):
            try:
                if win32gui.IsWindow(sess["hwnd"]):
                    _, pid = win32process.GetWindowThreadProcessId(sess["hwnd"])
                    if verify_roblox_pid(pid):
                        return int(pid), "mapped_hwnd"
            except Exception:
                pass
        if win32gui is not None:
            uname = acc["name"].lower()
            for hwnd, pid in get_roblox_hwnds().items():
                try:
                    if uname in win32gui.GetWindowText(hwnd).lower():
                        return int(pid), "title_match"
                except Exception:
                    pass
        all_pids = list(get_roblox_pids().keys())
        if len(all_pids) == 1:
            return all_pids[0], "single_client"
        if len(all_pids) > 1:
            return None, "Từ chối tắt: có nhiều tab Roblox đang mở và chưa xác định chính xác tab của tài khoản này."
        return None, "Không tìm thấy tiến trình Roblox nào đang mở."

    def _kill_account_async(self, acc: dict) -> None:
        def worker():
            ok, msg = self._kill_account_sync(acc)
            self._log(f"@{acc['name']}: {msg}")
            if ok and self.settings.get("webhook_enabled") and self.settings.get("webhook_send_on_kill"):
                self._send_event_webhook(f"Kill Tab: @{acc['name']}", msg, color=0xE65100)

        threading.Thread(target=worker, daemon=True).start()

    def _kill_account_sync(self, acc: dict) -> tuple[bool, str]:
        uid = int(acc["id"])
        sess = self._session(uid)
        pid, info = self._resolve_safe_pid_for_kill(acc)
        if not pid:
            return False, info
        ok, msg = kill_roblox_pid(pid, sess.get("ctime") if info == "mapped_pid" else None)
        if ok:
            with self.data_lock:
                sess["pid"] = None
                sess["ctime"] = 0.0
                sess["hwnd"] = None
                sess["log_path"] = None
                sess["log_offset"] = 0
            self._update_card_subtitle(uid)
        return ok, msg

    def _kill_selected(self) -> None:
        selected = [a for a in self.accounts if self.check_vars.get(a["id"]) and self.check_vars[a["id"]].get()]
        if not selected:
            messagebox.showwarning("Chưa chọn tài khoản", "Hãy tích chọn ít nhất 1 tài khoản.")
            return
        for acc in selected:
            self._kill_account_async(acc)

    def _show_heartbeat_debug(self) -> None:
        folder = str(self.settings.get("script_folder", "")).strip()
        hb_map, path = read_heartbeat_map(folder)
        timeout = clamp_int(self.settings.get("heartbeat_timeout", 60), 10, 600, 60)
        now = time.time()

        d = ctk.CTkToplevel(self)
        d.title("Heartbeat Debug")
        d.geometry("620x400")
        box = ctk.CTkTextbox(d, wrap="word")
        box.pack(fill="both", expand=True, padx=12, pady=12)

        lines = [
            f"Output Folder: {folder or '(chưa chọn)'}",
            f"Tệp heartbeat.json: {path or '(không tìm thấy)'}",
            f"Timeout: {timeout}s",
            "-" * 52,
        ]
        for acc in self.accounts:
            entry = hb_map.get(acc["name"].lower())
            if not entry:
                lines.append(f"@{acc['name']}: MISSING")
            else:
                age = now - entry["ts"]
                alive = entry["alive"] and age <= timeout
                state = "ALIVE" if alive else "STALE"
                lines.append(
                    f"@{acc['name']}: {state} | age={age:.1f}s | place={entry['place'] or '-'} | status={entry['status'] or '-'}"
                )
        box.insert("1.0", "\n".join(lines))
        box.configure(state="disabled")

    def _monitor_loop(self) -> None:
        while not self.stop_event.is_set():
            interval = clamp_int(self.settings.get("check_interval_seconds", 15), 5, 300, 15)
            now = time.time()

            folder = str(self.settings.get("script_folder", "")).strip()
            hb_map, hb_path = read_heartbeat_map(folder) if folder else ({}, None)
            hb_timeout = clamp_int(self.settings.get("heartbeat_timeout", 60), 10, 600, 60)
            hb_max_retries = clamp_int(self.settings.get("heartbeat_max_retries", 2), 0, 20, 2)

            global_ar = bool(self.settings.get("auto_rejoin_enabled"))
            cooldown = clamp_int(self.settings.get("rejoin_cooldown_seconds", 60), 0, 3600, 60)
            max_attempts = clamp_int(self.settings.get("rejoin_max_attempts", 0), 0, 1000, 0)

            with self.data_lock:
                accounts_snapshot = list(self.accounts)

            for acc in accounts_snapshot:
                uid = int(acc["id"])
                sess = self._session(uid)
                entry = hb_map.get(acc["name"].lower())
                need_rejoin_reason = None

                if entry:
                    age = now - entry["ts"]
                    if entry["alive"] and age <= hb_timeout:
                        sess["hb_state"] = "ALIVE"
                        sess["hb_seen"] = True
                        sess["hb_retries"] = 0
                    else:
                        sess["hb_state"] = "STALE"
                        if sess["hb_seen"] and sess.get("pid"):
                            sess["hb_retries"] += 1
                            if sess["hb_retries"] > hb_max_retries:
                                need_rejoin_reason = "heartbeat_stale"
                    sess["hb_status"] = entry.get("status", "")
                else:
                    sess["hb_state"] = "MISSING" if hb_path else "N/A"
                    sess["hb_status"] = ""

                if sess.get("pid") and sess.get("launch_ts", 0) > 0:
                    alive_pid = verify_roblox_pid(sess["pid"], sess.get("ctime"))
                    if not alive_pid:
                        sess["pid"] = None
                        sess["hwnd"] = None
                        if self.settings.get("detect_crash"):
                            need_rejoin_reason = "crash"
                    elif (
                        (self.settings.get("detect_disconnect") or self.settings.get("detect_kick"))
                        and (now - sess["launch_ts"]) >= 12.0
                    ):
                        if not sess.get("log_path"):
                            with self.data_lock:
                                used = {s["log_path"] for s in self.sessions.values() if s.get("log_path")}
                            sess["log_path"] = find_session_log_path(sess["launch_ts"], used)
                        ev, new_off = scan_log_for_disconnect_or_kick(
                            sess.get("log_path") or "", sess["launch_ts"], sess.get("log_offset", 0)
                        )
                        sess["log_offset"] = new_off
                        if ev == "kick" and self.settings.get("detect_kick"):
                            need_rejoin_reason = "kick"
                        elif ev == "disconnect" and self.settings.get("detect_disconnect"):
                            need_rejoin_reason = "disconnect"

                self._update_card_subtitle(uid)

                if (
                    need_rejoin_reason
                    and global_ar
                    and acc.get("auto_rejoin", True)
                    and not sess.get("rejoin_pending")
                    and sess.get("place_id")
                    and (now - sess.get("last_rejoin_ts", 0)) >= cooldown
                    and (max_attempts == 0 or sess.get("attempts", 0) < max_attempts)
                ):
                    sess["rejoin_pending"] = True
                    sess["cancel"].clear()
                    threading.Thread(
                        target=self._delayed_rejoin,
                        args=(acc, need_rejoin_reason),
                        daemon=True,
                    ).start()

            ck_int = clamp_int(self.settings.get("cookie_check_interval", 300), 60, 86400, 300)
            if now - self.last_cookie_check_ts >= ck_int:
                self.last_cookie_check_ts = now
                threading.Thread(target=self._check_all_cookies, daemon=True).start()

            wh_int = clamp_int(self.settings.get("webhook_interval_seconds", 300), 30, 86400, 300)
            if (
                self.settings.get("webhook_enabled")
                and is_valid_discord_webhook(self.secrets.get("webhook_url", ""))
                and (now - self.last_webhook_report_ts >= wh_int)
            ):
                self.last_webhook_report_ts = now
                threading.Thread(target=self._send_periodic_webhook, daemon=True).start()

            self.stop_event.wait(interval)

    def _delayed_rejoin(self, acc: dict, reason: str) -> None:
        uid = int(acc["id"])
        sess = self._session(uid)
        delay = clamp_int(self.settings.get("rejoin_delay_seconds", 12), 1, 600, 12)
        self._log(f"Phát hiện {reason} trên @{acc['name']}. Đợi {delay}s để rejoin...")
        cancelled = sess["cancel"].wait(delay)
        if cancelled or self.stop_event.is_set():
            sess["rejoin_pending"] = False
            self._log(f"Đã hủy rejoin @{acc['name']}.")
            return
        if not self.settings.get("auto_rejoin_enabled") or not acc.get("auto_rejoin", True):
            sess["rejoin_pending"] = False
            return
        if sess.get("pid"):
            self._kill_account_sync(acc)
        if not self.settings.get("auto_rejoin_enabled") or not acc.get("auto_rejoin", True):
            sess["rejoin_pending"] = False
            return
        self._queue_launch(
            [acc],
            override_place=sess.get("place_id", ""),
            override_job="" if self.settings.get("rejoin_any_server") else sess.get("job_id", ""),
            reason="rejoin",
        )

    def _check_all_cookies(self) -> None:
        with self.data_lock:
            snap = list(self.accounts)
        for acc in snap:
            if self.stop_event.is_set():
                return
            uid = int(acc["id"])
            sess = self._session(uid)
            try:
                validate_cookie(acc["cookie"])
                sess["cookie_state"] = "Hợp lệ"
            except Exception:
                sess["cookie_state"] = "Hết hạn/Lỗi"
            self._update_card_subtitle(uid)

    def _send_event_webhook(self, title: str, desc: str, color: int = 0x1E88E5) -> None:
        url = self.secrets.get("webhook_url", "")
        if not is_valid_discord_webhook(url):
            return
        send_discord_webhook(url, title, desc, mention=str(self.settings.get("webhook_mention", "")), color=color)

    def _send_periodic_webhook(self) -> None:
        url = self.secrets.get("webhook_url", "")
        if not is_valid_discord_webhook(url):
            return
        lines = []
        if self.settings.get("webhook_include_process_details") and psutil is not None:
            r_pids = list(get_roblox_pids().keys())
            lines.append(f"**Tiến trình Roblox:** {len(r_pids)} tab đang chạy")
            lines.append(f"**Hệ thống:** CPU {psutil.cpu_percent()}% | RAM {psutil.virtual_memory().percent}%")
        if self.settings.get("webhook_include_accounts"):
            lines.append("")
            with self.data_lock:
                snap = list(self.accounts)
            for acc in snap:
                s = self._session(int(acc["id"]))
                lines.append(
                    f"• **@{acc['name']}** | PID: `{s.get('pid') or '-'}` | HB: `{s.get('hb_state')}` | {s.get('hb_status') or ''}"
                )
        png = None
        if self.settings.get("webhook_include_screenshot"):
            hwnds = list(get_roblox_hwnds().keys())
            png = capture_window_png(
                hwnds[0] if hwnds else None,
                fullscreen_fallback=bool(self.settings.get("webhook_fullscreen_fallback")),
            )
        ok, msg = send_discord_webhook(
            url,
            f"{APP_NAME} — Báo cáo định kỳ",
            "\n".join(lines) or "Không có dữ liệu.",
            mention=str(self.settings.get("webhook_mention", "")),
            png_bytes=png,
        )
        if not ok:
            self._log(msg)

    def api_get_status(self) -> dict:
        with self.data_lock:
            count = len(self.accounts)
            auto_ar = bool(self.settings.get("auto_rejoin_enabled"))
        return {
            "app": APP_NAME,
            "accounts_count": count,
            "roblox_tabs": len(get_roblox_pids()),
            "multi_roblox": bool(self.multi_manager.enabled),
            "multi_roblox_hold_event": bool(self.multi_manager.hold_event),
            "auto_rejoin_enabled": auto_ar,
        }

    def api_get_accounts(self) -> list[dict]:
        with self.data_lock:
            snap = list(self.accounts)
        out = []
        for acc in snap:
            s = self._session(int(acc["id"]))
            out.append({
                "id": acc["id"],
                "name": acc["name"],
                "displayName": acc.get("displayName", acc["name"]),
                "auto_rejoin": bool(acc.get("auto_rejoin", True)),
                "pid": s.get("pid"),
                "hb_state": s.get("hb_state"),
                "hb_status": s.get("hb_status"),
                "cookie_state": s.get("cookie_state"),
                "place_id": s.get("place_id"),
            })
        return out

    def api_launch(self, body: dict) -> tuple[bool, str]:
        uid = body.get("id")
        with self.data_lock:
            acc = next((a for a in self.accounts if str(a["id"]) == str(uid)), None)
        if not acc:
            return False, "Không tìm thấy tài khoản."
        place = sanitize_digits(body.get("place_id", ""))
        job = sanitize_job_id(body.get("job_id", ""))
        self._queue_launch([acc], override_place=place, override_job=job, reason="join")
        return True, f"Đã đưa @{acc['name']} vào hàng đợi mở game."

    def api_kill(self, body: dict) -> tuple[bool, str]:
        uid = body.get("id")
        with self.data_lock:
            acc = next((a for a in self.accounts if str(a["id"]) == str(uid)), None)
        if not acc:
            return False, "Không tìm thấy tài khoản."
        return self._kill_account_sync(acc)

    def api_toggle_rejoin(self, body: dict) -> tuple[bool, str]:
        enabled = bool(body.get("enabled", True))
        uid = body.get("id")
        if uid is None:
            self.after(0, lambda: (self.global_rejoin_var.set(enabled), self._on_global_rejoin_toggle()))
            return True, f"Auto Rejoin toàn cục -> {enabled}"
        with self.data_lock:
            acc = next((a for a in self.accounts if str(a["id"]) == str(uid)), None)
        if not acc:
            return False, "Không tìm thấy tài khoản."
        self.after(0, lambda: self._on_account_rejoin_toggle(int(acc["id"]), enabled))
        return True, f"Auto Rejoin @{acc['name']} -> {enabled}"

    def _create_tray_icon(self):
        if pystray is None or Image is None or ImageDraw is None:
            return None
        img = Image.new("RGB", (64, 64), (21, 101, 192))
        drw = ImageDraw.Draw(img)
        drw.rectangle([16, 16, 48, 48], fill=(255, 255, 255))
        menu = pystray.Menu(
            pystray.MenuItem("Hiện cửa sổ", lambda: self.after(0, self._restore_from_tray)),
            pystray.MenuItem("Thoát hẳn", lambda: self.after(0, self._real_exit)),
        )
        return pystray.Icon(APP_NAME, img, APP_NAME, menu)

    def _restore_from_tray(self) -> None:
        if self.tray_icon:
            try:
                self.tray_icon.stop()
            except Exception:
                pass
            self.tray_icon = None
        self.deiconify()
        self.lift()

    def _on_window_close(self) -> None:
        if self.settings.get("minimize_to_tray") and pystray is not None:
            self.withdraw()
            self.tray_icon = self._create_tray_icon()
            if self.tray_icon:
                threading.Thread(target=self.tray_icon.run, daemon=True).start()
                return
        self._real_exit()

    def _real_exit(self) -> None:
        self.stop_event.set()
        with self.data_lock:
            for sess in self.sessions.values():
                sess["cancel"].set()
        self.api_server.stop()
        if self.tray_icon:
            try:
                self.tray_icon.stop()
            except Exception:
                pass
        self.multi_manager.disable()
        self.instance_guard.release()
        self.destroy()


def main():
    settings, _ = load_settings_and_secrets()
    guard = InstanceGuard()
    if settings.get("instance_guard_enabled", True):
        if not guard.acquire():
            root = tk.Tk()
            root.withdraw()
            messagebox.showinfo(APP_NAME, f"{APP_NAME} đang chạy sẵn trên máy của bạn.")
            root.destroy()
            return
    app = SafeRBXManagerApp(guard)
    app.mainloop()


if __name__ == "__main__":
    main()

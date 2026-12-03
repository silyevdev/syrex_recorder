"""
SYREX REC — Windows Screen Recorder (Portable)
Video: ffmpeg (ddagrab for games, with fallback to gdigrab)
System / App Audio: WASAPI Process Loopback (Windows 10 21H2+ & 11) — pure ctypes
UI: Frameless Neon Portrait 2-tab interface (Home · Settings)
    Default language: English (with live English / Persian switch), 5 neon themes, Dark/Light mode.
"""
import collections
import colorsys
import ctypes
import datetime
import glob
import io
import json
import math
import os
import re
import shutil
import socket
import subprocess
import struct
import sys
import threading
import time
import uuid
import wave
from ctypes import (POINTER, Structure, byref, c_int, c_long, c_longlong,
                    c_ubyte, c_uint32, c_uint64, c_ulong, c_ushort, c_void_p, c_wchar_p)
from string import Template

from PySide6.QtCore import QObject, QPoint, QPointF, QRect, QRectF, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import (QBrush, QColor, QConicalGradient, QDesktopServices, QFont,
                           QFontDatabase, QIcon, QLinearGradient, QPainter, QPainterPath,
                           QPen, QPixmap, QPolygonF, QRadialGradient)
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QCheckBox, QColorDialog, QComboBox, QFileDialog, QFrame,
    QHBoxLayout, QLabel, QPushButton, QScrollArea, QSizePolicy, QStackedWidget,
    QToolTip, QVBoxLayout, QWidget,
)

IS_WIN = sys.platform == "win32"

if IS_WIN:
    from ctypes import WINFUNCTYPE, wintypes
else:
    WINFUNCTYPE = ctypes.CFUNCTYPE
    wintypes = None

try:
    import winsound
except ImportError:  # pragma: no cover
    winsound = None

NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def app_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


APP_DIR = app_dir()


def _writable(d):
    try:
        os.makedirs(d, exist_ok=True)
        t = os.path.join(d, ".w")
        with open(t, "w") as f:
            f.write("1")
        os.remove(t)
        return True
    except Exception:
        return False


# Portable / writable install dir: alongside app | Program Files install: AppData + Videos folder
if _writable(APP_DIR):
    DATA_DIR = APP_DIR
    DEFAULT_OUT = os.path.join(APP_DIR, "Recordings")
else:
    DATA_DIR = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "SyrexRec")
    DEFAULT_OUT = os.path.join(os.path.expanduser("~"), "Videos", "SYREX REC")
    os.makedirs(DATA_DIR, exist_ok=True)
SETTINGS_PATH = os.path.join(DATA_DIR, "settings.json")


def find_ffmpeg():
    cands = []
    try:
        with open(SETTINGS_PATH, encoding="utf-8") as f:
            cands.append(json.load(f).get("ffmpeg") or "")
    except Exception:
        pass
    bases = [APP_DIR, getattr(sys, "_MEIPASS", None), os.path.join(APP_DIR, "_internal"),
             os.path.join(APP_DIR, "ffmpeg"), os.path.join(APP_DIR, "bin"), os.getcwd()]
    cands += [os.path.join(b, "ffmpeg.exe") for b in bases if b]
    local = os.environ.get("LOCALAPPDATA")
    if local:
        cands.append(os.path.join(local, "SYREX REC", "ffmpeg.exe"))
    for p in cands:
        if p and os.path.isfile(p):
            return p
    return shutil.which("ffmpeg")


FFMPEG = find_ffmpeg()


def load_logo(px):
    for base in (getattr(sys, "_MEIPASS", APP_DIR), APP_DIR):
        p = os.path.join(base, "logo.png")
        if os.path.isfile(p):
            pm = QPixmap(p)
            if not pm.isNull():
                return pm.scaled(px * 2, px * 2, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    return None


_ASSET_CACHE = {}


def load_asset_pixmap(rel_path):
    """Load an image asset from the bundle or app directory with in-memory caching."""
    if rel_path in _ASSET_CACHE:
        return _ASSET_CACHE[rel_path]
    for base in (getattr(sys, "_MEIPASS", APP_DIR), APP_DIR):
        p = os.path.join(base, rel_path)
        if os.path.isfile(p):
            pm = QPixmap(p)
            if not pm.isNull():
                _ASSET_CACHE[rel_path] = pm
                return pm
    _ASSET_CACHE[rel_path] = None
    return None


APP_FONT_FAMILY = "Segoe UI"
BUNDLED_FONTS = (
    "Peyda Light.ttf",
    "Peyda Regular.ttf",
    "Peyda Medium.ttf",
    "Peyda Semi Bold.ttf",
    "Peyda Bold.ttf",
    "Peyda Extra Bold.ttf",
    "Peyda Black.ttf",
)


def load_app_fonts():
    """Register all 7 bundled Peyda weights and return the number actually loaded."""
    global APP_FONT_FAMILY
    for base in (getattr(sys, "_MEIPASS", APP_DIR), APP_DIR):
        folder = os.path.join(base, "fonts")
        if not os.path.isdir(folder):
            continue
        loaded = 0
        for filename in BUNDLED_FONTS:
            path = os.path.join(folder, filename)
            if not os.path.isfile(path):
                continue
            font_id = QFontDatabase.addApplicationFont(path)
            if font_id < 0:
                continue
            loaded += 1
            families = QFontDatabase.applicationFontFamilies(font_id)
            if filename == "Peyda Regular.ttf" and families:
                APP_FONT_FAMILY = families[0]
        if loaded:
            return loaded
    return 0


def active_font_family(_lang="en"):
    return APP_FONT_FAMILY


def make_icon():
    for base in (getattr(sys, "_MEIPASS", APP_DIR), APP_DIR):
        p = os.path.join(base, "icon.ico")
        if os.path.isfile(p):
            return QIcon(p)
    pm = QPixmap(256, 256)
    pm.fill(Qt.transparent)
    q = QPainter(pm)
    q.setRenderHint(QPainter.Antialiasing)
    q.setBrush(QColor("#0a0514"))
    q.setPen(QPen(QColor("#3d1c70"), 3))
    q.drawRoundedRect(10, 10, 236, 236, 58, 58)
    q.setBrush(Qt.NoBrush)
    q.setPen(QPen(QColor("#a855f7"), 18))
    q.drawEllipse(52, 52, 152, 152)
    q.setPen(Qt.NoPen)
    q.setBrush(QColor("#a855f7"))
    q.drawEllipse(92, 92, 72, 72)
    q.end()
    return QIcon(pm)


# ───────────────────────── زبان‌ها (انگلیسی پیش‌فرض + فارسی) ─────────────────────────
STRINGS = {
    "en": dict(
        nav_home="Home",
        nav_audio="Audio & Save",
        nav_settings="Settings",
        page_audio="Audio & Save",
        page_settings="Settings",
        tip_theme_mode="Dark / Light mode",
        tip_back="Back to Home",
        tip_min="Minimize",
        tip_close="Close",
        tip_lang="Switch Language (English / فارسی)",
        tip_refresh_win="Refresh window list",
        tip_refresh_app="Refresh app list",
        quick_settings="Quick Settings",
        resolution="Resolution",
        fps="Frame Rate (FPS)",
        capture_mode="Capture · Audio · Save",
        cap_full="Full Screen",
        cap_win="Window",
        cap_reg="Custom Region",
        tip_cap_full="Full Screen\nRecords the entire active display.",
        tip_cap_win="Window\nRecords a single window (bounds lock when recording starts).",
        tip_cap_reg="Custom Region\nClick to drag and select a screen area (bounds lock on start).",
        tip_cap_reg_sel="Custom Region ({reg})\nClick again to re-select the screen area.",
        region_none="Not selected",
        region_fmt="{w}×{h} · Display {mon}",
        win_auto="Auto — active window when recording starts",
        app_auto="Auto — active app when recording starts",
        btn_start="Start Recording",
        btn_stop="Stop Recording",
        btn_cancel="{n}   (Cancel)",
        btn_pick_ffmpeg="Select ffmpeg.exe",
        ring_ready="START",
        ring_rec="STOP",
        ring_rec_sz="STOP",
        ring_count="{n}…",
        ring_saving="STOP",
        ring_saved="START",
        ring_reconn="STOP",
        ring_audio_warn="STOP",
        ring_err="START",
        hint_hk="Press {hk} to start/stop  ·  works even in games",
        hint_hk_fallback="Press {hk} to start/stop  ({orig} used by another app)",
        hint_hk_busy="⚠ {hk} is used by another app — pick another key in Settings",
        status_no_ffmpeg="ffmpeg.exe not found — click Start to locate it",
        status_bad_ffmpeg="⚠ Selected file is not a valid ffmpeg binary",
        status_recording="Recording…",
        status_rec_sz="● Recording  ·  {sz}{extra}",
        status_restarts="  ·  {n} reconnect(s)",
        status_reconn="⚠ Capture interrupted briefly; reconnecting…",
        status_audio_warn="● Video recording continues · ⚠ Audio: {err}",
        status_saving="Saving recording…",
        status_saved="✓ Saved  ·  {name}  ·  {sz}",
        status_saved_restarts="\n⚠ Capture reconnected {n} time(s)\nReason: {reason}",
        status_saved_audio_err="\n⚠ Audio not captured: {err}",
        status_failed="⚠ Recording failed: {err}",
        status_start_failed="⚠ Could not start recording: {err}",
        status_mkdir_err="⚠ Could not create output folder",
        err_no_region="No region selected — click the Custom Region icon first",
        err_no_win="Target window not found — select one or use the hotkey inside it",
        err_win_min="Selected window is minimized",
        err_win_gone="Selected window no longer exists — refresh the list",
        err_win_small="Selected window is too small",
        err_app_target="Target application could not be detected",
        audio_sec="Display & Encoder Info",
        audio_sys="System Audio",
        audio_app="App / Game Audio",
        audio_mic="Microphone",
        mic_searching="Searching for devices…",
        mic_none="No microphone found",
        audio_quality="Audio Quality",
        save_sec="Save Path & Display",
        active_display="Active Display",
        display_item="Display {i}  ({w}×{h})",
        save_folder_lbl="Recordings Folder",
        btn_change_dir="Change Folder",
        btn_open_dir="Open Folder",
        dlg_pick_dir="Select Output Folder",
        dlg_pick_ffmpeg="Select ffmpeg.exe",
        enc_active="Active Encoder: {enc}",
        hk_summary="Hotkey: {hk}  ·  Format: {fmt}",
        hk_sec="Start / Stop Hotkey (works even in games)",
        hk_note="Letters require Ctrl or Alt modifier.",
        beh_sec="App Behavior",
        opt_count="3-second countdown before recording (button)",
        opt_min="Minimize window while recording",
        opt_beep="Short beep on start and stop",
        opt_cursor="Show mouse cursor in video",
        enc_sec="Encoder",
        enc_auto="Auto (best available)",
        fmt_sec="File Format",
        fmt_mp4="MP4 — Most compatible",
        fmt_mkv="MKV — Safer against crashes or power loss",
        color_sec="Video Color",
        color_709="Standard — BT.709 (Recommended)",
        color_full="Full Range (PC)",
        color_dark="Darker — Compensate bright capture",
        sup_sec="Support the Creator",
        sup_text="SYREX REC is free. If you find it useful, help support its continued development ❤",
        overlay_hint="Drag with mouse to select region   ·   Esc = Cancel",
        mod_none="None",
        enc_nvenc="NVIDIA NVENC (GPU)",
        enc_amf="AMD AMF (GPU)",
        enc_qsv="Intel QuickSync (CPU)",
        enc_x264="x264 (CPU)",
        th_wine="Neon Wine",
        th_cyber="Neon Green",
        th_ocean="Neon Ocean",
        th_violet="Neon Violet",
        th_amber="Neon Amber",
        th_custom="Custom Color",
        theme_sec="Theme Color",
        pick_theme_color="Choose Custom Theme Color",
        ov_sec="Game Performance Overlay",
        ov_sub="Frosted glass HUD · GPU, VRAM, CPU & RAM",
        ov_enable="Show HUD overlay while recording",
        ov_capture="Include HUD in video & screenshots",
        ov_lock="Lock HUD (click-through in games)",
        ov_pos="HUD Position",
        ov_tl="Top Left",
        ov_tc="Top Center",
        ov_tr="Top Right",
        ov_bl="Bottom Left",
        ov_br="Bottom Right",
        ov_style="Display Style",
        ov_st_card="Detailed Card (Full Specs)",
        ov_st_bar="Horizontal Top Strip",
        ov_st_mini="Compact Minimal Card",
        ov_preview="Preview HUD",
        ov_preview_hide="Hide Preview",
    ),
    "fa": dict(
        nav_home="خانه",
        nav_audio="صدا و ذخیره",
        nav_settings="تنظیمات",
        page_audio="صدا و ذخیره",
        page_settings="تنظیمات",
        tip_theme_mode="حالت تیره / روشن",
        tip_back="بازگشت به خانه",
        tip_min="کمینه کردن",
        tip_close="بستن",
        tip_lang="تغییر زبان (English / فارسی)",
        tip_refresh_win="بروزرسانی لیست پنجره‌ها",
        tip_refresh_app="بروزرسانی لیست برنامه‌ها",
        quick_settings="تنظیمات سریع",
        resolution="رزولوشن",
        fps="نرخ فریم (FPS)",
        capture_mode="ضبط · صدا · مسیر ذخیره",
        cap_full="تمام صفحه",
        cap_win="یک پنجره",
        cap_reg="ناحیه‌ی دلخواه",
        tip_cap_full="تمام صفحه\nکل نمایشگر فعال را ضبط می‌کند.",
        tip_cap_win="یک پنجره\nفقط یک پنجره را ضبط می‌کند (موقعیت هنگام شروع ضبط قفل می‌شود).",
        tip_cap_reg="ناحیه‌ی دلخواه\nبرای انتخاب محدوده روی صفحه کلیک کنید (موقعیت هنگام شروع قفل می‌شود).",
        tip_cap_reg_sel="ناحیه‌ی دلخواه ({reg})\nبرای انتخاب مجدد محدوده دوباره کلیک کنید.",
        region_none="انتخاب نشده",
        region_fmt="{w}×{h} · نمایشگر {mon}",
        win_auto="خودکار — پنجره‌ی فعال هنگام شروع ضبط",
        app_auto="خودکار — برنامه‌ی فعال هنگام شروع ضبط",
        btn_start="شروع ضبط",
        btn_stop="توقف ضبط",
        btn_cancel="{n}   (لغو)",
        btn_pick_ffmpeg="انتخاب فایل ffmpeg.exe",
        ring_ready="START",
        ring_rec="STOP",
        ring_rec_sz="STOP",
        ring_count="{n}…",
        ring_saving="STOP",
        ring_saved="START",
        ring_reconn="STOP",
        ring_audio_warn="STOP",
        ring_err="START",
        hint_hk="کلید {hk} شروع/توقف می‌کند  ·  حتی داخل بازی",
        hint_hk_fallback="کلید {hk} شروع/توقف می‌کند ({orig} در اختیار برنامه‌ی دیگر بود)",
        hint_hk_busy="⚠ کلید {hk} در اختیار برنامه‌ی دیگری است؛ از تنظیمات عوضش کن",
        status_no_ffmpeg="ffmpeg.exe پیدا نشد؛ برای انتخاب روی دکمه بزن",
        status_bad_ffmpeg="⚠ این فایل یک ffmpeg معتبر نیست",
        status_recording="در حال ضبط…",
        status_rec_sz="\u200f● در حال ضبط  ·  \u200e{sz}\u200f{extra}",
        status_restarts="  ·  {n} بار وصل‌شدن مجدد",
        status_reconn="⚠ ضبط لحظه‌ای قطع شد؛ در حال اتصال دوباره…",
        status_audio_warn="● ضبط تصویر ادامه دارد · ⚠ صدا: {err}",
        status_saving="در حال ذخیره‌سازی…",
        status_saved="✔ ذخیره شد  ·  {name}  ·  {sz}",
        status_saved_restarts="\n⚠ ضبط {n} بار قطع شد و خودکار ادامه پیدا کرد\nعلت: {reason}",
        status_saved_audio_err="\n⚠ صدا ضبط نشد: {err}",
        status_failed="⚠ ضبط ناموفق بود: {err}",
        status_start_failed="⚠ ضبط شروع نشد: {err}",
        status_mkdir_err="⚠ ساخت پوشه‌ی ذخیره ممکن نشد",
        err_no_region="ناحیه‌ای انتخاب نشده؛ ابتدا روی آیکن ناحیه‌ی دلخواه کلیک کنید",
        err_no_win="پنجره‌ی هدف مشخص نشد؛ از لیست انتخاب کن یا داخل پنجره با کلید میانبر شروع کن",
        err_win_min="پنجره‌ی انتخابی مینیمایز است",
        err_win_gone="پنجره دیگر وجود ندارد؛ لیست را بروزرسانی کن",
        err_win_small="اندازه‌ی پنجره خیلی کوچک است",
        err_app_target="برنامه‌ی هدف مشخص نشد",
        audio_sec="نمایشگر و اطلاعات انکودر",
        audio_sys="صدای سیستم",
        audio_app="صدای برنامه / بازی",
        audio_mic="میکروفون",
        mic_searching="در حال یافتن دستگاه‌ها…",
        mic_none="میکروفونی پیدا نشد",
        audio_quality="کیفیت صدا",
        save_sec="مسیر ذخیره و نمایشگر",
        active_display="نمایشگر فعال",
        display_item="نمایشگر {i}  ({w}×{h})",
        save_folder_lbl="پوشه‌ی ذخیره‌سازی ویدیوها",
        btn_change_dir="تغییر پوشه",
        btn_open_dir="باز کردن پوشه",
        dlg_pick_dir="پوشه‌ی ذخیره",
        dlg_pick_ffmpeg="فایل ffmpeg.exe را انتخاب کن",
        enc_active="\u200fانکودر فعال: {enc}",
        hk_summary="\u200fکلید میانبر فعلی: \u200e{hk}\u200f  ·  فرمت: \u200e{fmt}",
        hk_sec="کلید میانبر شروع / توقف (کار می‌کند حتی در حال بازی)",
        hk_note="حروف فقط همراه Ctrl یا Alt قابل استفاده‌اند.",
        beh_sec="رفتار برنامه",
        opt_count="شمارش ۳ثانیه‌ای قبل از شروع ضبط (با دکمه)",
        opt_min="مینیمایز شدن پنجره هنگام ضبط",
        opt_beep="بوق کوتاه موقع شروع و پایان",
        opt_cursor="نمایش اشاره‌گر ماوس در ویدیو",
        enc_sec="انکودر",
        enc_auto="خودکار (بهترین گزینه‌ی موجود)",
        fmt_sec="فرمت فایل",
        fmt_mp4="MP4 — سازگارترین",
        fmt_mkv="MKV — امن‌تر در برابر کرش یا قطع برق",
        color_sec="رنگ ویدیو",
        color_709="استاندارد — BT.709 — پیشنهادی",
        color_full="فول‌رنج (PC)",
        color_dark="تیره‌تر — جبران روشن‌ضبط‌شدن",
        sup_sec="حمایت از سازنده",
        sup_text="SYREX REC رایگانه. اگه به دردت خورد، با حمایتت به ادامه‌ی توسعه‌اش کمک کن ❤",
        overlay_hint="ناحیه‌ی ضبط را با ماوس بکش   ·   Esc = لغو",
        mod_none="بدون",
        enc_nvenc="NVIDIA NVENC (کارت گرافیک)",
        enc_amf="AMD AMF (کارت گرافیک)",
        enc_qsv="Intel QuickSync (پردازنده)",
        enc_x264="x264 (پردازنده)",
        th_wine="شرابی نئونی",
        th_cyber="سبز نئونی",
        th_ocean="آبی نئونی",
        th_violet="بنفش نئونی",
        th_amber="کهربایی نئونی",
        th_custom="رنگ دلخواه",
        theme_sec="رنگ تم",
        pick_theme_color="انتخاب رنگ دلخواه تم",
        ov_sec="اورلی عملکرد سیستم در بازی",
        ov_sub="شیشه‌مات · دما، مصرف، فن و حافظه گرافیکی",
        ov_enable="نمایش اورلی شیشه‌مات هنگام ضبط",
        ov_capture="نمایش اورلی در ویدیو و اسکرین‌شات",
        ov_lock="قفل اورلی (عبور کلیک ماوس در بازی)",
        ov_pos="محل نمایش اورلی",
        ov_tl="بالا چپ",
        ov_tc="وسط بالا",
        ov_tr="بالا راست",
        ov_bl="پایین چپ",
        ov_br="پایین راست",
        ov_style="مدل نمایش اورلی",
        ov_st_card="کارت کامل شیشه‌مات",
        ov_st_bar="نوار افقی بالای صفحه",
        ov_st_mini="حالت فشرده مینیمال",
        ov_preview="پیش‌نمایش اورلی",
        ov_preview_hide="بستن پیش‌نمایش",
    ),
}


# ───────────────────────── تم‌ها ─────────────────────────
THEMES = {
    "wine": dict(
        dark=True, bg="#0b0408", bg2="#160710", card="#150a10", card2="#210f19",
        border="#4a1930", border_hi="#ff4d7d", text="#fff0f5", muted="#a87989",
        accent="#ff2e63", accent2="#ff6b93", wine="#8f1038",
        accent_text="#ffffff", warn="#ffb454", ok="#2ee58a", rec="#ff2e63",
    ),
    "cyber": dict(
        dark=True, bg="#050b09", bg2="#091812", card="#0b1512", card2="#11221c",
        border="#194433", border_hi="#4eff9e", text="#e4fff0", muted="#71a08c",
        accent="#22e58b", accent2="#68ffb8", wine="#0d7a47",
        accent_text="#031a0e", warn="#ffb454", ok="#2ee58a", rec="#ff3b5c",
    ),
    "ocean": dict(
        dark=True, bg="#050912", bg2="#091529", card="#0b1322", card2="#111e34",
        border="#1b3c68", border_hi="#49d1ff", text="#e8f6ff", muted="#7498b5",
        accent="#1cb5ff", accent2="#66d4ff", wine="#0d52a8",
        accent_text="#001324", warn="#ffb454", ok="#2ee58a", rec="#ff3b5c",
    ),
    "violet": dict(
        dark=True, bg="#080414", bg2="#14082b", card="#130b26", card2="#1d1138",
        border="#3b206e", border_hi="#b86bff", text="#f5efff", muted="#9a86be",
        accent="#9d4edd", accent2="#c77dff", wine="#5a189a",
        accent_text="#ffffff", warn="#ffb454", ok="#2ee58a", rec="#ff3b6b",
    ),
    "amber": dict(
        dark=True, bg="#0d0803", bg2="#1c1106", card="#180f07", card2="#24170b",
        border="#4f3112", border_hi="#ffb74d", text="#fff4e3", muted="#b3926b",
        accent="#ff9800", accent2="#ffc14d", wine="#a64b00",
        accent_text="#1c0d00", warn="#ffd166", ok="#2ee58a", rec="#ff3b5c",
    ),
}
THEME_ORDER = ["wine", "cyber", "ocean", "violet", "amber"]


def _hls_hex(h, l, sat):
    r, g, b = colorsys.hls_to_rgb(h, l, sat)
    return "#%02x%02x%02x" % (round(r * 255), round(g * 255), round(b * 255))


_LIGHT = {}


def _norm_hex(color_hex, fallback="#ec4899"):
    c = QColor(str(color_hex or ""))
    return c.name() if c.isValid() else fallback


def _custom_theme(hex_color, light):
    """Generate a cohesive dark or light neon theme from any user-picked #RRGGBB color."""
    hx = _norm_hex(hex_color)
    a = hx.lstrip("#")
    r, g, b = (int(a[i:i + 2], 16) / 255.0 for i in (0, 2, 4))
    h, l, sat = colorsys.rgb_to_hls(r, g, b)
    s_bg = min(sat, 0.55) if sat >= 0.08 else 0.05

    if not light:
        acc_l = min(max(l, 0.44), 0.62)
        acc_s = max(sat, 0.12)
        acc_hex = _hls_hex(h, acc_l, acc_s)
        acc2_hex = _hls_hex(h, min(acc_l + 0.14, 0.78), min(acc_s + 0.06, 1.0))
        ac = QColor(acc_hex)
        lum = 0.299 * ac.redF() + 0.587 * ac.greenF() + 0.114 * ac.blueF()
        return dict(
            dark=True,
            bg=_hls_hex(h, 0.042, min(s_bg * 1.1, 0.60)),
            bg2=_hls_hex(h, 0.075, min(s_bg * 1.15, 0.65)),
            card=_hls_hex(h, 0.068, min(s_bg * 1.05, 0.55)),
            card2=_hls_hex(h, 0.108, min(s_bg * 1.0, 0.52)),
            border=_hls_hex(h, 0.23, min(s_bg * 1.1, 0.58)),
            border_hi=acc2_hex,
            text=_hls_hex(h, 0.96, min(s_bg * 0.4, 0.25)),
            muted=_hls_hex(h, 0.62, min(s_bg * 0.6, 0.28)),
            accent=acc_hex,
            accent2=acc2_hex,
            wine=_hls_hex(h, 0.30, min(acc_s, 0.80)),
            accent_text="#0a0612" if lum > 0.62 else "#ffffff",
            warn="#ffb454",
            ok="#2ee58a",
            rec="#ff3b5c",
        )

    acc_l = min(max(l, 0.36), 0.48)
    acc_s = max(sat, 0.15)
    acc_hex = _hls_hex(h, acc_l, acc_s)
    acc2_hex = _hls_hex(h, min(acc_l + 0.11, 0.58), min(acc_s + 0.05, 0.95))
    return dict(
        dark=False,
        bg=_hls_hex(h, 0.96, min(s_bg, 0.45)),
        bg2=_hls_hex(h, 0.92, min(s_bg, 0.50)),
        card="#ffffff",
        card2=_hls_hex(h, 0.945, min(s_bg, 0.45)),
        border=_hls_hex(h, 0.84, min(s_bg, 0.38)),
        border_hi=_hls_hex(h, 0.52, min(acc_s, 0.78)),
        text=_hls_hex(h, 0.12, min(s_bg, 0.45)),
        muted=_hls_hex(h, 0.42, min(s_bg * 0.6, 0.20)),
        accent=acc_hex,
        accent2=acc2_hex,
        wine=_hls_hex(h, 0.34, min(acc_s, 0.72)),
        accent_text="#ffffff",
        warn="#b45309",
        ok="#16a34a",
        rec="#e11d48",
    )


def make_theme(key, light, custom_hex="#ec4899"):
    """Build light variant or custom-color theme dynamically."""
    if key == "custom":
        return _custom_theme(custom_hex, light)
    if key not in THEMES:
        key = "violet"
    if not light:
        return THEMES[key]
    if key not in _LIGHT:
        a = THEMES[key]["accent"].lstrip("#")
        h, l, sat = colorsys.rgb_to_hls(*(int(a[i:i + 2], 16) / 255 for i in (0, 2, 4)))
        _LIGHT[key] = dict(
            dark=False,
            bg=_hls_hex(h, 0.96, 0.45),
            bg2=_hls_hex(h, 0.92, 0.50),
            card="#ffffff",
            card2=_hls_hex(h, 0.945, 0.45),
            border=_hls_hex(h, 0.84, 0.38),
            border_hi=_hls_hex(h, 0.52, 0.78),
            text=_hls_hex(h, 0.12, 0.45),
            muted=_hls_hex(h, 0.42, 0.20),
            accent=_hls_hex(h, min(l, 0.45), max(sat, 0.75)),
            accent2=_hls_hex(h, min(l + 0.10, 0.56), max(sat, 0.78)),
            wine=_hls_hex(h, 0.34, 0.72),
            accent_text="#ffffff",
            warn="#b45309",
            ok="#16a34a",
            rec="#e11d48",
        )
    return _LIGHT[key]


# ───────────────────────── آیکن‌های وکتور باکیفیت (HiDPI) ─────────────────────────
def _pm(size=24, height=None):
    h = size if height is None else height
    pm = QPixmap(int(round(size * 2)), int(round(h * 2)))
    pm.setDevicePixelRatio(2.0)
    pm.fill(Qt.transparent)
    return pm


def _pen(color, w=1.8, cap=Qt.RoundCap, join=Qt.RoundJoin):
    p = QPen(QColor(color), w)
    p.setCapStyle(cap)
    p.setJoinStyle(join)
    return p


def vec_icon(kind, color="#ffffff", size=20, accent=None):
    pm = _pm(size)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    s = float(size)
    c = QColor(color)
    ac = QColor(accent or color)

    if kind == "moon":
        p.setPen(Qt.NoPen)
        p.setBrush(c)
        outer = QPainterPath()
        outer.addEllipse(QPointF(s * 0.50, s * 0.50), s * 0.34, s * 0.34)
        cut = QPainterPath()
        cut.addEllipse(QPointF(s * 0.64, s * 0.42), s * 0.28, s * 0.28)
        p.drawPath(outer.subtracted(cut))

    elif kind == "sun":
        p.setPen(_pen(c, 1.8))
        p.setBrush(c)
        p.drawEllipse(QPointF(s * 0.5, s * 0.5), s * 0.18, s * 0.18)
        for deg in range(0, 360, 45):
            rad = math.radians(deg)
            p.drawLine(
                QPointF(s * 0.5 + math.cos(rad) * s * 0.28, s * 0.5 + math.sin(rad) * s * 0.28),
                QPointF(s * 0.5 + math.cos(rad) * s * 0.39, s * 0.5 + math.sin(rad) * s * 0.39),
            )

    elif kind == "back":
        p.setPen(_pen(c, 2.2))
        p.drawLine(QPointF(s * 0.60, s * 0.24), QPointF(s * 0.36, s * 0.50))
        p.drawLine(QPointF(s * 0.36, s * 0.50), QPointF(s * 0.60, s * 0.76))

    elif kind == "min":
        p.setPen(_pen(c, 2.0))
        p.drawLine(QPointF(s * 0.26, s * 0.56), QPointF(s * 0.74, s * 0.56))

    elif kind == "close":
        p.setPen(_pen(c, 2.0))
        p.drawLine(QPointF(s * 0.28, s * 0.28), QPointF(s * 0.72, s * 0.72))
        p.drawLine(QPointF(s * 0.72, s * 0.28), QPointF(s * 0.28, s * 0.72))

    elif kind == "gear":
        cx, cy = s * 0.5, s * 0.5
        path = QPainterPath()
        teeth = 8
        r_out, r_in = s * 0.42, s * 0.30
        pts = []
        for i in range(teeth * 2):
            ang = math.radians(i * 180.0 / teeth - 90)
            r = r_out if i % 2 == 0 else r_in
            pts.append(QPointF(cx + math.cos(ang) * r, cy + math.sin(ang) * r))
        path.addPolygon(QPolygonF(pts))
        path.closeSubpath()
        hole = QPainterPath()
        hole.addEllipse(QPointF(cx, cy), s * 0.14, s * 0.14)
        p.setPen(Qt.NoPen)
        p.setBrush(c)
        p.drawPath(path.subtracted(hole))

    elif kind == "home":
        path = QPainterPath()
        path.moveTo(s * 0.50, s * 0.16)
        path.lineTo(s * 0.84, s * 0.46)
        path.lineTo(s * 0.75, s * 0.46)
        path.lineTo(s * 0.75, s * 0.82)
        path.lineTo(s * 0.58, s * 0.82)
        path.lineTo(s * 0.58, s * 0.60)
        path.lineTo(s * 0.42, s * 0.60)
        path.lineTo(s * 0.42, s * 0.82)
        path.lineTo(s * 0.25, s * 0.82)
        path.lineTo(s * 0.25, s * 0.46)
        path.lineTo(s * 0.16, s * 0.46)
        path.closeSubpath()
        p.setPen(Qt.NoPen)
        p.setBrush(c)
        p.drawPath(path)

    elif kind == "audio":
        p.setPen(_pen(c, 2.3))
        bars = [(0.22, 0.36, 0.64), (0.36, 0.22, 0.78), (0.50, 0.16, 0.84),
                (0.64, 0.26, 0.74), (0.78, 0.38, 0.62)]
        for x, y1, y2 in bars:
            p.drawLine(QPointF(s * x, s * y1), QPointF(s * x, s * y2))

    elif kind == "monitor":
        p.setPen(_pen(c, 1.7))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(QRectF(s * 0.14, s * 0.18, s * 0.72, s * 0.48), 2.5, 2.5)
        p.drawLine(QPointF(s * 0.50, s * 0.66), QPointF(s * 0.50, s * 0.80))
        p.drawLine(QPointF(s * 0.32, s * 0.80), QPointF(s * 0.68, s * 0.80))

    elif kind == "window":
        p.setPen(_pen(c, 1.7))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(QRectF(s * 0.15, s * 0.20, s * 0.70, s * 0.60), 3.0, 3.0)
        p.drawLine(QPointF(s * 0.16, s * 0.38), QPointF(s * 0.84, s * 0.38))
        p.setPen(Qt.NoPen)
        p.setBrush(c)
        for dx in (0.28, 0.39):
            p.drawEllipse(QPointF(s * dx, s * 0.29), s * 0.035, s * 0.035)

    elif kind == "crop":
        pen = _pen(c, 1.7)
        pen.setStyle(Qt.DashLine)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(QRectF(s * 0.18, s * 0.18, s * 0.64, s * 0.64), 2.5, 2.5)

    elif kind == "layers":
        p.setPen(_pen(c, 1.6))
        p.setBrush(Qt.NoBrush)
        poly = QPolygonF([
            QPointF(s * 0.50, s * 0.16), QPointF(s * 0.84, s * 0.35),
            QPointF(s * 0.50, s * 0.54), QPointF(s * 0.16, s * 0.35),
        ])
        p.drawPolygon(poly)
        p.drawLine(QPointF(s * 0.18, s * 0.54), QPointF(s * 0.50, s * 0.71))
        p.drawLine(QPointF(s * 0.50, s * 0.71), QPointF(s * 0.82, s * 0.54))
        p.drawLine(QPointF(s * 0.18, s * 0.69), QPointF(s * 0.50, s * 0.85))
        p.drawLine(QPointF(s * 0.50, s * 0.85), QPointF(s * 0.82, s * 0.69))

    elif kind == "keyboard":
        p.setPen(_pen(c, 1.7))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(QRectF(s * 0.10, s * 0.26, s * 0.80, s * 0.48), 3.0, 3.0)
        p.setPen(Qt.NoPen)
        p.setBrush(c)
        for row_y in (0.38, 0.50):
            for x in (0.20, 0.33, 0.46, 0.59, 0.72):
                p.drawRoundedRect(QRectF(s * x, s * row_y, s * 0.08, s * 0.07), 1.0, 1.0)
        p.drawRoundedRect(QRectF(s * 0.30, s * 0.62, s * 0.40, s * 0.06), 1.0, 1.0)

    elif kind == "bolt":
        path = QPainterPath()
        path.moveTo(s * 0.56, s * 0.12)
        path.lineTo(s * 0.24, s * 0.54)
        path.lineTo(s * 0.48, s * 0.54)
        path.lineTo(s * 0.42, s * 0.88)
        path.lineTo(s * 0.76, s * 0.44)
        path.lineTo(s * 0.52, s * 0.44)
        path.closeSubpath()
        p.setPen(Qt.NoPen)
        p.setBrush(c)
        p.drawPath(path)

    elif kind == "chip":
        p.setPen(_pen(c, 1.6))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(QRectF(s * 0.26, s * 0.26, s * 0.48, s * 0.48), 2.5, 2.5)
        p.setBrush(ac)
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(QRectF(s * 0.38, s * 0.38, s * 0.24, s * 0.24), 1.5, 1.5)
        p.setPen(_pen(c, 1.5))
        for t in (0.36, 0.50, 0.64):
            p.drawLine(QPointF(s * t, s * 0.12), QPointF(s * t, s * 0.24))
            p.drawLine(QPointF(s * t, s * 0.76), QPointF(s * t, s * 0.88))
            p.drawLine(QPointF(s * 0.12, s * t), QPointF(s * 0.24, s * t))
            p.drawLine(QPointF(s * 0.76, s * t), QPointF(s * 0.88, s * t))

    elif kind == "file":
        path = QPainterPath()
        path.moveTo(s * 0.24, s * 0.14)
        path.lineTo(s * 0.58, s * 0.14)
        path.lineTo(s * 0.78, s * 0.34)
        path.lineTo(s * 0.78, s * 0.86)
        path.lineTo(s * 0.24, s * 0.86)
        path.closeSubpath()
        p.setPen(_pen(c, 1.6))
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)
        p.drawLine(QPointF(s * 0.58, s * 0.14), QPointF(s * 0.58, s * 0.34))
        p.drawLine(QPointF(s * 0.58, s * 0.34), QPointF(s * 0.78, s * 0.34))

    elif kind == "palette":
        p.setPen(_pen(c, 1.6))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(QRectF(s * 0.16, s * 0.16, s * 0.68, s * 0.68))
        p.setPen(Qt.NoPen)
        p.setBrush(c)
        for px_, py_ in ((0.36, 0.38), (0.52, 0.30), (0.66, 0.42), (0.40, 0.60)):
            p.drawEllipse(QPointF(s * px_, s * py_), s * 0.06, s * 0.06)

    elif kind == "heart":
        path = QPainterPath()
        path.moveTo(s * 0.50, s * 0.82)
        path.cubicTo(s * 0.14, s * 0.58, s * 0.14, s * 0.24, s * 0.34, s * 0.24)
        path.cubicTo(s * 0.44, s * 0.24, s * 0.50, s * 0.34, s * 0.50, s * 0.36)
        path.cubicTo(s * 0.50, s * 0.34, s * 0.56, s * 0.24, s * 0.66, s * 0.24)
        path.cubicTo(s * 0.86, s * 0.24, s * 0.86, s * 0.58, s * 0.50, s * 0.82)
        p.setPen(Qt.NoPen)
        p.setBrush(c)
        p.drawPath(path)

    elif kind == "info":
        p.setPen(_pen(c, 1.5))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(QRectF(s * 0.14, s * 0.14, s * 0.72, s * 0.72))
        p.drawLine(QPointF(s * 0.50, s * 0.46), QPointF(s * 0.50, s * 0.70))
        p.setPen(Qt.NoPen)
        p.setBrush(c)
        p.drawEllipse(QPointF(s * 0.50, s * 0.32), s * 0.055, s * 0.055)

    elif kind == "refresh":
        p.setPen(_pen(c, 1.8))
        p.setBrush(Qt.NoBrush)
        p.drawArc(QRectF(s * 0.20, s * 0.20, s * 0.60, s * 0.60), 30 * 16, 280 * 16)
        p.drawLine(QPointF(s * 0.72, s * 0.22), QPointF(s * 0.78, s * 0.38))
        p.drawLine(QPointF(s * 0.78, s * 0.38), QPointF(s * 0.62, s * 0.38))

    elif kind == "folder":
        path = QPainterPath()
        path.moveTo(s * 0.14, s * 0.26)
        path.lineTo(s * 0.42, s * 0.26)
        path.lineTo(s * 0.50, s * 0.36)
        path.lineTo(s * 0.86, s * 0.36)
        path.lineTo(s * 0.86, s * 0.78)
        path.lineTo(s * 0.14, s * 0.78)
        path.closeSubpath()
        p.setPen(_pen(c, 1.7))
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)

    elif kind == "mic":
        p.setPen(_pen(c, 1.7))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(QRectF(s * 0.36, s * 0.16, s * 0.28, s * 0.42), s * 0.14, s * 0.14)
        p.drawArc(QRectF(s * 0.24, s * 0.34, s * 0.52, s * 0.36), 180 * 16, 180 * 16)
        p.drawLine(QPointF(s * 0.50, s * 0.70), QPointF(s * 0.50, s * 0.84))
        p.drawLine(QPointF(s * 0.34, s * 0.84), QPointF(s * 0.66, s * 0.84))

    elif kind == "telegram":
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#2AABEE"))
        p.drawEllipse(QRectF(s * 0.06, s * 0.06, s * 0.88, s * 0.88))
        p.setBrush(QColor("#ffffff"))
        pts = [(0.22, 0.48), (0.76, 0.26), (0.65, 0.74), (0.48, 0.60), (0.40, 0.69), (0.38, 0.55)]
        p.drawPolygon(QPolygonF([QPointF(s * x, s * y) for x, y in pts]))
        p.setPen(_pen("#2AABEE", 1.2))
        p.drawLine(QPointF(s * 0.38, s * 0.55), QPointF(s * 0.66, s * 0.35))
    elif kind == "hud":
        p.setPen(_pen(color, 1.8))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(QRectF(s * 0.12, s * 0.20, s * 0.76, s * 0.60), s * 0.14, s * 0.14)
        p.setPen(_pen(accent or color, 1.8))
        pts = [(0.23, 0.56), (0.36, 0.56), (0.44, 0.37), (0.54, 0.65), (0.63, 0.48), (0.77, 0.48)]
        for i in range(len(pts) - 1):
            p.drawLine(QPointF(s * pts[i][0], s * pts[i][1]),
                       QPointF(s * pts[i + 1][0], s * pts[i + 1][1]))

    p.end()
    return QIcon(pm)


def make_badge_pixmap(kind, theme, size=56, height=None):
    """Neon illustration badges beside Settings and Audio cards."""
    h_val = size if height is None else height
    pm = _pm(size, h_val)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    s = float(size)
    sh = float(h_val)
    cx, cy = s * 0.5, sh * 0.5
    acc = QColor(theme["accent"])
    acc2 = QColor(theme["accent2"])
    dark = theme["dark"]

    rad = QRadialGradient(cx, cy, max(s, sh) * 0.48)
    g1 = QColor(acc)
    g1.setAlpha(115 if dark else 55)
    g2 = QColor(acc)
    g2.setAlpha(0)
    rad.setColorAt(0.0, g1)
    rad.setColorAt(0.7, QColor(acc.red(), acc.green(), acc.blue(), 22 if dark else 10))
    rad.setColorAt(1.0, g2)
    p.setPen(Qt.NoPen)
    p.setBrush(rad)
    p.drawEllipse(QRectF(0, 0, s, sh))

    def _draw_asset(rel_name, pad_ratio=0.0):
        asset_pm = load_asset_pixmap(os.path.join("assets", rel_name))
        if asset_pm is None:
            return False
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        draw_w = max(1, int(round(s * (1.0 - pad_ratio * 2.0) * 2)))
        draw_h = max(1, int(round(sh * (1.0 - pad_ratio * 2.0) * 2)))
        scaled = asset_pm.scaled(draw_w, draw_h, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        scaled.setDevicePixelRatio(2.0)
        dw = scaled.width() / 2.0
        dh = scaled.height() / 2.0
        p.drawPixmap(QPointF((s - dw) * 0.5, (sh - dh) * 0.5), scaled)
        return True

    if kind == "keyboard":
        if not _draw_asset("keyboard_badge.png", pad_ratio=0.02):
            p.setPen(QPen(acc2, 1.8))
            bg = QColor(theme["card2"])
            bg.setAlpha(235)
            p.setBrush(bg)
            p.drawRoundedRect(QRectF(s * 0.14, sh * 0.27, s * 0.72, sh * 0.46), 7, 7)
            p.setPen(Qt.NoPen)
            p.setBrush(acc2)
            for ry in (0.37, 0.48):
                for rx in (0.22, 0.34, 0.46, 0.58, 0.70):
                    p.drawRoundedRect(QRectF(s * rx, sh * ry, s * 0.08, sh * 0.07), 1.5, 1.5)
            p.drawRoundedRect(QRectF(s * 0.30, sh * 0.60, s * 0.40, sh * 0.065), 1.5, 1.5)

    elif kind == "bell":
        if not _draw_asset("bell_badge.png", pad_ratio=0.04):
            grad = QLinearGradient(cx, s * 0.16, cx, s * 0.80)
            grad.setColorAt(0.0, acc2)
            grad.setColorAt(1.0, QColor(theme["wine"]))
            p.setPen(QPen(QColor(255, 255, 255, 100), 1.1))
            p.setBrush(grad)
            path = QPainterPath()
            path.moveTo(cx, s * 0.20)
            path.cubicTo(s * 0.30, s * 0.20, s * 0.26, s * 0.40, s * 0.26, s * 0.56)
            path.lineTo(s * 0.18, s * 0.68)
            path.lineTo(s * 0.82, s * 0.68)
            path.lineTo(s * 0.74, s * 0.56)
            path.cubicTo(s * 0.74, s * 0.40, s * 0.70, s * 0.20, cx, s * 0.20)
            p.drawPath(path)
            p.setPen(Qt.NoPen)
            p.setBrush(acc2)
            p.drawEllipse(QPointF(cx, s * 0.18), s * 0.055, s * 0.055)
            p.drawEllipse(QPointF(cx, s * 0.75), s * 0.085, s * 0.075)

    elif kind == "chip":
        if not _draw_asset("encoder_chip.png", pad_ratio=0.02):
            p.setPen(_pen(acc2, 1.3))
            p.setBrush(QColor(theme["card2"]))
            p.drawRoundedRect(QRectF(s * 0.24, sh * 0.24, s * 0.52, sh * 0.52), 8, 8)

    elif kind == "heart_hand":
        if not _draw_asset("support_badge.png", pad_ratio=0.03):
            hp = QPainterPath()
            hp.moveTo(cx, s * 0.58)
            hp.cubicTo(s * 0.24, s * 0.42, s * 0.24, s * 0.18, s * 0.38, s * 0.18)
            hp.cubicTo(s * 0.45, s * 0.18, cx, s * 0.26, cx, s * 0.28)
            hp.cubicTo(cx, s * 0.26, s * 0.55, s * 0.18, s * 0.62, s * 0.18)
            hp.cubicTo(s * 0.76, s * 0.18, s * 0.76, s * 0.42, cx, s * 0.58)
            p.setPen(QPen(acc2, 2.2))
            fill = QColor(acc)
            fill.setAlpha(75)
            p.setBrush(fill)
            p.drawPath(hp)

    elif kind == "mic":
        grad = QLinearGradient(cx, s * 0.16, cx, s * 0.64)
        grad.setColorAt(0.0, acc2)
        grad.setColorAt(1.0, acc)
        p.setPen(QPen(QColor(255, 255, 255, 110), 1.2))
        p.setBrush(grad)
        p.drawRoundedRect(QRectF(s * 0.36, s * 0.16, s * 0.28, s * 0.40), s * 0.14, s * 0.14)
        p.setPen(_pen(acc2, 2.2))
        p.setBrush(Qt.NoBrush)
        p.drawArc(QRectF(s * 0.24, s * 0.32, s * 0.52, s * 0.36), 180 * 16, 180 * 16)
        p.drawLine(QPointF(cx, s * 0.68), QPointF(cx, s * 0.82))
        p.drawLine(QPointF(s * 0.34, s * 0.82), QPointF(s * 0.66, s * 0.82))

    elif kind == "folder":
        grad = QLinearGradient(cx, s * 0.24, cx, s * 0.78)
        grad.setColorAt(0.0, acc2)
        grad.setColorAt(1.0, QColor(theme["wine"]))
        fp = QPainterPath()
        fp.moveTo(s * 0.16, s * 0.28)
        fp.lineTo(s * 0.42, s * 0.28)
        fp.lineTo(s * 0.50, s * 0.37)
        fp.lineTo(s * 0.84, s * 0.37)
        fp.lineTo(s * 0.84, s * 0.76)
        fp.lineTo(s * 0.16, s * 0.76)
        fp.closeSubpath()
        p.setPen(QPen(acc2, 1.5))
        p.setBrush(grad)
        p.drawPath(fp)

    elif kind == "gear_hero":
        if not _draw_asset("settings_gears.png", pad_ratio=0.02):
            path = QPainterPath()
            teeth = 8
            r_out, r_in = s * 0.38, s * 0.27
            pts = []
            for i in range(teeth * 2):
                ang = math.radians(i * 180.0 / teeth - 90)
                r = r_out if i % 2 == 0 else r_in
                pts.append(QPointF(cx + math.cos(ang) * r, cy + math.sin(ang) * r))
            path.addPolygon(QPolygonF(pts))
            path.closeSubpath()
            hole = QPainterPath()
            hole.addEllipse(QPointF(cx, cy), s * 0.13, s * 0.13)
            g = QLinearGradient(0, 0, s, s)
            g.setColorAt(0.0, acc2)
            g.setColorAt(1.0, acc)
            p.setPen(QPen(QColor(255, 255, 255, 95), 1.0))
            p.setBrush(g)
            p.drawPath(path.subtracted(hole))

    p.end()
    return pm


# ───────────────────────── ویجت‌های اختصاصی UI نئونی ─────────────────────────
class GlassCard(QFrame):
    """Dark translucent glass card with neon rim and subtle top specular highlight."""

    def __init__(self, inner=False, parent=None):
        super().__init__(parent)
        self.inner = inner
        self.theme = THEMES["violet"]
        self.setAttribute(Qt.WA_TranslucentBackground)

    def set_theme(self, theme):
        self.theme = theme
        self.update()

    def paintEvent(self, _e):
        t = self.theme
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.8, 0.8, -0.8, -0.8)
        rad = 14.0 if self.inner else 18.0

        path = QPainterPath()
        path.addRoundedRect(r, rad, rad)

        if t["dark"]:
            base = QColor(t["card2"] if self.inner else t["card"])
            base.setAlpha(185 if self.inner else 218)
            g = QLinearGradient(r.topLeft(), r.bottomRight())
            top_c = QColor(base).lighter(115)
            top_c.setAlpha(base.alpha())
            g.setColorAt(0.0, top_c)
            g.setColorAt(1.0, base)
            p.fillPath(path, g)
        else:
            base = QColor(t["card2"] if self.inner else t["card"])
            base.setAlpha(245)
            p.fillPath(path, base)

        bg = QLinearGradient(r.topLeft(), r.bottomLeft())
        hi = QColor(t["border_hi"])
        hi.setAlpha(125 if t["dark"] else 95)
        lo = QColor(t["border"])
        lo.setAlpha(155 if t["dark"] else 130)
        bg.setColorAt(0.0, hi)
        bg.setColorAt(0.35, lo)
        bg.setColorAt(1.0, lo)
        p.setPen(QPen(QBrush(bg), 1.15))
        p.drawPath(path)

        if t["dark"] and not self.inner:
            sg = QLinearGradient(r.left() + 24, r.top(), r.right() - 24, r.top())
            acc = QColor(t["accent2"])
            sg.setColorAt(0.0, QColor(acc.red(), acc.green(), acc.blue(), 0))
            sg.setColorAt(0.5, QColor(acc.red(), acc.green(), acc.blue(), 110))
            sg.setColorAt(1.0, QColor(acc.red(), acc.green(), acc.blue(), 0))
            p.setPen(QPen(QBrush(sg), 1.4))
            p.drawLine(QPointF(r.left() + 24, r.top() + 0.8), QPointF(r.right() - 24, r.top() + 0.8))
        p.end()


class RecordingRingWidget(QWidget):
    """Central neon concentric recording ring with camera icon, timer, and status pill."""
    clicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(202, 182)
        self.setCursor(Qt.PointingHandCursor)
        self.theme = THEMES["violet"]
        self.font_family = active_font_family("en")
        self.is_rtl = False
        self.timer_text = "00:00:00"
        self.status_text = "START"
        self.rec_active = False
        self.is_error = False
        self.phase = 0.0
        self._hovered = False

    def enterEvent(self, e):
        self._hovered = True
        self.update()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._hovered = False
        self.update()
        super().leaveEvent(e)

    def set_theme(self, theme):
        self.theme = theme
        self.update()

    def set_lang_style(self, font_family, is_rtl):
        self.font_family = font_family
        self.is_rtl = is_rtl
        self.update()

    def set_timer(self, text):
        self.timer_text = text
        self.update()

    def set_state(self, rec_active, status_text, is_error=False):
        self.rec_active = rec_active
        self.status_text = status_text
        self.is_error = is_error
        self.update()

    def advance_phase(self):
        self.phase = (self.phase + 6.0) % 360.0
        self.update()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.rect().contains(e.position().toPoint()):
            self.clicked.emit()
        super().mouseReleaseEvent(e)

    def paintEvent(self, _e):
        t = self.theme
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        cx, cy = self.width() / 2.0, self.height() / 2.0
        acc = QColor(t["rec"] if self.rec_active else t["accent"])
        acc2 = QColor(t["accent2"] if not self.rec_active else "#ff7aa2")
        dark = t["dark"]

        # 1) Outer ambient neon bloom
        halo = QRadialGradient(cx, cy, 92)
        c0 = QColor(acc)
        boost = 24 if self._hovered else 0
        c0.setAlpha(min(255, (135 if self.rec_active else 108) + boost) if dark else (52 if self._hovered else 38))
        c1 = QColor(acc)
        c1.setAlpha((55 if self.rec_active else 38) if dark else 12)
        c2 = QColor(acc)
        c2.setAlpha(0)
        halo.setColorAt(0.50, c0)
        halo.setColorAt(0.78, c1)
        halo.setColorAt(1.0, c2)
        p.setPen(Qt.NoPen)
        p.setBrush(halo)
        p.drawEllipse(QPointF(cx, cy), 92, 92)

        # 2) Subtle outer ring
        outer_pen_c = QColor(acc2)
        outer_pen_c.setAlpha((170 if self._hovered else 120) if dark else (115 if self._hovered else 80))
        p.setPen(QPen(outer_pen_c, 1.5))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(QPointF(cx, cy), 85, 85)

        # 3) Bright luminous middle ring
        ring_r = 77.0
        cg = QConicalGradient(cx, cy, 35.0 - self.phase)
        bright = QColor("#ffffff") if dark else acc2
        cg.setColorAt(0.00, acc2)
        cg.setColorAt(0.14, bright)
        cg.setColorAt(0.28, acc)
        cg.setColorAt(0.55, QColor(acc.red(), acc.green(), acc.blue(), 130))
        cg.setColorAt(0.75, acc2)
        cg.setColorAt(0.88, bright)
        cg.setColorAt(1.00, acc2)
        p.setPen(QPen(QBrush(cg), 10.0))
        p.setOpacity(0.36 if dark else 0.22)
        p.drawEllipse(QPointF(cx, cy), ring_r, ring_r)
        p.setOpacity(1.0)
        p.setPen(QPen(QBrush(cg), 3.6))
        p.drawEllipse(QPointF(cx, cy), ring_r, ring_r)

        # 4) Inner dark glass disk
        inner_r = 69.0
        ig = QRadialGradient(cx, cy - 22, inner_r * 1.25)
        if dark:
            ig.setColorAt(0.0, QColor(t["card2"]))
            ig.setColorAt(0.72, QColor(t["card"]))
            ig.setColorAt(1.0, QColor(t["bg"]))
        else:
            ig.setColorAt(0.0, QColor("#ffffff"))
            ig.setColorAt(1.0, QColor(t["card2"]))
        p.setBrush(ig)
        rim = QColor(t["border_hi"])
        rim.setAlpha(85)
        p.setPen(QPen(rim, 1.0))
        p.drawEllipse(QPointF(cx, cy), inner_r, inner_r)

        # 5) Video camera icon
        cam_y = cy - 38.0
        cam_w, cam_h = 24.0, 16.5
        cam_x = cx - cam_w / 2.0 - 4.0
        cam_col = QColor("#ffffff") if dark else QColor(t["text"])
        p.setPen(Qt.NoPen)
        p.setBrush(cam_col)
        p.drawRoundedRect(QRectF(cam_x, cam_y, cam_w, cam_h), 3.8, 3.8)
        lens = QPolygonF([
            QPointF(cam_x + cam_w + 1.5, cam_y + 5.0),
            QPointF(cam_x + cam_w + 8.5, cam_y + 1.8),
            QPointF(cam_x + cam_w + 8.5, cam_y + cam_h - 1.8),
            QPointF(cam_x + cam_w + 1.5, cam_y + cam_h - 5.0),
        ])
        p.drawPolygon(lens)
        dot_c = QColor("#ff2e55")
        if self.rec_active and int(self.phase / 30) % 2 == 1:
            dot_c = QColor("#ff8aa1")
        p.setBrush(dot_c)
        p.drawEllipse(QPointF(cam_x + 6.0, cam_y + cam_h - 4.8), 2.3, 2.3)

        # 6) Monospace timer
        tf = QFont("Consolas", 19)
        tf.setStyleHint(QFont.Monospace)
        tf.setWeight(QFont.Bold)
        p.setFont(tf)
        p.setPen(QColor(t["rec"]) if self.rec_active else QColor(t["text"]))
        p.drawText(QRectF(cx - 64, cy - 15, 128, 30), Qt.AlignCenter, self.timer_text)

        # 7) Action pill button inside ring (▶ START / ■ STOP)
        sf = QFont(self.font_family, 9.2)
        sf.setWeight(QFont.ExtraBold)
        sf.setLetterSpacing(QFont.AbsoluteSpacing, 1.4)
        p.setFont(sf)
        label_txt = self.status_text or ("STOP" if self.rec_active else "START")
        fm = p.fontMetrics()
        tw = fm.horizontalAdvance(label_txt)
        pill_w = min(114.0, max(86.0, tw + 32.0))
        pill_h = 24.0
        pill_r = QRectF(cx - pill_w / 2.0, cy + 19.0, pill_w, pill_h)

        pg = QLinearGradient(pill_r.left(), pill_r.top(), pill_r.right(), pill_r.bottom())
        if self.rec_active:
            c_a = QColor("#ff4778" if self._hovered else t["rec"])
            c_b = QColor("#c81645")
            pg.setColorAt(0.0, c_a)
            pg.setColorAt(1.0, c_b)
            txt_col = QColor("#ffffff")
            bc = QColor(255, 255, 255, 130 if self._hovered else 85)
        else:
            c_a = QColor(t["accent2"]).lighter(108 if self._hovered else 100)
            c_b = QColor(t["accent"]).lighter(108 if self._hovered else 100)
            pg.setColorAt(0.0, c_a)
            pg.setColorAt(1.0, c_b)
            txt_col = QColor(t["accent_text"])
            bc = QColor(255, 255, 255, 135 if self._hovered else 75)

        p.setBrush(pg)
        p.setPen(QPen(bc, 1.0))
        p.drawRoundedRect(pill_r, pill_h / 2.0, pill_h / 2.0)

        # Icon (play triangle for START, square for STOP) + centered label
        ic_w = 8.0
        gap_ic = 6.0
        total_w = ic_w + gap_ic + tw
        start_x = cx - total_w / 2.0
        mid_y = pill_r.center().y()

        p.setPen(Qt.NoPen)
        p.setBrush(txt_col)
        if self.rec_active:
            p.drawRoundedRect(QRectF(start_x, mid_y - 3.6, 7.2, 7.2), 1.6, 1.6)
        else:
            tri = QPolygonF([
                QPointF(start_x + 0.5, mid_y - 4.2),
                QPointF(start_x + 7.5, mid_y),
                QPointF(start_x + 0.5, mid_y + 4.2),
            ])
            p.drawPolygon(tri)

        p.setPen(txt_col)
        p.drawText(
            QRectF(start_x + ic_w + gap_ic, pill_r.top(), tw + 6.0, pill_h),
            Qt.AlignVCenter | Qt.AlignLeft | Qt.AlignAbsolute,
            label_txt,
        )
        p.end()


class SegPillButton(QPushButton):
    """Neon segmented pill button with optional icon and golden crown badge."""

    def __init__(self, text, icon_kind=None, crown=False, top_pad=False, parent=None):
        super().__init__(text, parent)
        self.icon_kind = icon_kind
        self.has_crown = crown
        self.top_pad = top_pad or crown
        self.theme = THEMES["violet"]
        self.font_family = active_font_family("en")
        self.is_rtl = False
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(41 if self.top_pad else 37)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self._hovered = False

    def set_theme(self, theme):
        self.theme = theme
        self.update()

    def set_lang_style(self, font_family, is_rtl):
        self.font_family = font_family
        self.is_rtl = is_rtl
        self.update()

    def enterEvent(self, e):
        self._hovered = True
        self.update()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._hovered = False
        self.update()
        super().leaveEvent(e)

    def paintEvent(self, _e):
        t = self.theme
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1.0, 5.5 if self.top_pad else 1.0, -1.0, -1.0)
        checked = self.isChecked()
        enabled = self.isEnabled()

        path = QPainterPath()
        path.addRoundedRect(r, 11.0, 11.0)

        if checked and enabled:
            g = QLinearGradient(r.topLeft(), r.bottomRight())
            g.setColorAt(0.0, QColor(t["accent2"]))
            g.setColorAt(0.55, QColor(t["accent"]))
            g.setColorAt(1.0, QColor(t["wine"]))
            p.fillPath(path, g)
            hi = QColor("#ffffff")
            hi.setAlpha(95)
            p.setPen(QPen(hi, 1.1))
            p.drawPath(path)
        else:
            bg = QColor(t["card2"])
            bg.setAlpha(215 if t["dark"] else 245)
            if checked and not enabled:
                bg = QColor(t["border"])
            elif self._hovered and enabled:
                bg = bg.lighter(118 if t["dark"] else 96)
            p.fillPath(path, bg)
            bc = QColor(t["accent"] if (self._hovered and enabled) else t["border"])
            bc.setAlpha(185 if (self._hovered and enabled) else 150)
            p.setPen(QPen(bc, 1.1))
            p.drawPath(path)

        if not enabled:
            fg = QColor(t["muted"])
            fg.setAlpha(130)
        elif checked:
            fg = QColor(t["accent_text"])
        else:
            fg = QColor(t["text"])

        f = QFont(self.font_family, 9.6 if self.icon_kind else 10.4)
        f.setWeight(QFont.Bold if checked else QFont.Medium)
        p.setFont(f)
        p.setPen(fg)

        if self.icon_kind:
            ic_sz = 14
            pm = vec_icon(self.icon_kind, fg.name(), ic_sz).pixmap(ic_sz, ic_sz)
            fm = p.fontMetrics()
            tw = fm.horizontalAdvance(self.text())
            gap = 5
            tot = tw + gap + ic_sz
            sx = r.center().x() - tot / 2.0
            if self.is_rtl:
                p.drawText(QRectF(sx, r.top(), tw + 2, r.height()),
                           Qt.AlignVCenter | Qt.AlignLeft | Qt.AlignAbsolute, self.text())
                p.drawPixmap(int(sx + tw + gap), int(r.center().y() - ic_sz / 2.0), pm)
            else:
                p.drawPixmap(int(sx), int(r.center().y() - ic_sz / 2.0), pm)
                p.drawText(QRectF(sx + ic_sz + gap, r.top(), tw + 3, r.height()),
                           Qt.AlignVCenter | Qt.AlignLeft | Qt.AlignAbsolute, self.text())
        else:
            p.drawText(r, Qt.AlignCenter, self.text())

        if self.has_crown:
            cx = r.center().x()
            ty = 0.5
            crown = QPolygonF([
                QPointF(cx - 6.0, ty + 7.5),
                QPointF(cx - 7.0, ty + 2.0),
                QPointF(cx - 2.8, ty + 4.5),
                QPointF(cx, ty + 0.6),
                QPointF(cx + 2.8, ty + 4.5),
                QPointF(cx + 7.0, ty + 2.0),
                QPointF(cx + 6.0, ty + 7.5),
            ])
            p.setPen(QPen(QColor("#fff3c4"), 0.6))
            p.setBrush(QColor("#ffd86b") if checked else QColor(t["accent2"]))
            p.drawPolygon(crown)
        p.end()


class CapIconButton(QPushButton):
    """Compact icon-only neon capture mode button with a 1-second hover tooltip."""

    def __init__(self, icon_kind, parent=None):
        super().__init__("", parent)
        self.icon_kind = icon_kind
        self.theme = THEMES["violet"]
        self.font_family = active_font_family("en")
        self.is_rtl = False
        self._active = False
        self._hovered = False
        self._tip_text = ""
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(38, 32)

        self._tip_timer = QTimer(self)
        self._tip_timer.setSingleShot(True)
        self._tip_timer.setInterval(1000)
        self._tip_timer.timeout.connect(self._show_delayed_tip)

    def set_theme(self, theme):
        self.theme = theme
        self.update()

    def set_lang_style(self, font_family, is_rtl):
        self.font_family = font_family
        self.is_rtl = is_rtl
        self.update()

    def set_active(self, active):
        self._active = bool(active)
        self.update()

    def set_hover_tip(self, text):
        self._tip_text = text

    def _show_delayed_tip(self):
        if self._hovered and self.isVisible() and self._tip_text:
            pos = self.mapToGlobal(QPoint(self.width() + 8, self.height() // 2))
            QToolTip.showText(pos, self._tip_text, self)

    def enterEvent(self, e):
        self._hovered = True
        self.update()
        if self._tip_text:
            self._tip_timer.start()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._hovered = False
        self._tip_timer.stop()
        QToolTip.hideText()
        self.update()
        super().leaveEvent(e)

    def mousePressEvent(self, e):
        self._tip_timer.stop()
        QToolTip.hideText()
        super().mousePressEvent(e)

    def hideEvent(self, e):
        self._tip_timer.stop()
        super().hideEvent(e)

    def paintEvent(self, _e):
        t = self.theme
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(1.0, 1.0, self.width() - 2.0, self.height() - 2.0)
        rad = 9.0

        if self._active:
            g = QLinearGradient(r.left(), r.top(), r.right(), r.bottom())
            g.setColorAt(0.0, QColor(t["accent2"]))
            g.setColorAt(1.0, QColor(t["accent"]))
            p.setBrush(g)
            p.setPen(QPen(QColor(255, 255, 255, 115), 1.1))
            p.drawRoundedRect(r, rad, rad)
            fg = QColor(t["accent_text"])
        else:
            bg = QColor(t["card2"])
            bg.setAlpha(230 if t["dark"] else 245)
            p.setBrush(bg)
            bc = QColor(t["accent2"] if self._hovered else t["border"])
            p.setPen(QPen(bc, 1.1))
            p.drawRoundedRect(r, rad, rad)
            fg = QColor(t["text"] if self._hovered else t["muted"])

        ic_sz = 17
        pm = vec_icon(self.icon_kind, fg.name(), ic_sz).pixmap(ic_sz, ic_sz)
        p.drawPixmap(int((self.width() - ic_sz) / 2.0), int((self.height() - ic_sz) / 2.0), pm)
        p.end()


class HudOptionButton(QPushButton):
    """Pure icon-only neon toggle button for HUD corner/center position and layout styles."""

    def __init__(self, icon_mode, parent=None):
        super().__init__("", parent)
        self.icon_mode = icon_mode  # 'tl','tc','tr','bl','br' or 'card','bar','mini'
        self.theme = THEMES["violet"]
        self._hovered = False
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(34)
        self.setMaximumHeight(36)

    def set_theme(self, theme):
        self.theme = theme
        self.update()

    def set_lang_style(self, _font_family, _is_rtl):
        self.update()

    def enterEvent(self, e):
        self._hovered = True
        self.update()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._hovered = False
        self.update()
        super().leaveEvent(e)

    def paintEvent(self, _e):
        t = self.theme
        dark = t["dark"]
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(1.0, 1.0, self.width() - 2.0, self.height() - 2.0)
        rad = 10.0

        if self.isChecked():
            g = QLinearGradient(r.left(), r.top(), r.right(), r.bottom())
            g.setColorAt(0.0, QColor(t["accent2"]))
            g.setColorAt(1.0, QColor(t["accent"]))
            p.setBrush(g)
            p.setPen(QPen(QColor(255, 255, 255, 130), 1.15))
            p.drawRoundedRect(r, rad, rad)
            fg = QColor(t["accent_text"])
            fg_dim = QColor(fg.red(), fg.green(), fg.blue(), 135)
            hi = QColor(255, 255, 255, 245)
        else:
            bg = QColor(t["card2"])
            bg.setAlpha(225 if dark else 242)
            p.setBrush(bg)
            bc = QColor(t["accent2"] if self._hovered else t["border"])
            p.setPen(QPen(bc, 1.1))
            p.drawRoundedRect(r, rad, rad)
            fg = QColor(t["text"] if self._hovered else t["muted"])
            fg_dim = QColor(fg.red(), fg.green(), fg.blue(), 110)
            hi = QColor(t["accent2"] if self._hovered else t["accent"])

        cx, cy = self.width() * 0.5, self.height() * 0.5
        m = self.icon_mode

        if m in ("tl", "tc", "tr", "bl", "br"):
            # Miniature rounded monitor frame with glowing HUD indicator at target position
            mw, mh = 26.0, 17.0
            mr = QRectF(cx - mw * 0.5, cy - mh * 0.5, mw, mh)
            p.setPen(QPen(fg_dim, 1.35))
            p.setBrush(QColor(fg.red(), fg.green(), fg.blue(), 18))
            p.drawRoundedRect(mr, 3.6, 3.6)

            bw = 10.5 if m == "tc" else 8.5
            bh = 3.8 if m == "tc" else 4.6
            pad = 2.6
            if m == "tl":
                bx, by = mr.left() + pad, mr.top() + pad
            elif m == "tc":
                bx, by = cx - bw * 0.5, mr.top() + pad
            elif m == "tr":
                bx, by = mr.right() - pad - bw, mr.top() + pad
            elif m == "bl":
                bx, by = mr.left() + pad, mr.bottom() - pad - bh
            else:
                bx, by = mr.right() - pad - bw, mr.bottom() - pad - bh
            p.setPen(Qt.NoPen)
            p.setBrush(hi)
            p.drawRoundedRect(QRectF(bx, by, bw, bh), 1.6, 1.6)

        elif m == "card":
            # Detailed Card layout icon: rounded frame with 3 stacked telemetry rows
            cw, ch = 26.0, 19.0
            cr = QRectF(cx - cw * 0.5, cy - ch * 0.5, cw, ch)
            p.setPen(QPen(fg_dim, 1.3))
            p.setBrush(QColor(fg.red(), fg.green(), fg.blue(), 18))
            p.drawRoundedRect(cr, 4.0, 4.0)
            p.setPen(Qt.NoPen)
            for idx, frac in enumerate((0.82, 0.58, 0.68)):
                ry = cr.top() + 3.6 + idx * 4.8
                p.setBrush(hi)
                p.drawRoundedRect(QRectF(cr.left() + 3.2, ry, 4.0, 2.3), 1.0, 1.0)
                p.setBrush(fg)
                p.drawRoundedRect(QRectF(cr.left() + 9.0, ry, (cw - 12.4) * frac, 2.3), 1.0, 1.0)

        elif m == "bar":
            # Horizontal Top Strip layout icon: sleek wide single-row glass pill with 3 segments
            bw, bh = 32.0, 11.0
            br = QRectF(cx - bw * 0.5, cy - bh * 0.5, bw, bh)
            p.setPen(QPen(fg_dim, 1.3))
            p.setBrush(QColor(fg.red(), fg.green(), fg.blue(), 22))
            p.drawRoundedRect(br, 5.2, 5.2)
            p.setPen(Qt.NoPen)
            p.setBrush(hi)
            p.drawEllipse(QPointF(br.left() + 5.2, cy), 2.0, 2.0)
            p.setBrush(fg)
            p.drawRoundedRect(QRectF(br.left() + 9.4, cy - 1.25, 5.5, 2.5), 1.1, 1.1)
            p.drawRoundedRect(QRectF(br.left() + 17.0, cy - 1.25, 5.5, 2.5), 1.1, 1.1)
            p.drawRoundedRect(QRectF(br.left() + 24.6, cy - 1.25, 4.4, 2.5), 1.1, 1.1)

        elif m == "mini":
            # Compact Minimal Card layout icon: smaller sleek box with 2 crisp lines
            cw, ch = 22.0, 15.0
            cr = QRectF(cx - cw * 0.5, cy - ch * 0.5, cw, ch)
            p.setPen(QPen(fg_dim, 1.3))
            p.setBrush(QColor(fg.red(), fg.green(), fg.blue(), 18))
            p.drawRoundedRect(cr, 3.8, 3.8)
            p.setPen(Qt.NoPen)
            p.setBrush(hi)
            p.drawRoundedRect(QRectF(cr.left() + 3.2, cr.top() + 3.6, 10.5, 2.6), 1.1, 1.1)
            p.setBrush(fg)
            p.drawRoundedRect(QRectF(cr.left() + 3.2, cr.top() + 8.6, 15.2, 2.6), 1.1, 1.1)

        p.end()


class WaveformRecButton(QPushButton):
    """Primary Start/Stop CTA pill button flanked by subtle neon waveform bars."""

    def __init__(self, text="Start Recording", parent=None):
        super().__init__(text, parent)
        self.theme = THEMES["violet"]
        self.font_family = active_font_family("en")
        self.is_rtl = False
        self.rec_state = False
        self.counting_state = False
        self._hovered = False
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(48)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def set_theme(self, theme):
        self.theme = theme
        self.update()

    def set_lang_style(self, font_family, is_rtl):
        self.font_family = font_family
        self.is_rtl = is_rtl
        self.update()

    def set_rec_mode(self, rec_active, counting=False):
        self.rec_state = rec_active
        self.counting_state = counting
        self.update()

    def enterEvent(self, e):
        self._hovered = True
        self.update()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._hovered = False
        self.update()
        super().leaveEvent(e)

    def paintEvent(self, _e):
        t = self.theme
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        acc = QColor(t["rec"] if self.rec_state else t["accent"])
        acc2 = QColor("#ff7b9c" if self.rec_state else t["accent2"])
        wine = QColor("#7a0f2e" if self.rec_state else t["wine"])

        # Flanking subtle waveform bars
        bar_col = QColor(acc)
        bar_col.setAlpha(65 if t["dark"] else 35)
        p.setPen(Qt.NoPen)
        p.setBrush(bar_col)
        heights = [0.22, 0.36, 0.56, 0.34, 0.68, 0.44, 0.28]
        for idx, hf in enumerate(heights):
            bh = h * hf
            bx_l = 4 + idx * 5.2
            bx_r = w - 6 - idx * 5.2
            p.drawRoundedRect(QRectF(bx_l, (h - bh) / 2.0, 2.4, bh), 1.2, 1.2)
            p.drawRoundedRect(QRectF(bx_r, (h - bh) / 2.0, 2.4, bh), 1.2, 1.2)

        margin_x = 42.0
        btn_r = QRectF(margin_x, 4.0, w - margin_x * 2.0, h - 8.0)
        rad = btn_r.height() / 2.0

        if t["dark"]:
            glow = QRadialGradient(btn_r.center(), btn_r.width() * 0.58)
            g0 = QColor(acc)
            g0.setAlpha(135 if (self._hovered or self.rec_state) else 95)
            g1 = QColor(acc)
            g1.setAlpha(0)
            glow.setColorAt(0.0, g0)
            glow.setColorAt(1.0, g1)
            p.setBrush(glow)
            p.drawRoundedRect(btn_r.adjusted(-8, -4, 8, 4), rad + 4, rad + 4)

        path = QPainterPath()
        path.addRoundedRect(btn_r, rad, rad)
        g = QLinearGradient(btn_r.topLeft(), btn_r.bottomRight())
        if self._hovered:
            g.setColorAt(0.0, acc2.lighter(110))
            g.setColorAt(0.5, acc.lighter(108))
            g.setColorAt(1.0, wine.lighter(115))
        else:
            g.setColorAt(0.0, acc2)
            g.setColorAt(0.55, acc)
            g.setColorAt(1.0, wine)
        p.fillPath(path, g)

        rim = QLinearGradient(btn_r.topLeft(), btn_r.bottomLeft())
        rim.setColorAt(0.0, QColor(255, 255, 255, 165))
        rim.setColorAt(0.45, QColor(255, 255, 255, 25))
        rim.setColorAt(1.0, QColor(255, 190, 120, 115) if not self.rec_state else QColor(255, 120, 150, 140))
        p.setPen(QPen(QBrush(rim), 1.5))
        p.drawPath(path)

        fg = QColor("#ffffff") if (self.rec_state or t["dark"] or t["accent_text"] == "#ffffff") else QColor(t["accent_text"])
        f = QFont(self.font_family, 13.0 if not self.is_rtl else 13.4)
        f.setWeight(QFont.ExtraBold)
        p.setFont(f)
        p.setPen(fg)
        txt = self.text()
        fm = p.fontMetrics()
        tw = fm.horizontalAdvance(txt)
        ic_w = 14.0 if not self.counting_state else 0.0
        gap = 10.0 if ic_w else 0.0
        tot = tw + gap + ic_w
        sx = btn_r.center().x() - tot / 2.0
        cy = btn_r.center().y()

        def draw_glyph(ix):
            p.setPen(Qt.NoPen)
            p.setBrush(fg)
            if self.rec_state:
                p.drawRoundedRect(QRectF(ix + 1, cy - 6.0, 12.0, 12.0), 2.5, 2.5)
            else:
                tri = QPolygonF([
                    QPointF(ix + 2, cy - 7.0),
                    QPointF(ix + 14, cy),
                    QPointF(ix + 2, cy + 7.0),
                ])
                p.drawPolygon(tri)

        if self.is_rtl:
            p.drawText(QRectF(sx, btn_r.top(), tw + 2, btn_r.height()),
                       Qt.AlignVCenter | Qt.AlignLeft | Qt.AlignAbsolute, txt)
            if ic_w > 0:
                draw_glyph(sx + tw + gap)
        else:
            if ic_w > 0:
                draw_glyph(sx)
                p.setPen(fg)
                p.drawText(QRectF(sx + ic_w + gap, btn_r.top(), tw + 4, btn_r.height()),
                           Qt.AlignVCenter | Qt.AlignLeft | Qt.AlignAbsolute, txt)
            else:
                p.drawText(btn_r, Qt.AlignCenter, txt)
        p.end()


class NeonCheckBox(QCheckBox):
    """Custom neon rounded checkbox with crisp vector checkmark (adapts to LTR and RTL)."""

    def __init__(self, text, checked=False, pill=False, parent=None):
        super().__init__(text, parent)
        self.setChecked(checked)
        self.pill = pill
        self.setCursor(Qt.PointingHandCursor)
        self.theme = THEMES["violet"]
        self.font_family = active_font_family("en")
        self.is_rtl = False
        self.setMinimumHeight(30 if pill else 24)

    def set_theme(self, theme):
        self.theme = theme
        self.update()

    def set_lang_style(self, font_family, is_rtl):
        self.font_family = font_family
        self.is_rtl = is_rtl
        self.update()

    def paintEvent(self, _e):
        t = self.theme
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        checked = self.isChecked()
        enabled = self.isEnabled()
        hovered = self.underMouse() and enabled

        if self.pill:
            tile_r = QRectF(0.5, 0.5, w - 1.0, h - 1.0)
            tile_p = QPainterPath()
            tile_p.addRoundedRect(tile_r, 9.0, 9.0)
            bg_c = QColor(t["card"] if hovered else t["card2"])
            if checked and enabled:
                ac = QColor(t["accent"])
                bg_c = QColor(
                    int(bg_c.red() * 0.86 + ac.red() * 0.14),
                    int(bg_c.green() * 0.86 + ac.green() * 0.14),
                    int(bg_c.blue() * 0.86 + ac.blue() * 0.14),
                )
            p.fillPath(tile_p, bg_c)
            bc_tile = QColor(t["accent2"] if (checked and enabled) else (t["accent2"] if hovered else t["border"]))
            p.setPen(QPen(bc_tile, 1.15 if (checked and enabled) else 1.0))
            p.drawPath(tile_p)

        box_sz = 16.5 if self.pill else 19.0
        pad_x = 7.5 if self.pill else 2.0
        bx = (w - box_sz - pad_x) if self.is_rtl else pad_x
        by = (h - box_sz) / 2.0
        br = QRectF(bx, by, box_sz, box_sz)

        path = QPainterPath()
        path.addRoundedRect(br, 5.2 if self.pill else 6.0, 5.2 if self.pill else 6.0)

        if checked:
            g = QLinearGradient(br.topLeft(), br.bottomRight())
            g.setColorAt(0.0, QColor(t["accent2"]))
            g.setColorAt(1.0, QColor(t["accent"]))
            p.fillPath(path, g if enabled else QColor(t["border"]))
            p.setPen(QPen(QColor(255, 255, 255, 110), 1.0))
            p.drawPath(path)
            chk_pen = _pen(t["accent_text"] if enabled else t["muted"], 1.9 if self.pill else 2.1)
            p.setPen(chk_pen)
            s = box_sz / 19.0
            p.drawLine(QPointF(bx + 4.8 * s, by + 9.8 * s), QPointF(bx + 8.2 * s, by + 13.2 * s))
            p.drawLine(QPointF(bx + 8.2 * s, by + 13.2 * s), QPointF(bx + 14.2 * s, by + 6.2 * s))
        else:
            bg = QColor(t["card"] if self.pill else t["card2"])
            bg.setAlpha(220)
            p.fillPath(path, bg)
            bc = QColor(t["border_hi"] if hovered else t["border"])
            p.setPen(QPen(bc, 1.25))
            p.drawPath(path)

        f = QFont(self.font_family, (9.2 if not self.is_rtl else 9.5) if self.pill else (9.8 if not self.is_rtl else 10.0))
        f.setWeight(QFont.Medium)
        p.setFont(f)
        fg = QColor(t["text"] if enabled else t["muted"])
        if not enabled:
            fg.setAlpha(150)
        p.setPen(fg)
        gap_t = 7.0 if self.pill else 9.0
        end_pad = 7.0 if self.pill else 2.0
        if self.is_rtl:
            text_r = QRectF(end_pad, 0.0, bx - gap_t - end_pad, float(h))
            align = Qt.AlignVCenter | Qt.AlignRight | Qt.AlignAbsolute
        else:
            text_r = QRectF(bx + box_sz + gap_t, 0.0, w - (bx + box_sz + gap_t + end_pad), float(h))
            align = Qt.AlignVCenter | Qt.AlignLeft | Qt.AlignAbsolute
        txt = p.fontMetrics().elidedText(self.text(), Qt.ElideRight, int(max(10, text_r.width())))
        p.drawText(text_r, align, txt)
        p.end()


class NeonComboBox(QComboBox):
    """Neon ComboBox with circular dropdown chevron badge (adapts to LTR and RTL)."""

    def __init__(self, height=34, centered=False, parent=None):
        super().__init__(parent)
        self.theme = THEMES["violet"]
        self.font_family = active_font_family("en")
        self.is_rtl = False
        self.centered = centered
        self.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.setMinimumContentsLength(4)
        self.setFixedHeight(height)
        self.setCursor(Qt.PointingHandCursor)

    def set_theme(self, theme):
        self.theme = theme
        self.update()

    def set_lang_style(self, font_family, is_rtl):
        self.font_family = font_family
        self.is_rtl = is_rtl
        self.update()

    def paintEvent(self, _e):
        t = self.theme
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.8, 0.8, -0.8, -0.8)
        path = QPainterPath()
        path.addRoundedRect(r, 11.0, 11.0)

        bg = QColor(t["card2"])
        bg.setAlpha(225 if t["dark"] else 250)
        p.fillPath(path, bg)
        bc = QColor(t["accent2"] if (self.underMouse() and self.isEnabled()) else t["border"])
        p.setPen(QPen(bc, 1.15))
        p.drawPath(path)

        w, h = float(self.width()), float(self.height())
        cy = h / 2.0

        if not self.centered:
            cx = 17.5 if self.is_rtl else (w - 17.5)
            circ = QColor(t["accent"])
            circ.setAlpha(60 if t["dark"] else 35)
            p.setPen(Qt.NoPen)
            p.setBrush(circ)
            p.drawEllipse(QPointF(cx, cy), 10.5, 10.5)
            fc = QColor(t["text"] if self.isEnabled() else t["muted"])
            p.setPen(_pen(fc, 1.8))
            p.drawLine(QPointF(cx - 3.8, cy - 1.6), QPointF(cx, cy + 2.2))
            p.drawLine(QPointF(cx, cy + 2.2), QPointF(cx + 3.8, cy - 1.6))
            if self.is_rtl:
                text_r = QRectF(34.0, 0.0, w - 46.0, h)
                align = Qt.AlignVCenter | Qt.AlignRight | Qt.AlignAbsolute
            else:
                text_r = QRectF(12.0, 0.0, w - 46.0, h)
                align = Qt.AlignVCenter | Qt.AlignLeft | Qt.AlignAbsolute
        else:
            cx = 14.0 if self.is_rtl else (w - 14.0)
            fc = QColor(t["muted"] if self.isEnabled() else t["border"])
            p.setPen(_pen(fc, 1.5))
            p.drawLine(QPointF(cx - 3.2, cy - 1.4), QPointF(cx, cy + 1.8))
            p.drawLine(QPointF(cx, cy + 1.8), QPointF(cx + 3.2, cy - 1.4))
            text_r = QRectF(22.0 if self.is_rtl else 8.0, 0.0, w - 30.0, h)
            align = Qt.AlignCenter

        f = QFont(self.font_family, 9.8 if not self.is_rtl else 10.0)
        f.setWeight(QFont.Bold if self.centered else QFont.Medium)
        p.setFont(f)
        p.setPen(QColor(t["text"] if self.isEnabled() else t["muted"]))
        txt = p.fontMetrics().elidedText(self.currentText(), Qt.ElideRight, int(max(10, text_r.width())))
        p.drawText(text_r, align, txt)
        p.end()


class TelegramSupportButton(QPushButton):
    """Full-width neon gradient support button with dual Telegram icons."""

    def __init__(self, handle="@SiLYEV", parent=None):
        super().__init__(handle, parent)
        self.theme = THEMES["violet"]
        self.font_family = active_font_family("en")
        self._hovered = False
        self.setFixedHeight(40)
        self.setCursor(Qt.PointingHandCursor)
        self.setLayoutDirection(Qt.LeftToRight)

    def set_theme(self, theme):
        self.theme = theme
        self.update()

    def set_lang_style(self, font_family, _is_rtl):
        self.font_family = font_family
        self.update()

    def enterEvent(self, e):
        self._hovered = True
        self.update()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._hovered = False
        self.update()
        super().leaveEvent(e)

    def paintEvent(self, _e):
        t = self.theme
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        path = QPainterPath()
        path.addRoundedRect(r, 14.0, 14.0)

        g = QLinearGradient(r.topLeft(), r.bottomRight())
        if self._hovered:
            g.setColorAt(0.0, QColor(t["accent2"]).lighter(108))
            g.setColorAt(1.0, QColor(t["accent"]).lighter(106))
        else:
            g.setColorAt(0.0, QColor(t["wine"]))
            g.setColorAt(0.5, QColor(t["accent"]))
            g.setColorAt(1.0, QColor(t["wine"]))
        p.fillPath(path, g)
        p.setPen(QPen(QColor(255, 255, 255, 90), 1.1))
        p.drawPath(path)

        tg_pm = vec_icon("telegram", "#ffffff", 22).pixmap(22, 22)
        p.drawPixmap(12, int(r.center().y() - 11), tg_pm)
        p.drawPixmap(int(r.right() - 34), int(r.center().y() - 11), tg_pm)

        f = QFont(self.font_family, 12.2)
        f.setWeight(QFont.ExtraBold)
        p.setFont(f)
        p.setPen(QColor("#ffffff"))
        p.drawText(r, Qt.AlignCenter, f"\u200e{self.text()}\u200e")
        p.end()


class CustomColorSwatch(QPushButton):
    """Rainbow color-wheel swatch button for picking any custom neon theme color."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(22, 22)
        self.setCursor(Qt.PointingHandCursor)
        self.custom_color = "#ec4899"
        self.active = False
        self.ring_color = "#ffffff"
        self.bg_color = "#180d2c"

    def set_state(self, custom_color, active, ring_color, bg_color):
        self.custom_color = _norm_hex(custom_color)
        self.active = active
        self.ring_color = ring_color
        self.bg_color = bg_color
        self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        cx, cy = self.width() / 2.0, self.height() / 2.0
        r = min(cx, cy) - 1.5

        # Outer rainbow conic ring
        cg = QConicalGradient(QPointF(cx, cy), 90.0)
        cg.setColorAt(0.00, QColor("#ff2e63"))
        cg.setColorAt(0.17, QColor("#ff9800"))
        cg.setColorAt(0.33, QColor("#fde047"))
        cg.setColorAt(0.50, QColor("#18e084"))
        cg.setColorAt(0.67, QColor("#1cb5ff"))
        cg.setColorAt(0.83, QColor("#a855f7"))
        cg.setColorAt(1.00, QColor("#ff2e63"))

        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(cg))
        p.drawEllipse(QPointF(cx, cy), r, r)

        # Inner circle: chosen custom color when active, otherwise subtle dark/light center with "+"
        ir = r - 3.0
        if self.active:
            p.setBrush(QColor(self.custom_color))
            p.setPen(QPen(QColor(self.ring_color), 1.5))
            p.drawEllipse(QPointF(cx, cy), ir, ir)
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(self.ring_color), 1.8))
            p.drawEllipse(QPointF(cx, cy), r, r)
        else:
            p.setBrush(QColor(self.bg_color))
            p.setPen(Qt.NoPen)
            p.drawEllipse(QPointF(cx, cy), ir, ir)
            p.setPen(_pen(self.ring_color, 1.5))
            arm = 3.0
            p.drawLine(QPointF(cx - arm, cy), QPointF(cx + arm, cy))
            p.drawLine(QPointF(cx, cy - arm), QPointF(cx, cy + arm))
            if self.underMouse():
                p.setBrush(Qt.NoBrush)
                p.setPen(QPen(QColor(self.ring_color), 1.5))
                p.drawEllipse(QPointF(cx, cy), r, r)
        p.end()


class NavTabButton(QPushButton):
    """Bottom navigation dock tab button."""

    def __init__(self, icon_kind, label, parent=None):
        super().__init__(parent)
        self.icon_kind = icon_kind
        self.label_text = label
        self.theme = THEMES["violet"]
        self.font_family = active_font_family("en")
        self.active = False
        self._hovered = False
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(54)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def set_theme(self, theme):
        self.theme = theme
        self.update()

    def set_label(self, label):
        self.label_text = label
        self.update()

    def set_lang_style(self, font_family, _is_rtl):
        self.font_family = font_family
        self.update()

    def set_active(self, active):
        self.active = active
        self.update()

    def enterEvent(self, e):
        self._hovered = True
        self.update()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._hovered = False
        self.update()
        super().leaveEvent(e)

    def paintEvent(self, _e):
        t = self.theme
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()

        if self.active:
            rg = QRadialGradient(w / 2.0, h * 0.45, w * 0.55)
            ac = QColor(t["accent"])
            ac.setAlpha(42 if t["dark"] else 26)
            rg.setColorAt(0.0, ac)
            rg.setColorAt(1.0, QColor(ac.red(), ac.green(), ac.blue(), 0))
            p.setPen(Qt.NoPen)
            p.setBrush(rg)
            p.drawRoundedRect(QRectF(4, 3, w - 8, h - 6), 12, 12)

            p.setBrush(QColor(t["accent2"] if t["dark"] else t["accent"]))
            p.drawRoundedRect(QRectF(w * 0.28, h - 3.5, w * 0.44, 2.8), 1.4, 1.4)

        ic_col = t["accent2"] if (self.active and t["dark"]) else (
            t["accent"] if self.active else (t["text"] if self._hovered else t["muted"]))
        gear_pm = load_asset_pixmap(os.path.join("assets", "settings_gears.png")) if self.icon_kind == "gear" else None
        if gear_pm is not None:
            ic_sz = 22
            p.save()
            p.setRenderHint(QPainter.SmoothPixmapTransform)
            if not self.active and not self._hovered:
                p.setOpacity(0.76)
            scaled = gear_pm.scaled(ic_sz * 2, ic_sz * 2, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            scaled.setDevicePixelRatio(2.0)
            dw, dh = scaled.width() / 2.0, scaled.height() / 2.0
            p.drawPixmap(QPointF((w - dw) / 2.0, 7.0 + (ic_sz - dh) / 2.0), scaled)
            p.restore()
        else:
            ic_sz = 20
            pm = vec_icon(self.icon_kind, ic_col, ic_sz).pixmap(ic_sz, ic_sz)
            p.drawPixmap(int((w - ic_sz) / 2.0), 8, pm)

        f = QFont(self.font_family, 9.2)
        f.setWeight(QFont.Bold if self.active else QFont.Medium)
        p.setFont(f)
        p.setPen(QColor(t["text"] if self.active else (t["text"] if self._hovered else t["muted"])))
        p.drawText(QRectF(0, 29, w, 20), Qt.AlignCenter, self.label_text)
        p.end()


# Video color modes
COLOR_MODES = {
    "709": dict(range="tv", gamma=None, str_key="color_709"),
    "full": dict(range="pc", gamma=None, str_key="color_full"),
    "dark": dict(range="tv", gamma=0.88, str_key="color_dark"),
}

QSS = Template("""
QWidget { background:transparent; color:$text; font-family:'$font_family'; font-size:13px; font-weight:400; }
QLabel { background:transparent; color:$text; }
QLabel#sec { color:$text; font-size:13.5px; font-weight:700; }
QLabel#subsec { color:$muted; font-size:11.5px; font-weight:600; }
QLabel#muted { color:$muted; font-size:11.2px; font-weight:400; }
QLabel#brand_white { font-size:16.5px; font-weight:900; color:$text; letter-spacing:2.2px; }
QLabel#brand_accent { font-size:16.5px; font-weight:900; color:$accent2; letter-spacing:2.2px; }
QLabel#page_title { font-size:18px; font-weight:800; color:$text; }
QLabel#path_pill {
    background:$card2; border:1px solid $border; border-radius:9px;
    padding:0px 9px; color:$muted; font-size:10.8px; font-weight:500;
}
QPushButton#path_act {
    font-weight:600; font-size:11.3px; background:$card2; border:1px solid $border;
    border-radius:9px; padding:0px 8px; color:$text;
}
QPushButton#path_act:hover { border-color:$accent2; background:$card; }
QPushButton {
    font-weight:600; font-size:12.5px; background:$card2; border:1px solid $border;
    border-radius:11px; padding:8px 14px; color:$text;
}
QPushButton:hover { border-color:$accent2; background:$card; }
QPushButton:disabled { color:$muted; border-color:$border; }
QPushButton#hdr_btn {
    background:$card2; border:1px solid $border; border-radius:11px; padding:0px;
}
QPushButton#hdr_btn:hover { border-color:$accent2; }
QPushButton#lang_btn {
    background:$card2; border:1px solid $border; border-radius:10px;
    padding:0px 10px; font-size:11.5px; font-weight:700; color:$accent2;
}
QPushButton#lang_btn:hover { border-color:$accent2; background:$card; }
QPushButton#win_btn {
    background:$card2; border:1px solid $border; border-radius:10px; padding:0px;
}
QPushButton#win_btn:hover { border-color:$accent2; }
QPushButton#win_close {
    background:$card2; border:1px solid $border; border-radius:10px; padding:0px;
}
QPushButton#win_close:hover { background:#e11d48; border-color:#fb7185; }
QPushButton#mini { padding:6px; border-radius:10px; }
QComboBox {
    background:$card2; border:1px solid $border; border-radius:11px;
    padding:6px 12px; color:$text; font-weight:500;
}
QComboBox::drop-down { border:none; width:0px; }
QComboBox::down-arrow { image:none; width:0px; height:0px; }
QComboBox QAbstractItemView {
    background:$card; border:1px solid $border_hi; border-radius:10px;
    selection-background-color:$accent; selection-color:$accent_text;
    outline:0; padding:4px;
}
QScrollArea { border:none; background:transparent; }
QScrollBar:vertical { background:transparent; width:6px; margin:4px 0; }
QScrollBar::handle:vertical { background:$border; border-radius:3px; min-height:28px; }
QScrollBar::handle:vertical:hover { background:$accent; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height:0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background:transparent; }
QToolTip {
    background:$card; color:$text; border:1px solid $accent;
    border-radius:9px; padding:7px 11px; font-family:'$font_family';
    font-size:11.8px; font-weight:500;
}
""")

ENC_STR_KEYS = {
    "h264_nvenc": "enc_nvenc",
    "h264_amf": "enc_amf",
    "h264_qsv": "enc_qsv",
    "libx264": "enc_x264",
}

# Support creator links — edit here: ("Button label", "https://...")
SUPPORT_LINKS = [
    ("@SiLYEV", "https://t.me/SiLYEV"),
]

MOD_KEYS = ["none", "ctrl", "alt", "ctrl+shift", "ctrl+alt"]
MOD_FIXED = {"ctrl": "Ctrl", "alt": "Alt", "ctrl+shift": "Ctrl+Shift", "ctrl+alt": "Ctrl+Alt"}
MOD_BITS = {"none": 0, "ctrl": 2, "alt": 1, "ctrl+shift": 6, "ctrl+alt": 3}
KEYS = [f"F{i}" for i in range(1, 13)] + [chr(c) for c in range(ord("A"), ord("Z") + 1)]
FALLBACK_HOTKEYS = [
    ("none", "F9"),
    ("none", "F10"),
    ("none", "F8"),
    ("ctrl+shift", "F9"),
    ("ctrl+alt", "F9"),
    ("ctrl+shift", "R"),
]
BEEP_ON = [True]


def hk_codes(mod, key):
    vk = 0x6F + int(key[1:]) if key.startswith("F") and len(key) > 1 else ord(key)
    return MOD_BITS.get(mod, 0), vk


# ───────────────────────── Win32 / COM (ctypes) ─────────────────────────
if IS_WIN:
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    ole32 = ctypes.windll.ole32
    dwmapi = ctypes.windll.dwmapi

    user32.GetForegroundWindow.restype = c_void_p
    user32.PostThreadMessageW.argtypes = [wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user32.GetWindowThreadProcessId.argtypes = [c_void_p, POINTER(wintypes.DWORD)]
    user32.GetClassNameW.argtypes = [c_void_p, c_wchar_p, c_int]
    user32.IsWindowVisible.argtypes = [c_void_p]
    user32.GetWindowTextLengthW.argtypes = [c_void_p]
    user32.GetWindowTextW.argtypes = [c_void_p, c_wchar_p, c_int]
    user32.GetWindowLongW.argtypes = [c_void_p, c_int]
    kernel32.CreateEventW.restype = c_void_p
    kernel32.CreateEventW.argtypes = [c_void_p, c_int, c_int, c_void_p]
    kernel32.WaitForSingleObject.argtypes = [c_void_p, c_ulong]
    kernel32.CloseHandle.argtypes = [c_void_p]
    kernel32.OpenProcess.restype = c_void_p
    kernel32.OpenProcess.argtypes = [c_ulong, c_int, c_ulong]
    kernel32.QueryFullProcessImageNameW.argtypes = [c_void_p, c_ulong, c_wchar_p, POINTER(c_ulong)]
else:
    user32 = kernel32 = ole32 = dwmapi = None

SHELL_CLASSES = {"Shell_TrayWnd", "Shell_SecondaryTrayWnd", "Progman", "WorkerW"}


def proc_name(pid):
    if not IS_WIN:
        return "?"
    h = kernel32.OpenProcess(0x1000, 0, pid)
    if not h:
        return "?"
    try:
        buf = ctypes.create_unicode_buffer(520)
        size = c_ulong(520)
        if kernel32.QueryFullProcessImageNameW(h, 0, buf, byref(size)):
            return os.path.basename(buf.value)
    finally:
        kernel32.CloseHandle(h)
    return "?"


def foreground_target():
    if not IS_WIN:
        return None
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return None
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, byref(pid))
    if pid.value in (0, os.getpid()):
        return None
    cls = ctypes.create_unicode_buffer(64)
    user32.GetClassNameW(hwnd, cls, 64)
    if cls.value in SHELL_CLASSES:
        return None
    return pid.value


WNDENUMPROC = WINFUNCTYPE(c_int, c_void_p, c_void_p)


def list_windows():
    if not IS_WIN:
        return []
    found = {}
    own = os.getpid()

    def cb(hwnd, _):
        try:
            if not user32.IsWindowVisible(hwnd):
                return 1
            n = user32.GetWindowTextLengthW(hwnd)
            if n == 0:
                return 1
            cloaked = c_int(0)
            dwmapi.DwmGetWindowAttribute(c_void_p(hwnd), 14, byref(cloaked), 4)
            if cloaked.value:
                return 1
            if user32.GetWindowLongW(hwnd, -20) & 0x80:
                return 1
            pid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, byref(pid))
            if pid.value in (own, 0) or pid.value in found:
                return 1
            buf = ctypes.create_unicode_buffer(n + 1)
            user32.GetWindowTextW(hwnd, buf, n + 1)
            found[pid.value] = (f"{proc_name(pid.value)} — {buf.value[:30]}", hwnd)
        except Exception:
            pass
        return 1

    user32.EnumWindows(WNDENUMPROC(cb), 0)
    return sorted([(p, v[0], v[1]) for p, v in found.items()], key=lambda x: x[1].lower())


def foreground_hwnd():
    if not IS_WIN:
        return None
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return None
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, byref(pid))
    if pid.value in (0, os.getpid()):
        return None
    cls = ctypes.create_unicode_buffer(64)
    user32.GetClassNameW(hwnd, cls, 64)
    if cls.value in SHELL_CLASSES:
        return None
    return hwnd


class RECT(Structure):
    _fields_ = [("left", c_long), ("top", c_long), ("right", c_long), ("bottom", c_long)]


MONENUMPROC = WINFUNCTYPE(c_int, c_void_p, c_void_p, POINTER(RECT), c_void_p)


def monitor_rects():
    if not IS_WIN:
        return [(0, 0, 1920, 1080)]
    out = []

    def cb(hm, hdc, lprc, data):
        r = lprc.contents
        out.append((r.left, r.top, r.right, r.bottom))
        return 1

    try:
        user32.EnumDisplayMonitors(None, None, MONENUMPROC(cb), 0)
    except Exception:
        pass
    if not out:
        out.append((0, 0, user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)))
    out.sort(key=lambda r: (not (r[0] <= 0 < r[2] and r[1] <= 0 < r[3]), r[0], r[1]))
    return out


def window_rect(hwnd):
    if not IS_WIN:
        return None
    r = RECT()
    if dwmapi.DwmGetWindowAttribute(c_void_p(hwnd), 9, byref(r), ctypes.sizeof(r)) != 0:
        if not user32.GetWindowRect(c_void_p(hwnd), byref(r)):
            return None
    return r.left, r.top, r.right, r.bottom


# --- COM helpers ---
class GUID(Structure):
    _fields_ = [("D1", c_uint32), ("D2", c_ushort), ("D3", c_ushort), ("D4", c_ubyte * 8)]


def _guid(s):
    return GUID.from_buffer_copy(uuid.UUID(s).bytes_le)


IID_IUnknown = "00000000-0000-0000-C000-000000000046"
IID_IAgile = "94EA2B94-E9CC-49E0-C0FF-EE64CA8F5B90"
IID_Handler = "41D949AB-9862-444A-80F6-C261334DA5EB"
G_AUDIOCLIENT = _guid("1CB9AD4C-DBFA-4C32-B178-C2F568A703B2")
G_CAPTURECLIENT = _guid("C8ADBD64-E71E-48A0-A4DE-185C395CD317")
_OK_IIDS = {uuid.UUID(x).bytes_le for x in (IID_IUnknown, IID_IAgile, IID_Handler)}


def vcall(obj, idx, argtypes, *args):
    vt = ctypes.cast(c_void_p(obj), POINTER(c_void_p))[0]
    tbl = ctypes.cast(c_void_p(vt), POINTER(c_void_p))
    fn = WINFUNCTYPE(c_long, c_void_p, *argtypes)(tbl[idx])
    return fn(c_void_p(obj), *args)


class ACT_PARAMS(Structure):
    _fields_ = [("ActivationType", c_uint32), ("TargetProcessId", c_uint32),
                ("ProcessLoopbackMode", c_uint32)]


class BLOB(Structure):
    _fields_ = [("cbSize", c_ulong), ("pBlobData", c_void_p)]


class PROPVARIANT(Structure):
    _fields_ = [("vt", c_ushort), ("r1", c_ushort), ("r2", c_ushort), ("r3", c_ushort),
                ("blob", BLOB)]


class WFX(Structure):
    _pack_ = 1
    _fields_ = [("tag", c_ushort), ("ch", c_ushort), ("rate", c_uint32), ("avg", c_uint32),
                ("align", c_ushort), ("bits", c_ushort), ("cb", c_ushort)]


_QI = WINFUNCTYPE(c_long, c_void_p, POINTER(GUID), POINTER(c_void_p))
_ADDREF = WINFUNCTYPE(c_ulong, c_void_p)
_REL = WINFUNCTYPE(c_ulong, c_void_p)
_ACT = WINFUNCTYPE(c_long, c_void_p, c_void_p)


class _VTBL(Structure):
    _fields_ = [("QueryInterface", _QI), ("AddRef", _ADDREF),
                ("Release", _REL), ("ActivateCompleted", _ACT)]


class _HANDLER(Structure):
    _fields_ = [("vtbl", POINTER(_VTBL))]


RATE = 48000
BPF = 4  # 2ch × 16bit


def activate_loopback(pid, include):
    mm = ctypes.windll.LoadLibrary("Mmdevapi.dll")
    params = ACT_PARAMS(1, pid, 0 if include else 1)
    pv = PROPVARIANT()
    pv.vt = 65  # VT_BLOB
    pv.blob.cbSize = ctypes.sizeof(params)
    pv.blob.pBlobData = ctypes.addressof(params)
    done = threading.Event()

    def qi(this, riid, ppv):
        raw = ctypes.string_at(ctypes.addressof(riid.contents), 16)
        if raw in _OK_IIDS:
            ppv[0] = this
            return 0
        ppv[0] = None
        return -2147467262

    def addref(this):
        return 1

    def release(this):
        return 1

    def completed(this, op):
        done.set()
        return 0

    vtbl = _VTBL(_QI(qi), _ADDREF(addref), _REL(release), _ACT(completed))
    handler = _HANDLER()
    handler.vtbl = ctypes.pointer(vtbl)
    op = c_void_p()
    hr = mm.ActivateAudioInterfaceAsync(
        c_wchar_p("VAD\\Process_Loopback"), byref(G_AUDIOCLIENT), byref(pv),
        byref(handler), byref(op))
    if hr < 0:
        raise OSError(f"ActivateAudioInterfaceAsync 0x{hr & 0xFFFFFFFF:08X}")
    if not done.wait(6):
        raise OSError("timeout")
    res, punk = c_long(0), c_void_p()
    vcall(op.value, 3, [POINTER(c_long), POINTER(c_void_p)], byref(res), byref(punk))
    vcall(op.value, 2, [])
    if res.value < 0 or not punk.value:
        raise OSError(f"Activate 0x{res.value & 0xFFFFFFFF:08X}")
    return punk.value


def run_loopback(pid, include, sink, stop_ev):
    ole32.CoInitializeEx(None, 0)
    client = cap = ev = None
    try:
        client = activate_loopback(pid, include)
        fmt = WFX(1, 2, RATE, RATE * BPF, BPF, 16, 0)
        flags = 0x00020000 | 0x00040000 | 0x80000000 | 0x08000000
        hr = vcall(client, 3, [c_int, c_uint32, c_longlong, c_longlong, c_void_p, c_void_p],
                   0, flags, 200000, 0, ctypes.addressof(fmt), None)
        if hr < 0:
            raise OSError(f"Initialize 0x{hr & 0xFFFFFFFF:08X}")
        ev = kernel32.CreateEventW(None, 0, 0, None)
        vcall(client, 13, [c_void_p], ev)
        capp = c_void_p()
        hr = vcall(client, 14, [c_void_p, POINTER(c_void_p)],
                   ctypes.addressof(G_CAPTURECLIENT), byref(capp))
        if hr < 0 or not capp.value:
            raise OSError(f"GetService 0x{hr & 0xFFFFFFFF:08X}")
        cap = capp.value
        if vcall(client, 10, []) < 0:
            raise OSError("Start")
        data, frames, fl = c_void_p(), c_uint32(), c_uint32()
        dp, qpc, n = c_uint64(), c_uint64(), c_uint32()
        while not stop_ev.is_set():
            kernel32.WaitForSingleObject(ev, 30)
            while True:
                if vcall(cap, 5, [POINTER(c_uint32)], byref(n)) < 0 or n.value == 0:
                    break
                hr = vcall(cap, 3, [POINTER(c_void_p), POINTER(c_uint32), POINTER(c_uint32),
                                    POINTER(c_uint64), POINTER(c_uint64)],
                           byref(data), byref(frames), byref(fl), byref(dp), byref(qpc))
                if hr < 0 or not data.value:
                    break
                nbytes = frames.value * BPF
                chunk = bytes(nbytes) if fl.value & 2 else ctypes.string_at(data.value, nbytes)
                vcall(cap, 4, [c_uint32], frames.value)
                sink(chunk)
        vcall(client, 11, [])
    finally:
        for o in (cap, client):
            if o:
                try:
                    vcall(o, 2, [])
                except Exception:
                    pass
        if ev:
            kernel32.CloseHandle(ev)
        ole32.CoUninitialize()


class AudioFeeder:
    """Captures system/app audio via WASAPI loopback and streams PCM over local TCP to ffmpeg."""

    def __init__(self, mode, pid=None, err_target_msg="Target application not found"):
        self.mode, self.pid, self.error = mode, pid, None
        self.err_target_msg = err_target_msg
        self.q, self.lock = collections.deque(), threading.Lock()
        self.stop_ev = threading.Event()
        self.srv = socket.socket()
        self.srv.bind(("127.0.0.1", 0))
        self.srv.listen(1)
        self.port = self.srv.getsockname()[1]
        threading.Thread(target=self.run, daemon=True).start()

    def push(self, chunk):
        with self.lock:
            self.q.append(chunk)

    def capture(self):
        try:
            if self.mode == "system":
                pid, include = os.getpid(), False
            else:
                pid, include = self.pid, True
                t_end = time.monotonic() + 12
                while not pid and not self.stop_ev.is_set() and time.monotonic() < t_end:
                    pid = foreground_target()
                    if not pid:
                        time.sleep(0.15)
                if not pid:
                    self.error = self.err_target_msg
                    return
            run_loopback(pid, include, self.push, self.stop_ev)
        except Exception as e:
            if not self.stop_ev.is_set():
                self.error = str(e)[:90]

    def run(self):
        try:
            self.srv.settimeout(15)
            conn, _ = self.srv.accept()
            conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            conn.settimeout(None)
        except Exception:
            return
        t0, sent = time.monotonic(), 0
        threading.Thread(target=self.capture, daemon=True).start()
        try:
            while not self.stop_ev.is_set():
                time.sleep(0.01)
                with self.lock:
                    chunks = list(self.q)
                    self.q.clear()
                for c in chunks:
                    conn.sendall(c)
                    sent += len(c) // BPF
                lag = int((time.monotonic() - t0) * RATE) - sent
                if lag > RATE * 0.06:
                    conn.sendall(bytes(lag * BPF))
                    sent += lag
        except Exception:
            pass
        finally:
            try:
                conn.close()
            except Exception:
                pass

    def stop(self):
        self.stop_ev.set()
        try:
            self.srv.close()
        except Exception:
            pass


# ───────────────────────── سایر ابزارها ─────────────────────────
class Bus(QObject):
    hotkey = Signal()
    hk_bound = Signal(str, str, bool)  # (mod, key, used_fallback)
    hkfail = Signal()
    probed = Signal(list, list)
    stopped = Signal(str)


HK_THREAD = {"id": None}


def hotkey_loop(bus, init_mod, init_key):
    """Global hotkey thread with smart startup fallback and clean unregistration on exit."""
    if not IS_WIN:
        return
    u = ctypes.windll.user32
    msg = wintypes.MSG()
    u.PeekMessageW(ctypes.byref(msg), None, 0x400, 0x400, 0)
    HK_THREAD["id"] = kernel32.GetCurrentThreadId()

    def try_reg(m_bits, vk):
        u.UnregisterHotKey(None, 1)
        return bool(u.RegisterHotKey(None, 1, m_bits | 0x4000, vk))

    # Startup registration: try user preference first, then seamless fallbacks if taken by another app.
    bound = False
    m0, v0 = hk_codes(init_mod, init_key)
    if try_reg(m0, v0):
        bus.hk_bound.emit(init_mod, init_key, False)
        bound = True
    else:
        for fm, fk in FALLBACK_HOTKEYS:
            if (fm, fk) == (init_mod, init_key):
                continue
            mb, vk = hk_codes(fm, fk)
            if try_reg(mb, vk):
                bus.hk_bound.emit(fm, fk, True)
                bound = True
                break
    if not bound:
        bus.hkfail.emit()

    while u.GetMessageW(ctypes.byref(msg), None, 0, 0) != 0:
        if msg.message == 0x0312:
            bus.hotkey.emit()
        elif msg.message == 0x8001:
            if try_reg(msg.wParam, msg.lParam):
                bus.hk_bound.emit("", "", False)
            else:
                bus.hkfail.emit()
        elif msg.message == 0x8002:
            u.UnregisterHotKey(None, 1)
            break
    u.UnregisterHotKey(None, 1)


def probe(bus):
    avail = []
    if FFMPEG:
        for name in ("h264_nvenc", "h264_amf", "h264_qsv"):
            try:
                r = subprocess.run(
                    [FFMPEG, "-hide_banner", "-loglevel", "error", "-f", "lavfi",
                     "-i", "color=black:s=640x360:r=30", "-frames:v", "5",
                     "-c:v", name, "-f", "null", "-"],
                    capture_output=True, timeout=15, creationflags=NOWIN)
                if r.returncode == 0:
                    avail.append(name)
            except Exception:
                pass
    mics = []
    if FFMPEG:
        try:
            r = subprocess.run(
                [FFMPEG, "-hide_banner", "-list_devices", "true", "-f", "dshow", "-i", "dummy"],
                capture_output=True, timeout=10, creationflags=NOWIN)
            txt = r.stderr.decode("utf-8", "ignore")
            for n in re.findall(r'"([^"]+)"\s+\(audio\)', txt):
                if n not in mics:
                    mics.append(n)
        except Exception:
            pass
    avail.append("libx264")
    bus.probed.emit(avail, mics)


def enc_args(enc, fps):
    if enc == "h264_nvenc":
        return ["-c:v", "h264_nvenc", "-preset", "p5", "-tune", "hq", "-rc", "vbr",
                "-cq", "27", "-b:v", "0", "-spatial_aq", "1", "-profile:v", "high"]
    if enc == "h264_amf":
        return ["-c:v", "h264_amf", "-quality", "balanced", "-rc", "cqp",
                "-qp_i", "24", "-qp_p", "26", "-profile:v", "high"]
    if enc == "h264_qsv":
        return ["-c:v", "h264_qsv", "-preset", "medium", "-global_quality", "25"]
    preset = "veryfast" if fps <= 30 else "superfast"
    return ["-c:v", "libx264", "-preset", preset, "-crf", "23", "-profile:v", "high"]


def human_size(n):
    for u in ("B", "KB", "MB", "GB"):
        if n < 1024 or u == "GB":
            return f"{n:.0f} {u}" if u in ("B", "KB") else f"{n:.1f} {u}"
        n /= 1024


def _tone_wav(freqs, ms=110, vol=0.55):
    rate = 44100
    n = int(rate * ms / 1000)
    fade = int(rate * 0.008)
    frames = bytearray()
    for f in freqs:
        for k in range(n):
            a = min(1.0, k / fade, (n - k) / fade)
            frames += struct.pack("<h", int(32767 * vol * a * math.sin(2 * math.pi * f * k / rate)))
        frames += b"\x00\x00" * int(rate * 0.02)
    buf = io.BytesIO()
    w = wave.open(buf, "wb")
    w.setnchannels(1)
    w.setsampwidth(2)
    w.setframerate(rate)
    w.writeframes(bytes(frames))
    w.close()
    return buf.getvalue()


_BEEPS = {}


def beep(kind):
    if not (winsound and BEEP_ON[0]):
        return

    def run():
        try:
            if kind not in _BEEPS:
                _BEEPS[kind] = _tone_wav((880, 1320) if kind == "start" else (880, 520))
            winsound.PlaySound(_BEEPS[kind], winsound.SND_MEMORY)
        except Exception:
            try:
                winsound.Beep(880 if kind == "start" else 520, 150)
            except Exception:
                try:
                    winsound.MessageBeep()
                except Exception:
                    pass

    threading.Thread(target=run, daemon=True).start()


# ───────────────────────── پنجره‌ی اصلی ─────────────────────────
class Main(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("SYREX REC")
        self.setWindowFlags(
            Qt.FramelessWindowHint | Qt.Window | Qt.WindowMinimizeButtonHint | Qt.WindowSystemMenuHint
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)

        self._drag_pos = None
        self._glass_cards = []
        self._seg_pills = []
        self._neon_checks = []
        self._neon_combos = []
        self._sec_icons = []
        self._badge_labels = []
        self._nav_btns = []
        self._nav_divs = []
        self._support_btns = []

        s = self.load_settings()
        self.lang = s.get("lang", "en")
        if self.lang not in STRINGS:
            self.lang = "en"
        th = s.get("theme", "violet")
        self.light = bool(s.get("light", th == "light"))
        self.custom_color = _norm_hex(s.get("custom_color", "#ec4899"))
        self.theme = th if (th in THEMES or th == "custom") else "violet"
        self.res = s.get("res", 1080)
        self.fps = s.get("fps", 60)
        self.mon = s.get("monitor", 0)
        self.abr = s.get("abr", 128)
        self.a_sys = bool(s.get("a_sys", False))
        self.a_app = bool(s.get("a_app", False)) and not self.a_sys
        self.a_mic = bool(s.get("a_mic", False))
        self.mic_name = s.get("mic")
        self.out_dir = s.get("out_dir") or DEFAULT_OUT
        self.hk_mod = s.get("hk_mod", "none")
        self.hk_key = s.get("hk_key", "F9")
        self.active_hk_mod = self.hk_mod
        self.active_hk_key = self.hk_key
        self.hk_used_fallback = False
        self.hk_busy = False
        self.opt_count = bool(s.get("opt_count", True))
        self.opt_min = bool(s.get("opt_min", True))
        self.opt_beep = bool(s.get("opt_beep", True))
        self.opt_cursor = bool(s.get("opt_cursor", True))
        self.enc_pref = s.get("enc_pref", "auto")
        self.fmt = s.get("fmt", "mp4")
        self.ffmpeg_pick = s.get("ffmpeg")
        self.cap_mode = int(s.get("cap_mode", 0))
        self.region = s.get("region")
        self.region_mon = int(s.get("region_mon", 0))
        self.color_mode = s.get("color_mode", "709")
        if self.color_mode not in COLOR_MODES:
            self.color_mode = "709"
        self.ov_enabled = bool(s.get("ov_enabled", True))
        self.ov_capture = bool(s.get("ov_capture", True))
        self.ov_lock = bool(s.get("ov_lock", False))
        self.ov_pos = s.get("ov_pos", "tl")
        if self.ov_pos not in ("tl", "tc", "tr", "bl", "br"):
            self.ov_pos = "tl"
        self.ov_style = s.get("ov_style", "card")
        if self.ov_style not in ("card", "bar", "mini"):
            self.ov_style = "card"
        cp = s.get("ov_custom_pos")
        self.ov_custom_pos = cp if (isinstance(cp, list) and len(cp) == 2 and all(isinstance(v, int) for v in cp)) else None
        BEEP_ON[0] = self.opt_beep

        self.avail = ["libx264"]
        self.mics_found = None
        self.proc = None
        self.feeder = None
        self.fg_pid = None
        self.busy = False
        self.rec_active = False
        self.parts = []
        self.base = ""
        self.restarts = 0
        self.seg_t0 = 0.0
        self.cap = None
        self.warns = []
        self.ov = None
        self.region_indicator = None
        self.game_hud = None
        self.hud_previewing = False
        self.hw_mon = HardwareMonitor(self)
        self.hw_mon.updated.connect(self.on_hw_metrics)
        self.counting = 0
        self.err = []
        self.attempts = []
        self.attempt_i = 0
        self.cur_path = ""
        self.last_file = ""
        self.t0 = 0.0

        self.bus = Bus()
        self.bus.hotkey.connect(self.on_hotkey)
        self.bus.hk_bound.connect(self.on_hk_bound)
        self.bus.probed.connect(self.on_probed)
        self.bus.hkfail.connect(self.on_hkfail)
        self.bus.stopped.connect(self.on_stopped)

        target_w, target_h = 436, 816
        sc = QApplication.primaryScreen()
        if sc:
            ag = sc.availableGeometry()
            if ag.height() > 0:
                target_h = min(target_h, max(640, ag.height() - 36))
        self.setFixedSize(target_w, target_h)

        self.build_ui()
        self.refresh_audio_ui()
        self.refresh_cap_ui()
        self.apply_language()
        self.apply_theme()

        self.ticker = QTimer(self, interval=500, timeout=self.tick)
        self.countdown = QTimer(self, interval=1000, timeout=self.count_tick)
        self.ring_anim = QTimer(self, interval=40, timeout=self.ring.advance_phase)

        if not FFMPEG:
            self.set_status(self.tr_s("status_no_ffmpeg"), err=True,
                            ring_badge=self.tr_s("ring_ready"), ring_err=False)
        else:
            threading.Thread(target=probe, args=(self.bus,), daemon=True).start()
        threading.Thread(target=hotkey_loop, args=(self.bus, self.hk_mod, self.hk_key),
                         daemon=True).start()

    # ───── ترجمه ─────
    def tr_s(self, key, **kw):
        s = STRINGS[self.lang].get(key, STRINGS["en"].get(key, key))
        return s.format(**kw) if kw else s

    def is_rtl(self):
        return self.lang == "fa"

    def enc_label(self, enc):
        k = ENC_STR_KEYS.get(enc)
        return self.tr_s(k) if k else enc

    def mod_label(self, mod):
        if mod == "none":
            return self.tr_s("mod_none")
        return MOD_FIXED.get(mod, mod)

    def hk_label(self, mod=None, key=None):
        m = self.active_hk_mod if mod is None else mod
        k = self.active_hk_key if key is None else key
        return k if m == "none" else f"{self.mod_label(m)}+{k}"

    # ───── نقاشی پس‌زمینه‌ی نئونی و قاب پنجره ─────
    def paintEvent(self, _e):
        t = self.cur_theme()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(2.0, 2.0, -2.0, -2.0)
        rad = 26.0
        clip = QPainterPath()
        clip.addRoundedRect(r, rad, rad)
        p.setClipPath(clip)

        bg = QLinearGradient(r.topLeft(), r.bottomRight())
        bg.setColorAt(0.0, QColor(t["bg"]))
        bg.setColorAt(0.45, QColor(t["bg2"]))
        bg.setColorAt(1.0, QColor(t["bg"]))
        p.fillRect(r, bg)

        acc = QColor(t["accent"])
        acc2 = QColor(t["accent2"])

        if t["dark"]:
            h1 = QRadialGradient(r.width() * 0.50, r.height() * 0.22, r.width() * 0.65)
            h1.setColorAt(0.0, QColor(acc.red(), acc.green(), acc.blue(), 72))
            h1.setColorAt(0.55, QColor(acc.red(), acc.green(), acc.blue(), 18))
            h1.setColorAt(1.0, QColor(acc.red(), acc.green(), acc.blue(), 0))
            p.fillRect(r, h1)

            h2 = QRadialGradient(r.width() * 0.85, r.height() * 0.72, r.width() * 0.55)
            h2.setColorAt(0.0, QColor(acc2.red(), acc2.green(), acc2.blue(), 36))
            h2.setColorAt(1.0, QColor(acc2.red(), acc2.green(), acc2.blue(), 0))
            p.fillRect(r, h2)

            for x1, y1, x2, y2, alpha, width in (
                (0.02, 0.34, 0.42, 0.04, 34, 3.0),
                (0.62, 0.40, 1.02, 0.24, 52, 2.4),
                (-0.02, 0.43, 0.26, 0.30, 62, 2.6),
                (0.70, 0.90, 1.04, 0.74, 42, 2.4),
            ):
                sg = QLinearGradient(r.width() * x1, r.height() * y1, r.width() * x2, r.height() * y2)
                sg.setColorAt(0.0, QColor(acc2.red(), acc2.green(), acc2.blue(), 0))
                sg.setColorAt(0.5, QColor(acc2.red(), acc2.green(), acc2.blue(), alpha))
                sg.setColorAt(1.0, QColor(acc2.red(), acc2.green(), acc2.blue(), 0))
                p.setPen(QPen(QBrush(sg), width))
                p.drawLine(QPointF(r.width() * x1, r.height() * y1),
                           QPointF(r.width() * x2, r.height() * y2))
        else:
            h1 = QRadialGradient(r.width() * 0.50, r.height() * 0.18, r.width() * 0.65)
            h1.setColorAt(0.0, QColor(acc.red(), acc.green(), acc.blue(), 26))
            h1.setColorAt(1.0, QColor(acc.red(), acc.green(), acc.blue(), 0))
            p.fillRect(r, h1)

        p.setClipping(False)

        frame_g = QLinearGradient(r.topLeft(), r.bottomRight())
        frame_g.setColorAt(0.0, QColor(t["border_hi"]))
        frame_g.setColorAt(0.45, QColor(t["border"]))
        frame_g.setColorAt(1.0, QColor(t["border_hi"]))
        p.setPen(QPen(QBrush(frame_g), 1.8))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(r, rad, rad)
        p.end()

    # ───── جابه‌جایی پنجره با درگ هدر ─────
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and e.position().y() <= 68:
            self._drag_pos = e.globalPosition().toPoint() - self.frameGeometry().topLeft()
            e.accept()
            return
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self._drag_pos is not None and (e.buttons() & Qt.LeftButton):
            self.move(e.globalPosition().toPoint() - self._drag_pos)
            e.accept()
            return
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        self._drag_pos = None
        super().mouseReleaseEvent(e)

    # ───── تنظیمات فایل ─────
    def load_settings(self):
        try:
            with open(SETTINGS_PATH, encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}

    def save_settings(self):
        try:
            with open(SETTINGS_PATH, "w", encoding="utf-8") as f:
                json.dump(dict(lang=self.lang, theme=self.theme, custom_color=self.custom_color,
                               res=self.res, fps=self.fps,
                               monitor=self.mon, abr=self.abr, a_sys=self.a_sys, a_app=self.a_app,
                               a_mic=self.a_mic, mic=self.mic_name, out_dir=self.out_dir,
                               hk_mod=self.hk_mod, hk_key=self.hk_key, opt_count=self.opt_count,
                               opt_min=self.opt_min, opt_beep=self.opt_beep,
                               opt_cursor=self.opt_cursor, enc_pref=self.enc_pref, fmt=self.fmt,
                               cap_mode=self.cap_mode, region=self.region, ffmpeg=self.ffmpeg_pick,
                               light=self.light, region_mon=self.region_mon,
                               color_mode=self.color_mode, ov_enabled=self.ov_enabled,
                               ov_capture=self.ov_capture, ov_lock=self.ov_lock,
                               ov_pos=self.ov_pos, ov_style=self.ov_style,
                               ov_custom_pos=self.ov_custom_pos),
                          f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    # ───── سازنده‌های کمکی UI ─────
    def make_card(self, inner=False, pad=(14, 12, 14, 13), spacing=8):
        f = GlassCard(inner=inner)
        lay = QVBoxLayout(f)
        lay.setContentsMargins(*pad)
        lay.setSpacing(spacing)
        self._glass_cards.append(f)
        return f, lay

    def make_sec_header(self, text, icon_kind=None, accent_icon=True, small=False):
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        if icon_kind:
            ic_lbl = QLabel()
            ic_lbl.setFixedSize(18, 18)
            ic_lbl.setAlignment(Qt.AlignCenter)
            self._sec_icons.append((ic_lbl, icon_kind, 16, accent_icon))
            row.addWidget(ic_lbl)
        lbl = QLabel(text)
        lbl.setObjectName("subsec" if small else "sec")
        row.addWidget(lbl)
        row.addStretch()
        return row, lbl

    def make_badge(self, kind, size=56, height=None):
        h = size if height is None else height
        lbl = QLabel()
        lbl.setFixedSize(size, h)
        lbl.setAlignment(Qt.AlignCenter)
        self._badge_labels.append((lbl, kind, size, h))
        return lbl

    def make_seg_num(self, values, current, suffix, cb, crown_val=None):
        box = QWidget()
        box.setLayoutDirection(Qt.LeftToRight)
        row = QHBoxLayout(box)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        grp = QButtonGroup(box)
        grp.setExclusive(True)
        btns = []
        has_any_crown = crown_val in values
        for v in values:
            b = SegPillButton(f"\u200e{v}{suffix}", crown=(v == crown_val), top_pad=has_any_crown)
            b.setLayoutDirection(Qt.LeftToRight)
            b.setChecked(v == current)
            grp.addButton(b, v)
            row.addWidget(b)
            btns.append(b)
            self._seg_pills.append(b)
        grp.idClicked.connect(cb)
        return box, btns

    def make_seg_txt(self, items, current, cb):
        box = QWidget()
        row = QHBoxLayout(box)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        grp = QButtonGroup(box)
        grp.setExclusive(True)
        btns = []
        for v, label, icon_kind in items:
            b = SegPillButton(label, icon_kind=icon_kind)
            b.setChecked(v == current)
            grp.addButton(b, v)
            row.addWidget(b)
            btns.append(b)
            self._seg_pills.append(b)
        grp.idClicked.connect(cb)
        return box, btns

    def make_chk(self, text, checked, pill=False):
        c = NeonCheckBox(text, checked, pill=pill)
        self._neon_checks.append(c)
        return c

    def make_combo(self, height=34, centered=False):
        c = NeonComboBox(height=height, centered=centered)
        self._neon_combos.append(c)
        return c

    def make_scroll_page(self, spacing=10, margins=(16, 4, 16, 8)):
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setFrameShape(QFrame.NoFrame)
        inner = QWidget()
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(*margins)
        lay.setSpacing(spacing)
        scroll.setWidget(inner)
        return scroll, lay

    # ───── ساخت کامل UI ─────
    def build_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(2, 10, 2, 10)
        outer.setSpacing(6)

        # ══ هدر بالایی ══
        self.hdr_stack = QStackedWidget()
        self.hdr_stack.setFixedHeight(46)

        # هدر خانه
        hdr_home = QWidget()
        hh = QHBoxLayout(hdr_home)
        hh.setContentsMargins(16, 0, 16, 0)
        hh.setSpacing(7)

        logo = load_logo(36)
        if logo:
            logo.setDevicePixelRatio(2.0)
            ll = QLabel()
            ll.setPixmap(logo)
            ll.setFixedSize(38, 38)
            ll.setAlignment(Qt.AlignCenter)
            hh.addWidget(ll)

        brand_box = QWidget()
        brand_box.setLayoutDirection(Qt.LeftToRight)
        bl = QHBoxLayout(brand_box)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.setSpacing(5)
        b1 = QLabel("SYREX")
        b1.setObjectName("brand_white")
        b2 = QLabel("REC")
        b2.setObjectName("brand_accent")
        bl.addWidget(b1)
        bl.addWidget(b2)
        hh.addWidget(brand_box)
        hh.addStretch()

        self.mode_btn = QPushButton()
        self.mode_btn.setObjectName("hdr_btn")
        self.mode_btn.setFixedSize(34, 34)
        self.mode_btn.setIconSize(QSize(18, 18))
        self.mode_btn.setCursor(Qt.PointingHandCursor)
        self.mode_btn.clicked.connect(self.toggle_mode)

        self.min_btn_h = QPushButton()
        self.min_btn_h.setObjectName("win_btn")
        self.min_btn_h.setFixedSize(30, 30)
        self.min_btn_h.setIconSize(QSize(14, 14))
        self.min_btn_h.setCursor(Qt.PointingHandCursor)
        self.min_btn_h.clicked.connect(self.showMinimized)

        self.close_btn_h = QPushButton()
        self.close_btn_h.setObjectName("win_close")
        self.close_btn_h.setFixedSize(30, 30)
        self.close_btn_h.setIconSize(QSize(14, 14))
        self.close_btn_h.setCursor(Qt.PointingHandCursor)
        self.close_btn_h.clicked.connect(self.close)

        hh.addWidget(self.mode_btn)
        hh.addSpacing(4)
        hh.addWidget(self.min_btn_h)
        hh.addWidget(self.close_btn_h)
        self.hdr_stack.addWidget(hdr_home)

        # هدر صفحات داخلی (صدا و ذخیره / تنظیمات)
        hdr_sub = QWidget()
        hs = QHBoxLayout(hdr_sub)
        hs.setContentsMargins(16, 0, 16, 0)
        hs.setSpacing(7)

        self.sub_hero_icon = QLabel()
        self.sub_hero_icon.setFixedSize(36, 36)
        self.sub_hero_icon.setAlignment(Qt.AlignCenter)
        self.sub_title_lbl = QLabel()
        self.sub_title_lbl.setObjectName("page_title")

        self.lang_btn = QPushButton("FA")
        self.lang_btn.setObjectName("lang_btn")
        self.lang_btn.setFixedHeight(30)
        self.lang_btn.setCursor(Qt.PointingHandCursor)
        self.lang_btn.clicked.connect(self.toggle_language)

        self.back_btn = QPushButton()
        self.back_btn.setObjectName("hdr_btn")
        self.back_btn.setFixedSize(34, 34)
        self.back_btn.setIconSize(QSize(18, 18))
        self.back_btn.setCursor(Qt.PointingHandCursor)
        self.back_btn.clicked.connect(lambda: self.switch_page(0))

        self.min_btn_s = QPushButton()
        self.min_btn_s.setObjectName("win_btn")
        self.min_btn_s.setFixedSize(30, 30)
        self.min_btn_s.setIconSize(QSize(14, 14))
        self.min_btn_s.setCursor(Qt.PointingHandCursor)
        self.min_btn_s.clicked.connect(self.showMinimized)

        self.close_btn_s = QPushButton()
        self.close_btn_s.setObjectName("win_close")
        self.close_btn_s.setFixedSize(30, 30)
        self.close_btn_s.setIconSize(QSize(14, 14))
        self.close_btn_s.setCursor(Qt.PointingHandCursor)
        self.close_btn_s.clicked.connect(self.close)

        hs.addWidget(self.sub_hero_icon)
        hs.addWidget(self.sub_title_lbl)
        hs.addStretch()
        hs.addWidget(self.lang_btn)
        hs.addWidget(self.back_btn)
        hs.addSpacing(3)
        hs.addWidget(self.min_btn_s)
        hs.addWidget(self.close_btn_s)
        self.hdr_stack.addWidget(hdr_sub)

        outer.addWidget(self.hdr_stack)

        # ══ صفحات مرکزی (۲ تب) ══
        self.pages = QStackedWidget()
        self.pages.addWidget(self.build_home_page())
        self.pages.addWidget(self.build_settings_page())
        outer.addWidget(self.pages, 1)

        # ══ نوار ناوبری پایین ══
        nav_wrap = QWidget()
        nw = QHBoxLayout(nav_wrap)
        nw.setContentsMargins(16, 2, 16, 2)
        self.nav_card = GlassCard(inner=False)
        self._glass_cards.append(self.nav_card)
        nl = QHBoxLayout(self.nav_card)
        nl.setContentsMargins(6, 3, 6, 3)
        nl.setSpacing(2)

        nav_items = [
            (0, "home", "nav_home"),
            (1, "gear", "nav_settings"),
        ]
        for idx, (page_i, icon_k, _str_k) in enumerate(nav_items):
            if idx > 0:
                div = QFrame()
                div.setFixedWidth(1)
                div.setFixedHeight(28)
                self._nav_divs.append(div)
                nl.addWidget(div)
            btn = NavTabButton(icon_k, "")
            btn.clicked.connect(lambda _, pi=page_i: self.switch_page(pi))
            self._nav_btns.append(btn)
            nl.addWidget(btn)

        nw.addWidget(self.nav_card)
        outer.addWidget(nav_wrap)

        self.switch_page(0)

    # ───── صفحه‌ی ۱: خانه ─────
    def build_home_page(self):
        scroll, lay = self.make_scroll_page(spacing=0, margins=(16, 4, 16, 6))

        ring_row = QHBoxLayout()
        ring_row.setContentsMargins(0, 0, 0, 0)
        self.ring = RecordingRingWidget()
        self.ring.clicked.connect(self.on_rec_click)
        ring_row.addStretch()
        ring_row.addWidget(self.ring)
        ring_row.addStretch()
        lay.addLayout(ring_row)
        lay.addSpacing(4)

        self.status_lbl = QLabel()
        self.status_lbl.setObjectName("muted")
        self.status_lbl.setAlignment(Qt.AlignCenter)
        self.status_lbl.setWordWrap(True)
        lay.addWidget(self.status_lbl)

        # توزیع عمودی هم‌تراز بین ۳ پنل تا کل ارتفاع صفحه بدون فضای خالی پایین پر شود
        lay.addSpacing(8)
        lay.addStretch(1)

        # کارت تنظیمات سریع (تمام‌عرض — رنگ‌های تم به تنظیمات منتقل شدند)
        qcard, qlay = self.make_card(pad=(13, 10, 13, 11), spacing=7)
        hdr, self.lbl_quick_sec = self.make_sec_header("", "gear")
        qlay.addLayout(hdr)

        inner_c, ilay = self.make_card(inner=True, pad=(11, 7, 11, 9), spacing=6)
        r_hdr, self.lbl_res_sec = self.make_sec_header("", "monitor", small=True)
        ilay.addLayout(r_hdr)
        w_res, self.res_btns = self.make_seg_num([480, 720, 1080], self.res, "p", self.set_res, crown_val=1080)
        ilay.addWidget(w_res)

        f_hdr, self.lbl_fps_sec = self.make_sec_header("", None, small=True)
        ilay.addLayout(f_hdr)
        w_fps, self.fps_btns = self.make_seg_num([30, 60, 120], self.fps, "", self.set_fps)
        ilay.addWidget(w_fps)

        qlay.addWidget(inner_c)
        lay.addWidget(qcard)

        lay.addSpacing(8)
        lay.addStretch(1)

        # کارت یکپارچه حالت ضبط · صدا · مسیر ذخیره (۳ ستون هم‌تراز بدون فضای خالی اضافی)
        ccard, clay = self.make_card(pad=(13, 10, 13, 11), spacing=8)
        chdr, self.lbl_cap_sec = self.make_sec_header("", "layers")
        self.reg_lbl = QLabel()
        self.reg_lbl.setObjectName("muted")
        chdr.addWidget(self.reg_lbl)
        clay.addLayout(chdr)

        self.ca_wrap = QWidget()
        ca_row = QHBoxLayout(self.ca_wrap)
        ca_row.setContentsMargins(0, 0, 0, 0)
        ca_row.setSpacing(8)

        # ستون ۱: آیکن‌های عمودی حالت ضبط (۳ × ۳۲px با فاصله ۶px = ۱۰۸px)
        cap_col = QVBoxLayout()
        cap_col.setContentsMargins(0, 0, 0, 0)
        cap_col.setSpacing(6)
        self.cap_btns = []
        for mode_i, ic_kind in ((0, "monitor"), (1, "window"), (2, "crop")):
            b = CapIconButton(ic_kind)
            b.set_active(mode_i == self.cap_mode)
            if mode_i == 2:
                b.clicked.connect(lambda _=False: self.set_cap_mode(2, trigger_pick=True))
            else:
                b.clicked.connect(lambda _=False, m=mode_i: self.set_cap_mode(m))
            self._seg_pills.append(b)
            self.cap_btns.append(b)
            cap_col.addWidget(b)
        ca_row.addLayout(cap_col)

        cdiv = QFrame()
        cdiv.setFixedSize(1, 102)
        self._nav_divs.append(cdiv)
        ca_row.addWidget(cdiv, 0, Qt.AlignVCenter)

        # ستون ۲: منابع صدا با تایل‌های هم‌ارتفاع و هم‌استایل (۳ × ۳۲px با فاصله ۶px = ۱۰۸px)
        self.home_audio_wrap = QWidget()
        self.home_audio_wrap.setFixedWidth(150)
        aud_col = QVBoxLayout(self.home_audio_wrap)
        aud_col.setContentsMargins(0, 0, 0, 0)
        aud_col.setSpacing(6)

        self.sys_chk = self.make_chk("", self.a_sys, pill=True)
        self.app_chk = self.make_chk("", self.a_app, pill=True)
        self.mic_chk = self.make_chk("", self.a_mic, pill=True)
        for chk in (self.sys_chk, self.app_chk, self.mic_chk):
            chk.setFixedHeight(32)
            aud_col.addWidget(chk)

        self.sys_chk.toggled.connect(self.on_sys_toggled)
        self.app_chk.toggled.connect(self.on_app_toggled)
        self.mic_chk.toggled.connect(self.audio_changed)
        ca_row.addWidget(self.home_audio_wrap)

        cdiv2 = QFrame()
        cdiv2.setFixedSize(1, 102)
        self._nav_divs.append(cdiv2)
        ca_row.addWidget(cdiv2, 0, Qt.AlignVCenter)

        # ستون ۳: مسیر ذخیره و دکمه‌ها (۳ × ۳۲px با فاصله ۶px = ۱۰۸px — پرکننده کل عرض باقی‌مانده)
        self.home_save_wrap = QWidget()
        save_col = QVBoxLayout(self.home_save_wrap)
        save_col.setContentsMargins(0, 0, 0, 0)
        save_col.setSpacing(6)

        self.path_btn = QPushButton()
        self.path_btn.setObjectName("path_act")
        self.path_btn.setFixedHeight(32)
        self.path_btn.setCursor(Qt.PointingHandCursor)
        self.path_btn.clicked.connect(self.pick_dir)
        save_col.addWidget(self.path_btn)

        self.path_lbl = QLabel()
        self.path_lbl.setObjectName("path_pill")
        self.path_lbl.setLayoutDirection(Qt.LeftToRight)
        self.path_lbl.setFixedHeight(32)
        self.path_lbl.setAlignment(Qt.AlignCenter)
        save_col.addWidget(self.path_lbl)

        self.open_btn = QPushButton()
        self.open_btn.setObjectName("path_act")
        self.open_btn.setFixedHeight(32)
        self.open_btn.setCursor(Qt.PointingHandCursor)
        self.open_btn.clicked.connect(self.open_folder)
        save_col.addWidget(self.open_btn)
        self.refresh_path()

        ca_row.addWidget(self.home_save_wrap, 1)
        clay.addWidget(self.ca_wrap)

        # انتخابگرهای بازشونده (تمام‌عرض در زیر شبکه ۳ستونه؛ فقط هنگام فعال بودن نمایش داده می‌شوند)
        self.app_row = QWidget()
        ar = QHBoxLayout(self.app_row)
        ar.setContentsMargins(0, 0, 0, 0)
        ar.setSpacing(6)
        self.app_combo = self.make_combo(height=32)
        self.app_refresh = QPushButton()
        self.app_refresh.setObjectName("mini")
        self.app_refresh.setFixedSize(32, 32)
        self.app_refresh.setIconSize(QSize(15, 15))
        self.app_refresh.setCursor(Qt.PointingHandCursor)
        self.app_refresh.clicked.connect(self.refresh_apps)
        ar.addWidget(self.app_combo, 1)
        ar.addWidget(self.app_refresh)
        clay.addWidget(self.app_row)

        self.mic_combo = self.make_combo(height=32)
        self.mic_combo.currentIndexChanged.connect(self.audio_changed)
        clay.addWidget(self.mic_combo)

        self.win_row = QWidget()
        wr = QHBoxLayout(self.win_row)
        wr.setContentsMargins(0, 0, 0, 0)
        wr.setSpacing(6)
        self.win_combo = self.make_combo(height=32)
        self.win_refresh = QPushButton()
        self.win_refresh.setObjectName("mini")
        self.win_refresh.setFixedSize(32, 32)
        self.win_refresh.setIconSize(QSize(15, 15))
        self.win_refresh.setCursor(Qt.PointingHandCursor)
        self.win_refresh.clicked.connect(self.refresh_wins)
        wr.addWidget(self.win_combo, 1)
        wr.addWidget(self.win_refresh)
        clay.addWidget(self.win_row)
        lay.addWidget(ccard)

        lay.addSpacing(8)
        lay.addStretch(1)

        # کارت کیفیت صدا (بیت‌ریت ۶۴ / ۱۲۸ / ۳۲۰ — هم‌تراز در پایین صفحه بدون فضای خالی)
        aq_card, aq_lay = self.make_card(pad=(13, 10, 13, 11), spacing=7)
        aq_hdr, self.abr_lbl = self.make_sec_header("", "audio")
        aq_lay.addLayout(aq_hdr)
        self.abr_box, self.abr_btns = self.make_seg_num([64, 128, 320], self.abr, " kbps", self.set_abr)
        aq_lay.addWidget(self.abr_box)
        lay.addWidget(aq_card)

        return scroll

    # ───── صفحه‌ی ۲: تنظیمات ─────
    def build_settings_page(self):
        scroll, lay = self.make_scroll_page(spacing=6, margins=(16, 2, 16, 6))

        # نوار رنگ تم (۵ رنگ نئونی منتقل‌شده از صفحه اصلی)
        th_card, th_lay = self.make_card(pad=(13, 7, 13, 7), spacing=0)
        th_row = QHBoxLayout()
        th_row.setContentsMargins(0, 0, 0, 0)
        th_row.setSpacing(8)
        th_hdr, self.lbl_theme_sec = self.make_sec_header("", "palette")
        th_row.addLayout(th_hdr, 1)

        sw_row = QHBoxLayout()
        sw_row.setContentsMargins(0, 0, 0, 0)
        sw_row.setSpacing(8)
        self.sw = {}
        for key in THEME_ORDER:
            b = QPushButton()
            b.setFixedSize(20, 20)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _, k=key: self.set_theme(k))
            self.sw[key] = b
            sw_row.addWidget(b, 0, Qt.AlignVCenter)

        self.custom_sw = CustomColorSwatch()
        self.custom_sw.clicked.connect(self.pick_custom_theme)
        sw_row.addWidget(self.custom_sw, 0, Qt.AlignVCenter)

        th_row.addLayout(sw_row)
        th_lay.addLayout(th_row)
        lay.addWidget(th_card)

        # کارت ۱: کلید میانبر
        hk_card, hk_lay = self.make_card(pad=(13, 8, 13, 8), spacing=5)
        hhdr, self.lbl_hk_sec = self.make_sec_header("", "keyboard")
        hk_lay.addLayout(hhdr)

        hk_row = QHBoxLayout()
        hk_row.setSpacing(8)
        hk_ctrl = QWidget()
        hk_ctrl.setLayoutDirection(Qt.LeftToRight)
        hkr = QHBoxLayout(hk_ctrl)
        hkr.setContentsMargins(0, 0, 0, 0)
        hkr.setSpacing(7)
        self.mod_c = self.make_combo(height=34, centered=True)
        self.key_c = self.make_combo(height=34, centered=True)
        for k in KEYS:
            self.key_c.addItem(k, k)
        self.key_c.setCurrentIndex(max(0, self.key_c.findData(self.hk_key)))
        plus_lbl = QLabel("+")
        plus_lbl.setObjectName("sec")
        plus_lbl.setAlignment(Qt.AlignCenter)
        hkr.addWidget(self.mod_c, 1)
        hkr.addWidget(plus_lbl)
        hkr.addWidget(self.key_c, 1)

        hk_row.addWidget(hk_ctrl, 1)
        hk_row.addWidget(self.make_badge("keyboard", 74, 44), 0, Qt.AlignVCenter)
        hk_lay.addLayout(hk_row)

        note_row = QHBoxLayout()
        note_row.setSpacing(5)
        info_ic = QLabel()
        info_ic.setFixedSize(15, 15)
        self._sec_icons.append((info_ic, "info", 13, False))
        self.lbl_hk_note = QLabel()
        self.lbl_hk_note.setObjectName("muted")
        note_row.addWidget(info_ic)
        note_row.addWidget(self.lbl_hk_note)
        note_row.addStretch()
        hk_lay.addLayout(note_row)

        self.mod_c.currentIndexChanged.connect(self.hk_changed)
        self.key_c.currentIndexChanged.connect(self.hk_changed)
        lay.addWidget(hk_card)

        # کارت ۲: رفتار برنامه
        bh_card, bh_lay = self.make_card(pad=(13, 8, 13, 8), spacing=4)
        bhdr, self.lbl_beh_sec = self.make_sec_header("", "bolt")
        bh_lay.addLayout(bhdr)

        bh_row = QHBoxLayout()
        bh_row.setSpacing(8)
        chk_col = QVBoxLayout()
        chk_col.setSpacing(2)
        self.opt_checks = {}
        for attr in ("opt_count", "opt_min", "opt_beep", "opt_cursor"):
            c = self.make_chk("", getattr(self, attr))
            c.toggled.connect(lambda v, a=attr: self.set_opt(a, v))
            self.opt_checks[attr] = c
            chk_col.addWidget(c)

        bh_row.addLayout(chk_col, 1)
        bh_row.addWidget(self.make_badge("bell", 66), 0, Qt.AlignVCenter)
        bh_lay.addLayout(bh_row)
        lay.addWidget(bh_card)

        # کارت ۲.۵: اورلی عملکرد سیستم در بازی (شیشه‌مات)
        ov_card, ov_lay = self.make_card(pad=(13, 9, 13, 10), spacing=6)
        ov_hdr, self.lbl_ov_sec = self.make_sec_header("", "hud")
        self.btn_ov_preview = QPushButton()
        self.btn_ov_preview.setMinimumHeight(26)
        self.btn_ov_preview.setMaximumHeight(28)
        self.btn_ov_preview.setCursor(Qt.PointingHandCursor)
        self.btn_ov_preview.setStyleSheet("padding: 2px 10px; font-size: 10.5px;")
        self.btn_ov_preview.clicked.connect(self.toggle_hud_preview)
        ov_hdr.addWidget(self.btn_ov_preview)
        ov_lay.addLayout(ov_hdr)

        self.lbl_ov_sub = QLabel()
        self.lbl_ov_sub.setObjectName("muted")
        ov_lay.addWidget(self.lbl_ov_sub)

        self.chk_ov_enable = self.make_chk("", self.ov_enabled)
        self.chk_ov_enable.toggled.connect(self.set_ov_enabled)
        ov_lay.addWidget(self.chk_ov_enable)

        self.chk_ov_capture = self.make_chk("", self.ov_capture)
        self.chk_ov_capture.toggled.connect(self.set_ov_capture)
        ov_lay.addWidget(self.chk_ov_capture)

        self.chk_ov_lock = self.make_chk("", self.ov_lock)
        self.chk_ov_lock.toggled.connect(self.set_ov_lock)
        ov_lay.addWidget(self.chk_ov_lock)

        self.lbl_ov_pos = QLabel()
        self.lbl_ov_pos.setObjectName("subsec")
        ov_lay.addWidget(self.lbl_ov_pos)

        ov_pos_wrap = QWidget()
        ov_pos_wrap.setLayoutDirection(Qt.LeftToRight)
        ov_pos_row = QHBoxLayout(ov_pos_wrap)
        ov_pos_row.setContentsMargins(0, 0, 0, 0)
        ov_pos_row.setSpacing(6)
        self.ov_pos_grp = QButtonGroup(self)
        self.ov_pos_grp.setExclusive(True)
        self.ov_pos_btns = {}
        for pos_key in ("bl", "tl", "tc", "tr", "br"):
            b = HudOptionButton(pos_key)
            b.setChecked(pos_key == self.ov_pos)
            b.clicked.connect(lambda _, k=pos_key: self.set_ov_pos(k))
            self.ov_pos_grp.addButton(b)
            self._seg_pills.append(b)
            self.ov_pos_btns[pos_key] = b
            ov_pos_row.addWidget(b, 1)
        ov_lay.addWidget(ov_pos_wrap)

        self.lbl_ov_style = QLabel()
        self.lbl_ov_style.setObjectName("subsec")
        ov_lay.addWidget(self.lbl_ov_style)

        ov_st_row = QHBoxLayout()
        ov_st_row.setSpacing(6)
        self.ov_style_grp = QButtonGroup(self)
        self.ov_style_grp.setExclusive(True)
        self.ov_style_btns = {}
        for st_key in ("card", "bar", "mini"):
            b = HudOptionButton(st_key)
            b.setChecked(st_key == self.ov_style)
            b.clicked.connect(lambda _, k=st_key: self.set_ov_style(k))
            self.ov_style_grp.addButton(b)
            self._seg_pills.append(b)
            self.ov_style_btns[st_key] = b
            ov_st_row.addWidget(b, 1)
        ov_lay.addLayout(ov_st_row)
        lay.addWidget(ov_card)

        # کارت ۳: انکودر / فرمت فایل / رنگ ویدیو
        out_card, out_lay = self.make_card(pad=(13, 8, 13, 8), spacing=4)
        ohdr, self.lbl_enc_sec = self.make_sec_header("", "chip")
        out_lay.addLayout(ohdr)

        out_row = QHBoxLayout()
        out_row.setSpacing(8)
        out_col = QVBoxLayout()
        out_col.setSpacing(4)

        self.enc_c = self.make_combo(height=30)
        self.enc_c.currentIndexChanged.connect(self.enc_changed)
        out_col.addWidget(self.enc_c)

        fhdr, self.lbl_fmt_sec = self.make_sec_header("", "file", small=True)
        out_col.addLayout(fhdr)
        self.fmt_c = self.make_combo(height=30)
        self.fmt_c.currentIndexChanged.connect(self.fmt_changed)
        out_col.addWidget(self.fmt_c)

        clhdr, self.lbl_color_sec = self.make_sec_header("", "palette", small=True)
        out_col.addLayout(clhdr)
        self.color_c = self.make_combo(height=30)
        self.color_c.currentIndexChanged.connect(self.color_changed)
        out_col.addWidget(self.color_c)

        out_row.addLayout(out_col, 1)
        out_row.addWidget(self.make_badge("chip", 92), 0, Qt.AlignVCenter)
        out_lay.addLayout(out_row)
        lay.addWidget(out_card)

        # کارت ۴: حمایت از سازنده
        sup_card, sup_lay = self.make_card(pad=(13, 8, 13, 9), spacing=6)

        sup_row = QHBoxLayout()
        sup_row.setSpacing(8)
        sup_left = QVBoxLayout()
        sup_left.setSpacing(4)
        shdr, self.lbl_sup_sec = self.make_sec_header("", "heart")
        sup_left.addLayout(shdr)
        self.sup_txt = QLabel()
        self.sup_txt.setTextFormat(Qt.RichText)
        self.sup_txt.setWordWrap(True)
        sup_left.addWidget(self.sup_txt)
        sup_row.addLayout(sup_left, 1)
        sup_row.addWidget(self.make_badge("heart_hand", 64), 0, Qt.AlignVCenter)
        sup_lay.addLayout(sup_row)

        if SUPPORT_LINKS:
            for text, url in SUPPORT_LINKS:
                if "t.me" in url:
                    b = TelegramSupportButton(text)
                    b.clicked.connect(lambda _, u=url: QDesktopServices.openUrl(QUrl(u)))
                    self._support_btns.append(b)
                    sup_lay.addWidget(b)
                else:
                    b = QPushButton(text)
                    b.setMinimumHeight(38)
                    b.setCursor(Qt.PointingHandCursor)
                    b.clicked.connect(lambda _, u=url: QDesktopServices.openUrl(QUrl(u)))
                    sup_lay.addWidget(b)
        lay.addWidget(sup_card)

        # کارت ۵: نمایشگر فعال و خلاصه انکودر (با اسکرول در دسترس)
        acard, alay = self.make_card(pad=(13, 9, 13, 10), spacing=6)
        ahdr, self.lbl_audio_sec = self.make_sec_header("", "monitor")
        alay.addLayout(ahdr)

        self.mon_lbl = QLabel()
        self.mon_lbl.setObjectName("subsec")
        self.mon_combo = self.make_combo(height=32)
        self.mon_combo.currentIndexChanged.connect(self.set_mon)
        alay.addWidget(self.mon_lbl)
        alay.addWidget(self.mon_combo)

        self.enc_lbl = QLabel("")
        self.enc_lbl.setObjectName("subsec")
        self.enc_lbl.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self.hk_summary_lbl = QLabel("")
        self.hk_summary_lbl.setObjectName("muted")
        self.hk_summary_lbl.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        alay.addWidget(self.enc_lbl)
        alay.addWidget(self.hk_summary_lbl)
        lay.addWidget(acard)

        lay.addStretch()
        return scroll

    # ───── اعمال زبان (انگلیسی پیش‌فرض / فارسی) ─────
    def toggle_language(self):
        self.lang = "fa" if self.lang == "en" else "en"
        self.apply_language()
        self.apply_theme()
        self.save_settings()

    def apply_language(self):
        rtl = self.is_rtl()
        ldir = Qt.RightToLeft if rtl else Qt.LeftToRight
        ff = active_font_family(self.lang)
        app = QApplication.instance()
        if app:
            app.setLayoutDirection(ldir)
            app.setFont(QFont(ff, 10))
        self.setLayoutDirection(ldir)

        # Propagate font & RTL flag to all custom painted widgets
        self.ring.set_lang_style(ff, rtl)
        for b in self._seg_pills:
            b.set_lang_style(ff, rtl)
        for c in self._neon_checks:
            c.set_lang_style(ff, rtl)
        for c in self._neon_combos:
            c.set_lang_style(ff, rtl)
        for b in self._nav_btns:
            b.set_lang_style(ff, rtl)
        for b in self._support_btns:
            b.set_lang_style(ff, rtl)

        # Header & tooltips
        self.mode_btn.setToolTip(self.tr_s("tip_theme_mode"))
        self.back_btn.setToolTip(self.tr_s("tip_back"))
        self.lang_btn.setText("EN" if rtl else "فا")
        self.lang_btn.setToolTip(self.tr_s("tip_lang"))
        for b in (self.min_btn_h, self.min_btn_s):
            b.setToolTip(self.tr_s("tip_min"))
        for b in (self.close_btn_h, self.close_btn_s):
            b.setToolTip(self.tr_s("tip_close"))

        # Nav labels (2 tabs: Home · Settings)
        self._nav_btns[0].set_label(self.tr_s("nav_home"))
        self._nav_btns[1].set_label(self.tr_s("nav_settings"))
        cur_p = self.pages.currentIndex()
        if cur_p > 0:
            self.sub_title_lbl.setText(self.tr_s("page_settings"))

        # Home page strings
        self.lbl_quick_sec.setText(self.tr_s("quick_settings"))
        self.lbl_res_sec.setText(self.tr_s("resolution"))
        self.lbl_fps_sec.setText(self.tr_s("fps"))
        self.lbl_cap_sec.setText(self.tr_s("capture_mode"))
        self.ca_wrap.setLayoutDirection(ldir)
        self.home_audio_wrap.setLayoutDirection(ldir)
        self.home_save_wrap.setLayoutDirection(ldir)
        self.cap_btns[0].set_hover_tip(self.tr_s("tip_cap_full"))
        self.cap_btns[1].set_hover_tip(self.tr_s("tip_cap_win"))
        self.lbl_theme_sec.setText(self.tr_s("theme_sec"))
        for key, b in self.sw.items():
            b.setToolTip(self.tr_s(f"th_{key}"))
        self.custom_sw.setToolTip(self.tr_s("th_custom"))
        self.win_refresh.setToolTip(self.tr_s("tip_refresh_win"))
        self.update_region_label()
        self.refresh_wins()

        # Audio & Save controls
        self.lbl_audio_sec.setText(self.tr_s("audio_sec"))
        self.sys_chk.setText(self.tr_s("audio_sys"))
        self.app_chk.setText(self.tr_s("audio_app"))
        self.mic_chk.setText(self.tr_s("audio_mic"))
        self.app_refresh.setToolTip(self.tr_s("tip_refresh_app"))
        self.abr_lbl.setText(self.tr_s("audio_quality"))
        self.refresh_apps()
        self.populate_mics()

        self.mon_lbl.setText(self.tr_s("active_display"))
        self.populate_monitors()
        self.path_btn.setText(self.tr_s("btn_change_dir"))
        self.open_btn.setText(self.tr_s("btn_open_dir"))

        al = (Qt.AlignRight if rtl else Qt.AlignLeft) | Qt.AlignAbsolute | Qt.AlignVCenter
        self.enc_lbl.setAlignment(al)
        self.hk_summary_lbl.setAlignment(al)

        # Settings page strings
        self.lbl_hk_sec.setText(self.tr_s("hk_sec"))
        self.lbl_hk_note.setText(self.tr_s("hk_note"))
        self.mod_c.blockSignals(True)
        self.mod_c.clear()
        for k in MOD_KEYS:
            self.mod_c.addItem(self.mod_label(k), k)
        self.mod_c.setCurrentIndex(max(0, self.mod_c.findData(self.hk_mod)))
        self.mod_c.blockSignals(False)

        self.lbl_beh_sec.setText(self.tr_s("beh_sec"))
        for attr, chk in self.opt_checks.items():
            chk.setText(self.tr_s(attr))

        self.lbl_ov_sec.setText(self.tr_s("ov_sec"))
        self.lbl_ov_sub.setText(self.tr_s("ov_sub"))
        self.chk_ov_enable.setText(self.tr_s("ov_enable"))
        self.chk_ov_capture.setText(self.tr_s("ov_capture"))
        self.chk_ov_lock.setText(self.tr_s("ov_lock"))
        self.lbl_ov_pos.setText(self.tr_s("ov_pos"))
        for pos_key, b in self.ov_pos_btns.items():
            b.setToolTip(self.tr_s(f"ov_{pos_key}"))
        self.lbl_ov_style.setText(self.tr_s("ov_style"))
        for st_key, b in self.ov_style_btns.items():
            b.setToolTip(self.tr_s(f"ov_st_{st_key}"))
        self.btn_ov_preview.setText(self.tr_s("ov_preview_hide" if self.hud_previewing else "ov_preview"))

        self.lbl_enc_sec.setText(self.tr_s("enc_sec"))
        self.populate_encoders()
        self.lbl_fmt_sec.setText(self.tr_s("fmt_sec"))
        self.fmt_c.blockSignals(True)
        self.fmt_c.clear()
        self.fmt_c.addItem(self.tr_s("fmt_mp4"), "mp4")
        self.fmt_c.addItem(self.tr_s("fmt_mkv"), "mkv")
        self.fmt_c.setCurrentIndex(max(0, self.fmt_c.findData(self.fmt)))
        self.fmt_c.blockSignals(False)

        self.lbl_color_sec.setText(self.tr_s("color_sec"))
        self.color_c.blockSignals(True)
        self.color_c.clear()
        for k, v in COLOR_MODES.items():
            self.color_c.addItem(self.tr_s(v["str_key"]), k)
        self.color_c.setCurrentIndex(max(0, self.color_c.findData(self.color_mode)))
        self.color_c.blockSignals(False)

        self.lbl_sup_sec.setText(self.tr_s("sup_sec"))
        dir_attr = "rtl" if rtl else "ltr"
        al_attr = "right" if rtl else "left"
        self.sup_txt.setText(f"<div dir='{dir_attr}' align='{al_attr}'>{self.tr_s('sup_text')}</div>")
        self.sup_txt.setAlignment(al)

        # Idle ring & status texts
        if not self.rec_active and not self.counting:
            if FFMPEG:
                self.set_status(self.hint(), err=self.hk_busy, ring_badge=self.tr_s("ring_ready"), ring_err=False)
            else:
                self.set_status(self.tr_s("status_no_ffmpeg"), err=True,
                                ring_badge=self.tr_s("ring_ready"), ring_err=False)
        self.update_enc_label()

    def populate_monitors(self):
        self.mon_combo.blockSignals(True)
        self.mon_combo.clear()
        screens = QApplication.screens()
        for i, sc in enumerate(screens):
            g = sc.geometry()
            self.mon_combo.addItem(self.tr_s("display_item", i=i + 1, w=g.width(), h=g.height()), i)
        if self.mon < len(screens):
            self.mon_combo.setCurrentIndex(self.mon)
        self.mon_combo.blockSignals(False)
        multi = len(screens) > 1
        self.mon_lbl.setVisible(multi)
        self.mon_combo.setVisible(multi)

    def populate_encoders(self):
        self.enc_c.blockSignals(True)
        self.enc_c.clear()
        self.enc_c.addItem(self.tr_s("enc_auto"), "auto")
        for e in self.avail:
            self.enc_c.addItem(self.enc_label(e), e)
        self.enc_c.setCurrentIndex(max(0, self.enc_c.findData(self.enc_pref)))
        self.enc_c.blockSignals(False)

    def populate_mics(self):
        self.mic_combo.blockSignals(True)
        self.mic_combo.clear()
        if self.mics_found is None:
            self.mic_combo.addItem(self.tr_s("mic_searching"), None)
        elif self.mics_found:
            for m in self.mics_found:
                self.mic_combo.addItem(m, m)
            i = self.mic_combo.findData(self.mic_name)
            self.mic_combo.setCurrentIndex(i if i >= 0 else 0)
            self.mic_name = self.mic_combo.currentData()
        else:
            self.mic_combo.addItem(self.tr_s("mic_none"), None)
        self.mic_combo.blockSignals(False)

    # ───── ناوبری بین ۲ تب ─────
    def switch_page(self, idx):
        self.pages.setCurrentIndex(idx)
        for i, b in enumerate(self._nav_btns):
            b.set_active(i == idx)
        if idx == 0:
            self.hdr_stack.setCurrentIndex(0)
        else:
            self.hdr_stack.setCurrentIndex(1)
            self.sub_title_lbl.setText(self.tr_s("page_settings"))
            t = self.cur_theme()
            self.sub_hero_icon.setPixmap(make_badge_pixmap("gear_hero", t, 36))

    # ───── تم ─────
    def cur_theme(self):
        return make_theme(self.theme, self.light, self.custom_color)

    def apply_theme(self):
        t = self.cur_theme()
        ff = active_font_family(self.lang)
        self.setStyleSheet(QSS.substitute({**t, "font_family": ff}))

        for c in self._glass_cards:
            c.set_theme(t)
        for b in self._seg_pills:
            b.set_theme(t)
        for c in self._neon_checks:
            c.set_theme(t)
        for c in self._neon_combos:
            c.set_theme(t)
        for b in self._nav_btns:
            b.set_theme(t)
        for b in self._support_btns:
            b.set_theme(t)

        self.ring.set_theme(t)
        if self.game_hud:
            self.game_hud.set_theme(t)

        self.mode_btn.setIcon(vec_icon("sun" if t["dark"] else "moon", t["text"], 18))
        self.back_btn.setIcon(vec_icon("back", t["text"], 18))
        for b in (self.min_btn_h, self.min_btn_s):
            b.setIcon(vec_icon("min", t["muted"], 14))
        for b in (self.close_btn_h, self.close_btn_s):
            b.setIcon(vec_icon("close", t["muted"], 14))
        for b in (self.win_refresh, self.app_refresh):
            b.setIcon(vec_icon("refresh", t["accent2"], 16))

        for lbl, kind, sz, use_acc in self._sec_icons:
            col = t["warn"] if kind == "bolt" else (
                "#ff4f9a" if kind == "heart" else (t["accent2"] if use_acc else t["muted"]))
            lbl.setPixmap(vec_icon(kind, col, sz, accent=t["accent"]).pixmap(sz, sz))

        for lbl, kind, sz, sh in self._badge_labels:
            lbl.setPixmap(make_badge_pixmap(kind, t, sz, sh))

        cur_p = self.pages.currentIndex()
        if cur_p > 0:
            self.sub_hero_icon.setPixmap(make_badge_pixmap("gear_hero", t, 36))

        for d in self._nav_divs:
            d.setStyleSheet(f"background:{t['border']};")

        self.paint_swatches()
        self.update()

    def paint_swatches(self):
        t = self.cur_theme()
        ring = t["text"]
        for key, b in self.sw.items():
            acc = THEMES[key]["accent"]
            border = ring if key == self.theme else "transparent"
            b.setStyleSheet(
                f"QPushButton{{background:{acc};border:2px solid {border};"
                f"border-radius:10px;padding:0;}}"
                f"QPushButton:hover{{border-color:{ring};}}"
            )
        self.custom_sw.set_state(self.custom_color, self.theme == "custom", ring, t["card2"])

    def pick_custom_theme(self):
        col = QColorDialog.getColor(
            QColor(self.custom_color), self, self.tr_s("pick_theme_color")
        )
        if col.isValid():
            self.custom_color = col.name()
            self.theme = "custom"
            self.apply_theme()
            self.save_settings()

    def set_theme(self, key):
        if key in THEMES or key == "custom":
            self.theme = key
            self.apply_theme()
            self.save_settings()

    def toggle_mode(self):
        self.light = not self.light
        self.apply_theme()
        self.save_settings()

    # ───── تنظیمات کاربر ─────
    def set_res(self, v):
        self.res = v
        self.save_settings()
        if self.game_hud and self.game_hud.isVisible():
            self.game_hud.set_recording_state(self.rec_active, self.ring.timer_text, f"{self.res}p · {self.fps} FPS")

    def set_fps(self, v):
        self.fps = v
        self.save_settings()
        if self.game_hud and self.game_hud.isVisible():
            self.game_hud.set_recording_state(self.rec_active, self.ring.timer_text, f"{self.res}p · {self.fps} FPS")

    def set_mon(self, i):
        self.mon = max(0, i)
        self.save_settings()
        if self.game_hud and self.game_hud.isVisible():
            self.game_hud.reposition(self._hud_screen_rect(), self.ov_pos)

    def set_abr(self, v):
        self.abr = v
        self.save_settings()

    def hk_changed(self, *_):
        mod, key = self.mod_c.currentData(), self.key_c.currentData()
        if not mod or not key:
            return
        if len(key) == 1 and mod == "none":
            mod = "ctrl+shift"
            self.mod_c.blockSignals(True)
            self.mod_c.setCurrentIndex(self.mod_c.findData(mod))
            self.mod_c.blockSignals(False)
        self.hk_mod, self.hk_key = mod, key
        self.active_hk_mod, self.active_hk_key = mod, key
        self.hk_used_fallback = False
        self.hk_busy = False
        self.apply_hotkey()

    def set_opt(self, attr, v):
        setattr(self, attr, bool(v))
        BEEP_ON[0] = self.opt_beep
        self.save_settings()

    def enc_changed(self, *_):
        d = self.enc_c.currentData()
        if d:
            self.enc_pref = d
            self.update_enc_label()
            self.save_settings()

    def color_changed(self, *_):
        d = self.color_c.currentData()
        if d:
            self.color_mode = d
            self.save_settings()

    def fmt_changed(self, *_):
        d = self.fmt_c.currentData()
        if d:
            self.fmt = d
            self.update_enc_label()
            self.save_settings()

    def on_sys_toggled(self, on):
        if on:
            self.app_chk.setChecked(False)
        self.audio_changed()

    def on_app_toggled(self, on):
        if on:
            self.sys_chk.setChecked(False)
            self.refresh_apps()
        self.audio_changed()

    def audio_changed(self, *_):
        self.a_sys = self.sys_chk.isChecked()
        self.a_app = self.app_chk.isChecked()
        self.a_mic = self.mic_chk.isChecked()
        self.mic_name = self.mic_combo.currentData() or self.mic_name
        self.refresh_audio_ui()
        self.save_settings()

    def refresh_audio_ui(self):
        self.app_row.setVisible(self.a_app)
        self.mic_combo.setVisible(self.a_mic)

    def refresh_apps(self):
        cur = self.app_combo.currentData()
        self.app_combo.clear()
        self.app_combo.addItem(self.tr_s("app_auto"), None)
        try:
            for pid, label, _h in list_windows():
                self.app_combo.addItem(label, pid)
        except Exception:
            pass
        i = self.app_combo.findData(cur)
        self.app_combo.setCurrentIndex(i if i >= 0 else 0)

    # ───── ناحیه‌ی ضبط ─────
    def set_cap_mode(self, v, trigger_pick=False):
        self.cap_mode = v
        for i, b in enumerate(self.cap_btns):
            b.set_active(i == v)
        if v == 1:
            self.refresh_wins()
        self.refresh_cap_ui()
        self.save_settings()
        if v == 2 and trigger_pick:
            self.pick_region()

    def refresh_cap_ui(self):
        for i, b in enumerate(self.cap_btns):
            b.set_active(i == self.cap_mode)
        self.win_row.setVisible(self.cap_mode == 1)
        self.reg_lbl.setVisible(self.cap_mode == 2)
        self.update_region_label()

    def refresh_wins(self):
        cur = self.win_combo.currentData()
        self.win_combo.clear()
        self.win_combo.addItem(self.tr_s("win_auto"), None)
        try:
            for _pid, label, hwnd in list_windows():
                self.win_combo.addItem(label, hwnd)
        except Exception:
            pass
        i = self.win_combo.findData(cur)
        self.win_combo.setCurrentIndex(i if i >= 0 else 0)

    def update_region_label(self):
        if self.region:
            reg_str = self.tr_s("region_fmt", w=self.region[2], h=self.region[3], mon=self.region_mon + 1)
            self.reg_lbl.setText(reg_str)
            self.cap_btns[2].set_hover_tip(self.tr_s("tip_cap_reg_sel", reg=reg_str))
        else:
            self.reg_lbl.setText(self.tr_s("region_none"))
            self.cap_btns[2].set_hover_tip(self.tr_s("tip_cap_reg"))

    def pick_region(self):
        n = len(QApplication.screens())
        idx = max(0, min(self.mon_combo.currentIndex(), n - 1))
        self.hide()
        QTimer.singleShot(250, lambda: self.show_overlay(idx))

    def show_overlay(self, idx):
        sc = QApplication.screens()[idx]
        self.ov = RegionOverlay(sc, self.cur_theme()["accent"], self.tr_s("overlay_hint"))
        self.ov.done.connect(lambda r, i=idx: self.region_done(r, i))
        self.ov.show()
        self.ov.activateWindow()
        self.ov.setFocus()

    def region_done(self, r, idx):
        ov, self.ov = self.ov, None
        self.show()
        self.activateWindow()
        if ov:
            ov.close()
        if r:
            self.region = list(r)
            self.region_mon = idx
            self.save_settings()
        self.update_region_label()

    def resolve_capture(self):
        rects = monitor_rects()
        if self.cap_mode == 2:
            if not self.region:
                return self.tr_s("err_no_region")
            mon = min(self.region_mon, len(rects) - 1)
            x, y, w, h = self.region
            L, T = rects[mon][0], rects[mon][1]
            return dict(mon=mon, rect=(x, y, w, h), g=(L + x, T + y, w, h))
        if self.cap_mode == 1:
            hwnd = self.win_combo.currentData() or foreground_hwnd()
            if not hwnd:
                return self.tr_s("err_no_win")
            if IS_WIN and user32.IsIconic(c_void_p(hwnd)):
                return self.tr_s("err_win_min")
            wr = window_rect(hwnd)
            if not wr:
                return self.tr_s("err_win_gone")
            l, t, r, b = wr
            cx, cy = (l + r) // 2, (t + b) // 2
            mon = 0
            for i, (ml, mt, mr, mb) in enumerate(rects):
                if ml <= cx < mr and mt <= cy < mb:
                    mon = i
                    break
            ml, mt, mr, mb = rects[mon]
            l, t, r, b = max(l, ml), max(t, mt), min(r, mr), min(b, mb)
            w, h = (r - l) // 2 * 2, (b - t) // 2 * 2
            if w < 64 or h < 64:
                return self.tr_s("err_win_small")
            return dict(mon=mon, rect=(l - ml, t - mt, w, h), g=(l, t, w, h))
        mon = min(self.mon, len(rects) - 1)
        ml, mt, mr, mb = rects[mon]
        return dict(mon=mon, rect=None, g=(ml, mt, mr - ml, mb - mt))

    def refresh_path(self):
        p = self.out_dir
        self.path_lbl.setText(p if len(p) <= 21 else "…" + p[-20:])
        self.path_lbl.setToolTip(p)

    def pick_dir(self):
        d = QFileDialog.getExistingDirectory(self, self.tr_s("dlg_pick_dir"), self.out_dir)
        if d:
            self.out_dir = os.path.normpath(d)
            self.refresh_path()
            self.save_settings()

    def open_folder(self):
        try:
            os.makedirs(self.out_dir, exist_ok=True)
            if IS_WIN:
                if self.last_file and os.path.isfile(self.last_file):
                    subprocess.Popen(["explorer", "/select,", os.path.normpath(self.last_file)])
                else:
                    os.startfile(self.out_dir)
        except Exception:
            pass

    def set_status(self, text, err=False, ring_badge=None, ring_err=None):
        t = self.cur_theme()
        self.status_lbl.setStyleSheet(f"color:{t['warn'] if err else t['muted']};")
        self.status_lbl.setText(text)
        if ring_badge is None:
            ring_badge = self.tr_s("ring_err") if err else (
                self.tr_s("ring_rec") if self.rec_active else self.tr_s("ring_ready"))
        is_r_err = err if ring_err is None else ring_err
        self.ring.set_state(self.rec_active, ring_badge, is_error=is_r_err)

    def hint(self):
        if self.hk_busy:
            return self.tr_s("hint_hk_busy", hk=self.hk_label(self.hk_mod, self.hk_key))
        if self.hk_used_fallback:
            return self.tr_s("hint_hk_fallback", hk=self.hk_label(), orig=self.hk_label(self.hk_mod, self.hk_key))
        return self.tr_s("hint_hk", hk=self.hk_label())

    def apply_hotkey(self):
        m, v = hk_codes(self.hk_mod, self.hk_key)
        if IS_WIN and HK_THREAD["id"]:
            user32.PostThreadMessageW(HK_THREAD["id"], 0x8001, m, v)
        if not self.proc and not self.busy:
            self.set_status(self.hint(), err=False, ring_badge=self.tr_s("ring_ready"), ring_err=False)
        self.update_enc_label()
        self.save_settings()

    def on_hk_bound(self, mod, key, used_fallback):
        if mod and key:
            self.active_hk_mod, self.active_hk_key = mod, key
            self.hk_used_fallback = bool(used_fallback)
        self.hk_busy = False
        if not self.proc and not self.busy and FFMPEG:
            self.set_status(self.hint(), err=False, ring_badge=self.tr_s("ring_ready"), ring_err=False)
        self.update_enc_label()

    def on_hkfail(self):
        # Keep the central ring green ("Ready to Record") — recording still works via the button!
        self.hk_busy = True
        if not self.proc and not self.busy and FFMPEG:
            self.set_status(self.hint(), err=True, ring_badge=self.tr_s("ring_ready"), ring_err=False)

    def eff_enc(self):
        if self.enc_pref in self.avail:
            return self.enc_pref
        return self.avail[0] if self.avail else "libx264"

    def update_enc_label(self):
        e = self.eff_enc()
        self.enc_lbl.setText(self.tr_s("enc_active", enc=self.enc_label(e)))
        self.hk_summary_lbl.setText(self.tr_s("hk_summary", hk=self.hk_label(), fmt=self.fmt.upper()))

    def on_probed(self, avail, mics):
        self.avail = avail
        self.mics_found = list(mics)
        self.populate_encoders()
        self.update_enc_label()
        self.populate_mics()

    # ───── کنترل ضبط ─────
    def lock(self, locked):
        for b in self.res_btns + self.fps_btns + self.abr_btns + self.cap_btns:
            b.setEnabled(not locked)
        for w in (self.sys_chk, self.app_chk, self.mic_chk, self.app_combo, self.app_refresh,
                  self.mic_combo, self.mon_combo, self.path_btn, self.win_combo,
                  self.win_refresh, self.enc_c, self.fmt_c, self.color_c):
            w.setEnabled(not locked)

    def log(self, text):
        try:
            with open(os.path.join(DATA_DIR, "recorder.log"), "a", encoding="utf-8") as f:
                f.write(f"[{datetime.datetime.now():%Y-%m-%d %H:%M:%S}] {text}\n")
        except Exception:
            pass

    def pick_ffmpeg(self):
        global FFMPEG
        p, _ = QFileDialog.getOpenFileName(self, self.tr_s("dlg_pick_ffmpeg"), "",
                                           "ffmpeg (ffmpeg.exe);;All files (*)")
        if not p:
            return
        try:
            r = subprocess.run([p, "-version"], capture_output=True, timeout=10,
                               creationflags=NOWIN)
            ok = r.returncode == 0 and b"ffmpeg" in r.stdout[:300].lower()
        except Exception:
            ok = False
        if not ok:
            self.set_status(self.tr_s("status_bad_ffmpeg"), err=True)
            return
        FFMPEG = p
        self.ffmpeg_pick = p
        self.save_settings()
        self.set_status(self.hint(), err=self.hk_busy, ring_badge=self.tr_s("ring_ready"), ring_err=False)
        threading.Thread(target=probe, args=(self.bus,), daemon=True).start()

    def on_rec_click(self):
        if self.busy:
            return
        if not FFMPEG:
            self.pick_ffmpeg()
            return
        if self.rec_active:
            self.stop()
        elif self.counting:
            self.cancel_countdown()
        elif not self.opt_count:
            self.lock(True)
            self.start_now()
        else:
            self.counting = 3
            self.lock(True)
            self.ring.set_state(False, self.tr_s("ring_count", n=self.counting))
            self.countdown.start()

    def count_tick(self):
        self.counting -= 1
        if self.counting <= 0:
            self.countdown.stop()
            self.counting = 0
            self.start_now()
        else:
            self.ring.set_state(False, self.tr_s("ring_count", n=self.counting))

    def cancel_countdown(self):
        self.countdown.stop()
        self.counting = 0
        self.lock(False)
        self.ring.set_state(False, self.tr_s("ring_ready"))

    def on_hotkey(self):
        if self.busy or not FFMPEG:
            return
        if self.rec_active:
            self.stop()
        elif self.counting:
            self.cancel_countdown()
        else:
            self.lock(True)
            self.start_now(keep_foreground=True)

    def build_cmd(self, grab, enc, out, port):
        h, fps = self.res, self.fps
        dm = 1 if self.opt_cursor else 0
        cm = COLOR_MODES[self.color_mode]
        cap = self.cap
        scale = (f"scale=-2:'min({h},ih)':flags=bicubic+accurate_rnd:"
                 f"out_color_matrix=bt709:out_range={cm['range']}")
        post = f",eq=gamma={cm['gamma']}" if cm["gamma"] else ""
        cmd = [FFMPEG, "-hide_banner", "-loglevel", "warning", "-y"]
        a_idx, n = [], 0
        if port:
            cmd += ["-f", "s16le", "-ar", str(RATE), "-ac", "2",
                    "-i", f"tcp://127.0.0.1:{port}"]
            a_idx.append(n)
            n += 1
        if self.a_mic and self.mic_name:
            cmd += ["-f", "dshow", "-i", f"audio={self.mic_name}"]
            a_idx.append(n)
            n += 1
        if grab == "dd":
            opts = f"output_idx={cap['mon']}:framerate={fps}:draw_mouse={dm}"
            if cap["rect"]:
                x, y, w, hh = cap["rect"]
                opts += f":offset_x={x}:offset_y={y}:video_size={w}x{hh}"
            v = f"ddagrab={opts},hwdownload,format=bgra,{scale},format=yuv420p{post}[v]"
        else:
            gx, gy, gw, gh = cap["g"]
            cmd += ["-f", "gdigrab", "-framerate", str(fps), "-draw_mouse", str(dm),
                    "-offset_x", str(gx), "-offset_y", str(gy), "-video_size", f"{gw}x{gh}",
                    "-i", "desktop"]
            v = f"[{n}:v]{scale},format=yuv420p{post}[v]"
        graph = v
        if len(a_idx) == 1:
            graph += f";[{a_idx[0]}:a]aresample=48000[a]"
        elif len(a_idx) == 2:
            graph += (f";[{a_idx[0]}:a]aresample=48000[a0];[{a_idx[1]}:a]aresample=48000[a1];"
                      f"[a0][a1]amix=inputs=2:duration=longest:normalize=0,alimiter=limit=0.95[a]")
        cmd += ["-filter_complex", graph, "-map", "[v]"]
        if a_idx:
            cmd += ["-map", "[a]", "-c:a", "aac", "-b:a", f"{self.abr}k", "-ac", "2"]
        cmd += enc_args(enc, fps)
        cmd += ["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
                "-color_range", cm["range"], "-g", str(fps * 2)]
        if out.lower().endswith(".mp4"):
            cmd += ["-movflags", "+faststart"]
        cmd += [out]
        return cmd

    def show_region_indicator(self):
        self.hide_region_indicator()
        if self.cap_mode != 2 or not self.region:
            return
        screens = QApplication.screens()
        if not screens:
            return
        index = max(0, min(self.region_mon, len(screens) - 1))
        screen = screens[index]
        dpr = screen.devicePixelRatio() or 1.0
        x, y, w, h = self.region
        origin = screen.geometry().topLeft()
        rect = QRect(round(origin.x() + x / dpr), round(origin.y() + y / dpr),
                     max(1, round(w / dpr)), max(1, round(h / dpr)))
        self.region_indicator = RegionIndicator(rect, self.cur_theme()["accent"])
        self.region_indicator.show()

    def hide_region_indicator(self):
        if self.region_indicator:
            self.region_indicator.close()
            self.region_indicator.deleteLater()
            self.region_indicator = None

    def _hud_screen_rect(self):
        screens = QApplication.screens()
        if screens:
            idx = self.mon if 0 <= self.mon < len(screens) else 0
            return screens[idx].geometry()
        return QRect(0, 0, 1920, 1080)

    def show_game_hud(self, recording=False):
        if not self.game_hud:
            self.game_hud = GameOverlayWidget(
                self.cur_theme(),
                include_in_capture=self.ov_capture,
                style=self.ov_style,
                clickthrough=self.ov_lock,
            )
            self.game_hud.moved.connect(self.on_hud_dragged)
        else:
            self.game_hud.set_theme(self.cur_theme())
            self.game_hud.set_capture_included(self.ov_capture)
            self.game_hud.set_clickthrough(self.ov_lock)
            self.game_hud.set_style(self.ov_style)
        self.game_hud.set_recording_state(
            recording,
            self.ring.timer_text if recording else "00:00:00",
            f"{self.res}p · {self.fps} FPS",
        )
        if self.ov_custom_pos:
            vx, vy = self.ov_custom_pos
            screens = QApplication.screens()
            if screens:
                vg = screens[0].availableVirtualGeometry()
                vx = max(vg.left(), min(vx, vg.right() - 80))
                vy = max(vg.top(), min(vy, vg.bottom() - 40))
            self.game_hud.move(int(vx), int(vy))
        else:
            self.game_hud.reposition(self._hud_screen_rect(), self.ov_pos)
        self.game_hud.show()
        self.game_hud.raise_()
        self.hw_mon.start()

    def on_hud_dragged(self, x, y):
        self.ov_custom_pos = [int(x), int(y)]
        self.save_settings()

    def hide_game_hud(self, force=False):
        if self.hud_previewing and not force:
            if self.game_hud:
                self.game_hud.set_recording_state(False, "00:00:00", f"{self.res}p · {self.fps} FPS")
            return
        self.hud_previewing = False
        if hasattr(self, "btn_ov_preview"):
            self.btn_ov_preview.setText(self.tr_s("ov_preview"))
        self.hw_mon.stop()
        if self.game_hud:
            self.game_hud.hide()

    def toggle_hud_preview(self):
        if self.hud_previewing:
            self.hud_previewing = False
            self.btn_ov_preview.setText(self.tr_s("ov_preview"))
            if not self.rec_active:
                self.hide_game_hud(force=True)
        else:
            self.hud_previewing = True
            self.btn_ov_preview.setText(self.tr_s("ov_preview_hide"))
            self.show_game_hud(recording=self.rec_active)

    def on_hw_metrics(self, data):
        if self.game_hud:
            self.game_hud.update_metrics(data)

    def set_ov_enabled(self, v):
        self.ov_enabled = bool(v)
        self.save_settings()
        if self.rec_active:
            if self.ov_enabled:
                self.show_game_hud(recording=True)
            else:
                self.hide_game_hud(force=True)

    def set_ov_capture(self, v):
        self.ov_capture = bool(v)
        self.save_settings()
        if self.game_hud:
            self.game_hud.set_capture_included(self.ov_capture)

    def set_ov_lock(self, v):
        self.ov_lock = bool(v)
        self.save_settings()
        if self.game_hud:
            self.game_hud.set_clickthrough(self.ov_lock)

    def set_ov_pos(self, pos_key):
        if pos_key in ("tl", "tc", "tr", "bl", "br"):
            self.ov_pos = pos_key
            self.ov_custom_pos = None
            self.save_settings()
            if self.game_hud and self.game_hud.isVisible():
                self.game_hud.reposition(self._hud_screen_rect(), self.ov_pos)

    def set_ov_style(self, st_key):
        if st_key in ("card", "bar", "mini"):
            self.ov_style = st_key
            self.save_settings()
            if self.game_hud:
                self.game_hud.set_style(self.ov_style)
                if self.game_hud.isVisible() and not self.ov_custom_pos:
                    self.game_hud.reposition(self._hud_screen_rect(), self.ov_pos)

    def make_feeder(self):
        if self.a_sys:
            return AudioFeeder("system", err_target_msg=self.tr_s("err_app_target"))
        if self.a_app:
            return AudioFeeder("app", self.app_combo.currentData() or self.fg_pid,
                               err_target_msg=self.tr_s("err_app_target"))
        return None

    def kill_feeder(self):
        if self.feeder:
            self.feeder.stop()
            self.feeder = None

    def start_now(self, keep_foreground=False):
        try:
            os.makedirs(self.out_dir, exist_ok=True)
        except Exception:
            self.set_status(self.tr_s("status_mkdir_err"), err=True)
            self.lock(False)
            self.ring.set_state(False, self.tr_s("ring_ready"))
            return
        cap = self.resolve_capture()
        if isinstance(cap, str):
            self.set_status("⚠ " + cap, err=True)
            self.lock(False)
            self.ring.set_state(False, self.tr_s("ring_ready"))
            self.showNormal()
            return
        self.cap = cap
        stamp = datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        self.base = os.path.join(self.out_dir, "Rec_" + stamp)
        self.cur_path = self.base + "." + self.fmt
        self.parts, self.warns, self.restarts = [], [], 0
        self.fg_pid = foreground_target() if self.a_app else None
        eff = self.eff_enc()
        self.attempts = [("dd", eff)]
        if eff != "libx264":
            self.attempts.append(("dd", "libx264"))
        self.attempts.append(("gdi", "libx264"))
        self.attempt_i = 0
        self.rec_active = True
        self.t0 = time.monotonic()
        self.launch(first=True)
        if self.rec_active and self.proc and self.cap_mode == 2:
            self.show_region_indicator()
        if self.rec_active and self.opt_min and not keep_foreground:
            self.showMinimized()

    def launch(self, first=False):
        grab, enc = self.attempts[self.attempt_i]
        self.err = []
        self.kill_feeder()
        self.feeder = self.make_feeder()
        port = self.feeder.port if self.feeder else None
        part = f"{self.base}.part{len(self.parts) + 1}.mkv"
        cmd = self.build_cmd(grab, enc, part, port)
        self.log(f"START {grab}/{enc} part{len(self.parts) + 1}: " + " ".join(cmd))
        try:
            p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                                 stderr=subprocess.PIPE, creationflags=NOWIN)
        except Exception as e:
            self.fail(str(e))
            return
        self.parts.append(part)
        self.proc = p
        threading.Thread(target=self.drain, args=(p,), daemon=True).start()
        self.seg_t0 = time.monotonic()
        self.set_status(self.tr_s("status_recording"), ring_badge=self.tr_s("ring_rec"))
        self.ticker.start()
        if not self.ring_anim.isActive():
            self.ring_anim.start()
        if first:
            beep("start")
            if self.ov_enabled:
                self.show_game_hud(recording=True)
        QTimer.singleShot(2500, lambda: self.check_alive(p))

    def drain(self, p):
        err = self.err
        for line in iter(p.stderr.readline, b""):
            err.append(line.decode("utf-8", "ignore").strip())
            del err[:-15]

    def err_tail(self, n=6):
        return " | ".join(l for l in self.err[-n:] if l) or "ffmpeg exited"

    def drop_bad_last_part(self):
        if self.parts:
            p = self.parts[-1]
            try:
                if not os.path.isfile(p) or os.path.getsize(p) < 2048:
                    if os.path.isfile(p):
                        os.remove(p)
                    self.parts.pop()
            except OSError:
                pass

    def have_parts(self):
        return any(os.path.isfile(p) and os.path.getsize(p) > 2048 for p in self.parts)

    def check_alive(self, p):
        if p is not self.proc or p.poll() is None or self.busy:
            return
        self.proc = None
        self.log("EARLY EXIT: " + self.err_tail())
        self.drop_bad_last_part()
        self.attempt_i += 1
        if self.attempt_i < len(self.attempts):
            self.launch()
        else:
            tail = self.err_tail()
            if self.have_parts():
                self.warns.append(tail)
                self.stop()
            else:
                self.fail(tail)

    def fail(self, msg):
        self.hide_region_indicator()
        self.hide_game_hud()
        self.proc = None
        self.rec_active = False
        self.kill_feeder()
        self.ticker.stop()
        self.ring_anim.stop()
        self.lock(False)
        self.reset_button()
        self.set_status(self.tr_s("status_start_failed", err=msg[:140]), err=True)
        self.showNormal()

    def reset_button(self):
        self.ring.set_state(False, self.tr_s("ring_ready"))

    def tick(self):
        if not self.rec_active or self.busy:
            return
        el = int(time.monotonic() - self.t0)
        ts = f"{el // 3600:02d}:{el % 3600 // 60:02d}:{el % 60:02d}"
        self.ring.set_timer(ts)
        if self.game_hud and self.game_hud.isVisible():
            self.game_hud.set_recording_state(True, ts, f"{self.res}p · {self.fps} FPS")
        size = 0
        for pth in self.parts:
            try:
                size += os.path.getsize(pth)
            except OSError:
                pass
        p = self.proc
        if p is None:
            self.set_status(self.tr_s("status_reconn"), err=True, ring_badge=self.tr_s("ring_reconn"))
            return
        if self.feeder and self.feeder.error:
            self.set_status(self.tr_s("status_audio_warn", err=self.feeder.error),
                            err=True, ring_badge=self.tr_s("ring_audio_warn"))
        else:
            extra = self.tr_s("status_restarts", n=self.restarts) if self.restarts else ""
            sz = human_size(size)
            self.set_status(self.tr_s("status_rec_sz", sz=sz, extra=extra),
                            ring_badge=self.tr_s("ring_rec_sz", sz=sz))
        if p.poll() is not None and time.monotonic() - self.seg_t0 > 2.6:
            self.on_proc_died()

    def on_proc_died(self):
        self.proc = None
        tail = self.err_tail()
        self.warns.append(tail)
        self.log("DIED: " + tail)
        self.restarts += 1
        self.kill_feeder()
        if self.restarts > 12:
            self.stop()
            return
        QTimer.singleShot(1200, self.resume)

    def resume(self):
        if not self.rec_active or self.busy or self.proc:
            return
        if self.cap_mode == 1:
            try:
                c = self.resolve_capture()
                if isinstance(c, dict):
                    self.cap = c
            except Exception:
                pass
        self.attempt_i = 0
        self.launch()

    def finalize(self, parts, final, fmt):
        good = [p for p in parts if os.path.isfile(p) and os.path.getsize(p) > 2048]
        if not good:
            return ""
        try:
            if len(good) == 1 and fmt == "mkv":
                os.replace(good[0], final)
                return final
            lst = self.base + ".txt"
            with open(lst, "w", encoding="utf-8") as f:
                for g in good:
                    f.write("file '" + g.replace("\\", "/").replace("'", "'\\''") + "'\n")
            cmd = [FFMPEG, "-hide_banner", "-loglevel", "error", "-y", "-f", "concat",
                   "-safe", "0", "-i", lst, "-c", "copy"]
            if fmt == "mp4":
                cmd += ["-movflags", "+faststart"]
            cmd.append(final)
            r = subprocess.run(cmd, capture_output=True, timeout=900, creationflags=NOWIN)
            try:
                os.remove(lst)
            except OSError:
                pass
            if r.returncode == 0 and os.path.isfile(final) and os.path.getsize(final) > 2048:
                for g in good:
                    os.remove(g)
                return final
            self.log("FINALIZE FAILED: " + r.stderr.decode("utf-8", "ignore")[-300:])
        except Exception as e:
            self.log(f"FINALIZE ERROR: {e}")
        return good[0]

    def stop(self):
        if not self.rec_active or self.busy:
            return
        self.hide_region_indicator()
        self.busy = True
        self.ticker.stop()
        self.ring_anim.stop()
        self.set_status(self.tr_s("status_saving"), ring_badge=self.tr_s("ring_saving"))
        p, parts, final, fmt = self.proc, list(self.parts), self.cur_path, self.fmt

        def work():
            if p:
                try:
                    p.stdin.write(b"q")
                    p.stdin.flush()
                except Exception:
                    pass
                try:
                    p.wait(timeout=12)
                except Exception:
                    p.terminate()
            self.bus.stopped.emit(self.finalize(parts, final, fmt))

        threading.Thread(target=work, daemon=True).start()

    def on_stopped(self, path):
        self.hide_region_indicator()
        self.hide_game_hud()
        self.proc = None
        self.busy = False
        self.rec_active = False
        audio_err = self.feeder.error if self.feeder else None
        self.kill_feeder()
        self.ticker.stop()
        self.ring_anim.stop()
        self.lock(False)
        self.reset_button()
        beep("stop")
        if path and os.path.isfile(path) and os.path.getsize(path) > 2048:
            self.last_file = path
            msg = self.tr_s("status_saved", name=os.path.basename(path),
                            sz=human_size(os.path.getsize(path)))
            if self.restarts:
                msg += self.tr_s("status_saved_restarts", n=self.restarts, reason=self.warns[-1][:110])
            if audio_err:
                msg += self.tr_s("status_saved_audio_err", err=audio_err)
            self.set_status(msg, err=bool(self.restarts or audio_err),
                            ring_badge=self.tr_s("ring_saved"), ring_err=False)
        else:
            tail = self.warns[-1] if self.warns else self.err_tail()
            self.set_status(self.tr_s("status_failed", err=tail[:140]), err=True)

    def closeEvent(self, e):
        self.hide_region_indicator()
        self.hide_game_hud(force=True)
        if self.game_hud:
            self.game_hud.close()
            self.game_hud.deleteLater()
            self.game_hud = None
        if self.hw_mon:
            self.hw_mon.shutdown()
        self.save_settings()
        if IS_WIN and HK_THREAD["id"]:
            try:
                user32.PostThreadMessageW(HK_THREAD["id"], 0x8002, 0, 0)
            except Exception:
                pass
        if self.rec_active and not self.busy:
            p = self.proc
            if p:
                try:
                    p.stdin.write(b"q")
                    p.stdin.flush()
                    p.wait(timeout=8)
                except Exception:
                    p.terminate()
            try:
                self.finalize(list(self.parts), self.cur_path, self.fmt)
            except Exception:
                pass
        self.kill_feeder()
        e.accept()


# ───────────────────────── اورلی شیشه‌مات عملکرد سیستم در بازی ─────────────────────────
def _clean_hw_name(name, fallback="Unknown"):
    """Preserve exact full hardware model name while stripping noisy (R)/(TM)/extra spaces."""
    if not name:
        return fallback
    s = str(name).replace("(R)", "").replace("(TM)", "").replace("(r)", "").replace("(tm)", "")
    s = re.sub(r"\bCPU\s*@\s*[\d.]+\s*[GM]Hz\b", "", s, flags=re.IGNORECASE)
    s = re.sub(r"\b\d+-Core Processor\b", "", s, flags=re.IGNORECASE)
    s = re.sub(r"\s+", " ", s).strip(" -")
    return s or fallback


def _is_win11():
    return IS_WIN and getattr(sys.getwindowsversion(), "build", 0) >= 22000


_FROST_TILE_CACHE = {}


def _get_frost_tile(dark=True):
    """Cached 64x64 procedural frosted-glass micro-grain tile for authentic sandblasted glass texture."""
    key = bool(dark)
    pm = _FROST_TILE_CACHE.get(key)
    if pm is not None:
        return pm
    from PySide6.QtGui import QImage
    sz = 64
    img = QImage(sz, sz, QImage.Format_ARGB32_Premultiplied)
    img.fill(0)
    # Deterministic lightweight pseudo-random frosted micro-speckle
    seed = 0x5A17C3
    for y in range(sz):
        for x in range(sz):
            seed = (seed * 1664525 + 1013904223) & 0xFFFFFFFF
            v = (seed >> 24) & 0xFF
            if v > 155:
                a = 12 if dark else 16
                c = 255 if dark else 110
                img.setPixelColor(x, y, QColor(c, c, c, a))
            elif v < 55:
                a = 9 if dark else 10
                img.setPixelColor(x, y, QColor(12, 8, 24, a))
    pm = QPixmap.fromImage(img)
    _FROST_TILE_CACHE[key] = pm
    return pm


def _enable_win_acrylic_blur(hwnd, width, height, dark=True, tint_hex="#9b5cff",
                             radius=16, include_in_capture=True, clickthrough=False):
    """Configure Windows HUD window: capture affinity, drag/click-through, and artifact-free rounded glass."""
    if not IS_WIN or not hwnd:
        return
    try:
        user32 = ctypes.windll.user32
        dwmapi = ctypes.windll.dwmapi
        h = c_void_p(int(hwnd))

        # 1) Capture / Screenshot visibility (0x00 = visible in screenshots & video, 0x11 = excluded)
        try:
            user32.SetWindowDisplayAffinity(h, 0x00 if include_in_capture else 0x11)
        except Exception:
            pass

        # 2) Extended window style: NOACTIVATE + TOOLWINDOW, toggle WS_EX_TRANSPARENT only when locked
        try:
            GWL_EXSTYLE = -20
            WS_EX_TRANSPARENT = 0x00000020
            WS_EX_NOACTIVATE = 0x08000000
            WS_EX_TOOLWINDOW = 0x00000080
            get_ex = getattr(user32, "GetWindowLongPtrW", user32.GetWindowLongW)
            set_ex = getattr(user32, "SetWindowLongPtrW", user32.SetWindowLongW)
            ex = get_ex(h, GWL_EXSTYLE)
            new_ex = (ex | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW)
            if clickthrough:
                new_ex |= WS_EX_TRANSPARENT
            else:
                new_ex &= ~WS_EX_TRANSPARENT
            if new_ex != ex:
                set_ex(h, GWL_EXSTYLE, new_ex)
        except Exception:
            pass

        # 3) Backdrop blur ONLY on Windows 11 where DWM natively clips Acrylic to rounded corners.
        #    On Windows 10, SetWindowCompositionAttribute ignores SetWindowRgn and leaks hollow square
        #    ears beyond rounded corners, so Win10 uses pure anti-aliased Qt frosted glass instead!
        if _is_win11():
            try:
                DWMWA_WINDOW_CORNER_PREFERENCE = 33
                DWMWA_BORDER_COLOR = 34
                DWMWCP_ROUND = c_int(2)
                DWMWA_COLOR_NONE = c_uint32(0xFFFFFFFE)
                dwmapi.DwmSetWindowAttribute(h, DWMWA_WINDOW_CORNER_PREFERENCE, byref(DWMWCP_ROUND), 4)
                dwmapi.DwmSetWindowAttribute(h, DWMWA_BORDER_COLOR, byref(DWMWA_COLOR_NONE), 4)
            except Exception:
                pass

            class ACCENT_POLICY(Structure):
                _fields_ = [
                    ("AccentState", c_int),
                    ("AccentFlags", c_int),
                    ("GradientColor", c_uint32),
                    ("AnimationId", c_int),
                ]

            class WINDOWCOMPOSITIONATTRIBDATA(Structure):
                _fields_ = [
                    ("Attribute", c_int),
                    ("Data", c_void_p),
                    ("SizeOfData", ctypes.c_size_t),
                ]

            tc = QColor(tint_hex)
            if dark:
                r = int(12 * 0.88 + tc.red() * 0.12)
                g = int(10 * 0.88 + tc.green() * 0.12)
                b = int(22 * 0.88 + tc.blue() * 0.12)
                a = 0x58
            else:
                r = int(246 * 0.92 + tc.red() * 0.08)
                g = int(244 * 0.92 + tc.green() * 0.08)
                b = int(252 * 0.92 + tc.blue() * 0.08)
                a = 0x72
            abgr = ((a & 0xFF) << 24) | ((b & 0xFF) << 16) | ((g & 0xFF) << 8) | (r & 0xFF)

            accent = ACCENT_POLICY(4, 2, abgr, 0)
            data = WINDOWCOMPOSITIONATTRIBDATA(19, ctypes.cast(byref(accent), c_void_p), ctypes.sizeof(accent))
            user32.SetWindowCompositionAttribute(h, byref(data))
    except Exception:
        pass


class _NvmlReader:
    """Zero-dependency ctypes wrapper around NVIDIA nvml.dll (CDLL, DriverStore aware, no admin)."""
    class _Util(Structure):
        _fields_ = [("gpu", ctypes.c_uint), ("memory", ctypes.c_uint)]

    class _Mem(Structure):
        _fields_ = [("total", c_uint64), ("free", c_uint64), ("used", c_uint64)]

    class _FanRpm(Structure):
        _fields_ = [("version", ctypes.c_uint), ("fan", ctypes.c_uint), ("speed", ctypes.c_uint)]

    def __init__(self):
        self.lib = None
        self.handle = None
        self.name = None
        if not IS_WIN:
            return
        sys_root = os.environ.get("SystemRoot", r"C:\Windows")
        prog_files = os.environ.get("ProgramFiles", r"C:\Program Files")
        candidates = [
            "nvml.dll",
            os.path.join(sys_root, "System32", "nvml.dll"),
            os.path.join(prog_files, "NVIDIA Corporation", "NVSMI", "nvml.dll"),
        ]
        try:
            candidates.extend(glob.glob(os.path.join(
                sys_root, "System32", "DriverStore", "FileRepository", "nv*", "nvml.dll"
            )))
        except Exception:
            pass

        seen = set()
        for path in candidates:
            if not path or path in seen:
                continue
            seen.add(path)
            try:
                lib = ctypes.CDLL(path)
                init_fn = getattr(lib, "nvmlInit_v2", getattr(lib, "nvmlInit", None))
                if not init_fn:
                    continue
                init_fn.restype = c_int
                if init_fn() != 0:
                    continue
                cnt_fn = getattr(lib, "nvmlDeviceGetCount_v2", getattr(lib, "nvmlDeviceGetCount", None))
                get_h = getattr(lib, "nvmlDeviceGetHandleByIndex_v2",
                                getattr(lib, "nvmlDeviceGetHandleByIndex", None))
                if not get_h:
                    continue
                get_h.argtypes = [ctypes.c_uint, POINTER(c_void_p)]
                get_h.restype = c_int
                count = 1
                if cnt_fn:
                    cnt_fn.argtypes = [POINTER(ctypes.c_uint)]
                    cnt_fn.restype = c_int
                    c_val = ctypes.c_uint(0)
                    if cnt_fn(byref(c_val)) == 0 and c_val.value > 0:
                        count = int(c_val.value)
                h = c_void_p()
                found = False
                for idx in range(min(count, 8)):
                    if get_h(idx, byref(h)) == 0 and h.value:
                        found = True
                        break
                if not found:
                    continue

                lib.nvmlDeviceGetName.argtypes = [c_void_p, ctypes.c_char_p, ctypes.c_uint]
                lib.nvmlDeviceGetName.restype = c_int
                lib.nvmlDeviceGetUtilizationRates.argtypes = [c_void_p, POINTER(self._Util)]
                lib.nvmlDeviceGetUtilizationRates.restype = c_int
                lib.nvmlDeviceGetTemperature.argtypes = [c_void_p, ctypes.c_uint, POINTER(ctypes.c_uint)]
                lib.nvmlDeviceGetTemperature.restype = c_int
                lib.nvmlDeviceGetMemoryInfo.argtypes = [c_void_p, POINTER(self._Mem)]
                lib.nvmlDeviceGetMemoryInfo.restype = c_int
                if hasattr(lib, "nvmlDeviceGetFanSpeed"):
                    lib.nvmlDeviceGetFanSpeed.argtypes = [c_void_p, POINTER(ctypes.c_uint)]
                    lib.nvmlDeviceGetFanSpeed.restype = c_int
                if hasattr(lib, "nvmlDeviceGetFanSpeed_v2"):
                    lib.nvmlDeviceGetFanSpeed_v2.argtypes = [c_void_p, ctypes.c_uint, POINTER(ctypes.c_uint)]
                    lib.nvmlDeviceGetFanSpeed_v2.restype = c_int
                if hasattr(lib, "nvmlDeviceGetFanSpeedRPM"):
                    lib.nvmlDeviceGetFanSpeedRPM.argtypes = [c_void_p, POINTER(self._FanRpm)]
                    lib.nvmlDeviceGetFanSpeedRPM.restype = c_int

                self.lib = lib
                self.handle = h
                buf = ctypes.create_string_buffer(128)
                if lib.nvmlDeviceGetName(h, buf, 128) == 0:
                    self.name = _clean_hw_name(buf.value.decode("utf-8", "ignore"), None)
                break
            except Exception:
                continue

    def read(self):
        if not self.lib or not self.handle:
            return {}
        out = {}
        if self.name:
            out["gpu_name"] = self.name
        try:
            u = self._Util()
            if self.lib.nvmlDeviceGetUtilizationRates(self.handle, byref(u)) == 0:
                out["gpu_pct"] = int(max(0, min(100, u.gpu)))
        except Exception:
            pass
        try:
            t = ctypes.c_uint(0)
            if self.lib.nvmlDeviceGetTemperature(self.handle, 0, byref(t)) == 0:
                if 1 <= t.value <= 130:
                    out["gpu_temp"] = int(t.value)
        except Exception:
            pass
        try:
            m = self._Mem()
            if self.lib.nvmlDeviceGetMemoryInfo(self.handle, byref(m)) == 0 and m.total > 0:
                out["vram_used_gb"] = m.used / (1024.0 ** 3)
                out["vram_total_gb"] = m.total / (1024.0 ** 3)
        except Exception:
            pass
        try:
            f = ctypes.c_uint(0)
            ok = False
            if hasattr(self.lib, "nvmlDeviceGetFanSpeed_v2"):
                ok = (self.lib.nvmlDeviceGetFanSpeed_v2(self.handle, 0, byref(f)) == 0)
            if not ok and hasattr(self.lib, "nvmlDeviceGetFanSpeed"):
                ok = (self.lib.nvmlDeviceGetFanSpeed(self.handle, byref(f)) == 0)
            if ok:
                out["gpu_fan_pct"] = int(max(0, min(100, f.value)))
        except Exception:
            pass
        try:
            if hasattr(self.lib, "nvmlDeviceGetFanSpeedRPM"):
                fr = self._FanRpm(version=(1 << 24) | ctypes.sizeof(self._FanRpm), fan=0, speed=0)
                if self.lib.nvmlDeviceGetFanSpeedRPM(self.handle, byref(fr)) == 0 and fr.speed >= 0:
                    out["gpu_fan_rpm"] = int(fr.speed)
        except Exception:
            pass
        return out

    def close(self):
        if self.lib:
            try:
                self.lib.nvmlShutdown()
            except Exception:
                pass
            self.lib = None
            self.handle = None


class _NvidiaSmiReader:
    """Bulletproof persistent nvidia-smi streamer fallback if nvml.dll fails or is missing."""

    def __init__(self):
        self.proc = None
        self.latest = {}
        self._lock = threading.Lock()
        self._exe = self._find_exe() if IS_WIN else None

    @staticmethod
    def _find_exe():
        p = shutil.which("nvidia-smi")
        if p:
            return p
        sys_root = os.environ.get("SystemRoot", r"C:\Windows")
        prog_files = os.environ.get("ProgramFiles", r"C:\Program Files")
        cands = [
            os.path.join(sys_root, "System32", "nvidia-smi.exe"),
            os.path.join(prog_files, "NVIDIA Corporation", "NVSMI", "nvidia-smi.exe"),
        ]
        try:
            cands.extend(glob.glob(os.path.join(
                sys_root, "System32", "DriverStore", "FileRepository", "nv*", "nvidia-smi.exe"
            )))
        except Exception:
            pass
        for c in cands:
            if os.path.isfile(c):
                return c
        return None

    def start(self):
        if not self._exe or self.proc is not None:
            return
        try:
            cmd = [
                self._exe,
                "--query-gpu=name,utilization.gpu,temperature.gpu,memory.used,memory.total,fan.speed",
                "--format=csv,noheader,nounits",
                "-l", "1",
            ]
            self.proc = subprocess.Popen(
                cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                text=True, creationflags=NOWIN,
            )
            threading.Thread(target=self._reader_loop, daemon=True).start()
        except Exception:
            self.proc = None

    def _reader_loop(self):
        p = self.proc
        if not p or not p.stdout:
            return
        try:
            for line in iter(p.stdout.readline, ""):
                parts = [x.strip() for x in line.strip().split(",")]
                if len(parts) < 6:
                    continue
                snap = {}
                if parts[0]:
                    snap["gpu_name"] = _clean_hw_name(parts[0], "GPU")
                try:
                    snap["gpu_pct"] = int(round(max(0.0, min(100.0, float(parts[1])))))
                except Exception:
                    pass
                try:
                    tv = int(round(float(parts[2])))
                    if 1 <= tv <= 130:
                        snap["gpu_temp"] = tv
                except Exception:
                    pass
                try:
                    mu = float(parts[3])
                    mt = float(parts[4])
                    if mt > 0:
                        snap["vram_used_gb"] = mu / 1024.0
                        snap["vram_total_gb"] = mt / 1024.0
                except Exception:
                    pass
                try:
                    fv = int(round(float(parts[5])))
                    if 0 <= fv <= 100:
                        snap["gpu_fan_pct"] = fv
                except Exception:
                    pass
                with self._lock:
                    self.latest.update(snap)
        except Exception:
            pass

    def read(self):
        with self._lock:
            return dict(self.latest)

    def close(self):
        p = self.proc
        self.proc = None
        if p:
            try:
                p.terminate()
            except Exception:
                pass


class _AmdAdlReader:
    """Zero-dependency ctypes wrapper around AMD atiadlxx.dll / atiadlxy.dll (RX 400..9000)."""

    class _AdapterInfo(Structure):
        _fields_ = [
            ("iSize", c_int),
            ("iAdapterIndex", c_int),
            ("strUDID", ctypes.c_char * 256),
            ("iBusNumber", c_int),
            ("iDeviceNumber", c_int),
            ("iFunctionNumber", c_int),
            ("iVendorID", c_int),
            ("strAdapterName", ctypes.c_char * 256),
            ("strDisplayName", ctypes.c_char * 256),
            ("iPresent", c_int),
            ("iExist", c_int),
            ("strDriverPath", ctypes.c_char * 256),
            ("strDriverPathExt", ctypes.c_char * 256),
            ("strPNPString", ctypes.c_char * 256),
            ("iOSDisplayIndex", c_int),
        ]

    class _SingleSensor(Structure):
        _fields_ = [("supported", c_int), ("value", c_int)]

    class _ODNPerf(Structure):
        _fields_ = [
            ("iCoreClock", c_int),
            ("iMemoryClock", c_int),
            ("iDCEFClock", c_int),
            ("iGFXClock", c_int),
            ("iUVDClock", c_int),
            ("iVCEClock", c_int),
            ("iGPUActivityPercent", c_int),
            ("iCurrentCorePerformanceLevel", c_int),
            ("iCurrentMemoryPerformanceLevel", c_int),
            ("iCurrentDCEFPerformanceLevel", c_int),
            ("iCurrentGFXPerformanceLevel", c_int),
            ("iUVDPerformanceLevel", c_int),
            ("iVCEPerformanceLevel", c_int),
            ("iCurrentBusSpeed", c_int),
            ("iCurrentBusLanes", c_int),
            ("iMaximumBusLanes", c_int),
            ("iVDDC", c_int),
            ("iVDDCI", c_int),
        ]

    class _ODNFan(Structure):
        _fields_ = [
            ("iMode", c_int),
            ("iFanControlMode", c_int),
            ("iCurrentFanSpeedMode", c_int),
            ("iCurrentFanSpeed", c_int),
            ("iTargetFanSpeed", c_int),
            ("iTargetTemperature", c_int),
            ("iMinPerformanceClock", c_int),
            ("iMinFanLimit", c_int),
        ]

    class _OD5Temp(Structure):
        _fields_ = [("iSize", c_int), ("iTemperature", c_int)]

    class _OD5Act(Structure):
        _fields_ = [
            ("iSize", c_int),
            ("iEngineClock", c_int),
            ("iMemoryClock", c_int),
            ("iVddc", c_int),
            ("iActivityPercent", c_int),
            ("iCurrentPerformanceLevel", c_int),
            ("iCurrentBusSpeed", c_int),
            ("iCurrentBusLanes", c_int),
            ("iMaximumBusLanes", c_int),
            ("iReserved", c_int),
        ]

    class _OD5Fan(Structure):
        _fields_ = [
            ("iSize", c_int),
            ("iSpeedType", c_int),
            ("iFanSpeed", c_int),
            ("iFlags", c_int),
        ]

    class _OD6Fan(Structure):
        _fields_ = [
            ("iSpeedType", c_int),
            ("iFanSpeedPercent", c_int),
            ("iFanSpeedRPM", c_int),
            ("iExtValue", c_int),
            ("iExtMask", c_int),
        ]

    class _MemInfo(Structure):
        _fields_ = [
            ("iMemorySize", c_longlong),
            ("strMemoryType", ctypes.c_char * 256),
            ("iMemoryBandwidth", c_longlong),
        ]

    class _MemInfoX4(Structure):
        _fields_ = [
            ("iMemorySize", c_longlong),
            ("strMemoryType", ctypes.c_char * 256),
            ("iMemoryBandwidth", c_longlong),
            ("iHyperMemorySize", c_longlong),
            ("iInvisibleMemorySize", c_longlong),
            ("iVisibleMemorySize", c_longlong),
            ("iVramVendorRevId", c_longlong),
            ("iMemoryBandWidthX2", c_longlong),
            ("iMemoryBitRateX2", c_longlong),
        ]

    def __init__(self):
        self.lib = None
        self.ctx = c_void_p()
        self.adapter_idx = None
        self.name = None
        self.vram_total_gb = None
        self._cb = None
        if not IS_WIN:
            return
        for dll_name in ("atiadlxx.dll", "atiadlxy.dll"):
            try:
                lib = ctypes.CDLL(dll_name)
                malloc_fn = ctypes.cdll.msvcrt.malloc
                malloc_fn.argtypes = [ctypes.c_size_t]
                malloc_fn.restype = c_void_p
                cb_type = ctypes.CFUNCTYPE(c_void_p, c_int)
                self._cb = cb_type(lambda sz: malloc_fn(max(1, int(sz))))

                create_fn = lib.ADL2_Main_Control_Create
                create_fn.argtypes = [cb_type, c_int, POINTER(c_void_p)]
                create_fn.restype = c_int
                ctx = c_void_p()
                if create_fn(self._cb, 1, byref(ctx)) != 0 or not ctx.value:
                    continue

                num_fn = lib.ADL2_Adapter_NumberOfAdapters_Get
                num_fn.argtypes = [c_void_p, POINTER(c_int)]
                num_fn.restype = c_int
                n = c_int(0)
                if num_fn(ctx, byref(n)) != 0 or n.value <= 0:
                    continue

                arr_t = self._AdapterInfo * n.value
                infos = arr_t()
                info_fn = lib.ADL2_Adapter_AdapterInfo_Get
                info_fn.argtypes = [c_void_p, c_void_p, c_int]
                info_fn.restype = c_int
                if info_fn(ctx, byref(infos), ctypes.sizeof(infos)) != 0:
                    continue

                best_idx = None
                best_score = -1
                best_name = None
                for a in infos:
                    aname = a.strAdapterName.decode("utf-8", "ignore").strip()
                    if not aname:
                        continue
                    al = aname.lower()
                    if a.iVendorID != 1002 and "amd" not in al and "radeon" not in al:
                        continue
                    score = 1
                    if "rx " in al or "radeon pro" in al or "xt" in al or "vega" in al:
                        score += 3
                    if a.iPresent:
                        score += 2
                    if score > best_score:
                        best_score = score
                        best_idx = int(a.iAdapterIndex)
                        best_name = _clean_hw_name(aname, "AMD Radeon")

                if best_idx is None:
                    continue
                self.lib = lib
                self.ctx = ctx
                self.adapter_idx = best_idx
                self.name = best_name

                if hasattr(lib, "ADL2_Adapter_MemoryInfoX4_Get"):
                    try:
                        mfn = lib.ADL2_Adapter_MemoryInfoX4_Get
                        mfn.argtypes = [c_void_p, c_int, POINTER(self._MemInfoX4)]
                        mfn.restype = c_int
                        mi = self._MemInfoX4()
                        if mfn(ctx, best_idx, byref(mi)) == 0 and mi.iMemorySize > 0:
                            self.vram_total_gb = mi.iMemorySize / (1024.0 ** 3)
                    except Exception:
                        pass
                if not self.vram_total_gb and hasattr(lib, "ADL2_Adapter_MemoryInfo_Get"):
                    try:
                        mfn = lib.ADL2_Adapter_MemoryInfo_Get
                        mfn.argtypes = [c_void_p, c_int, POINTER(self._MemInfo)]
                        mfn.restype = c_int
                        mi = self._MemInfo()
                        if mfn(ctx, best_idx, byref(mi)) == 0 and mi.iMemorySize > 0:
                            self.vram_total_gb = mi.iMemorySize / (1024.0 ** 3)
                    except Exception:
                        pass
                break
            except Exception:
                continue

    def read(self):
        if not self.lib or self.adapter_idx is None:
            return {}
        lib = self.lib
        ctx = self.ctx
        idx = self.adapter_idx
        out = {}
        if self.name:
            out["gpu_name"] = self.name
        if self.vram_total_gb:
            out["vram_total_gb"] = self.vram_total_gb

        if hasattr(lib, "ADL2_New_QueryPMLogData_Get"):
            try:
                class _PM(Structure):
                    _fields_ = [("size", c_int), ("sensors", _AmdAdlReader._SingleSensor * 256)]
                fn = lib.ADL2_New_QueryPMLogData_Get
                fn.argtypes = [c_void_p, c_int, POINTER(_PM)]
                fn.restype = c_int
                pm = _PM()
                pm.size = ctypes.sizeof(pm)
                if fn(ctx, idx, byref(pm)) == 0:
                    s = pm.sensors
                    if s[4].supported and 1 <= s[4].value <= 130:
                        out["gpu_temp"] = int(s[4].value)
                    elif s[5].supported and 1 <= s[5].value <= 130:
                        out["gpu_temp"] = int(s[5].value)
                    if s[19].supported and 0 <= s[19].value <= 100:
                        out["gpu_pct"] = int(s[19].value)
                    if s[14].supported and s[14].value >= 0:
                        out["gpu_fan_rpm"] = int(s[14].value)
                    if s[15].supported and 0 <= s[15].value <= 100:
                        out["gpu_fan_pct"] = int(s[15].value)
            except Exception:
                pass

        if "gpu_temp" not in out and hasattr(lib, "ADL2_OverdriveN_Temperature_Get"):
            try:
                fn = lib.ADL2_OverdriveN_Temperature_Get
                fn.argtypes = [c_void_p, c_int, c_int, POINTER(c_int)]
                fn.restype = c_int
                tv = c_int(0)
                if fn(ctx, idx, 1, byref(tv)) == 0 and tv.value > 0:
                    c = tv.value // 1000 if tv.value > 200 else tv.value
                    if 1 <= c <= 130:
                        out["gpu_temp"] = int(c)
            except Exception:
                pass
        if "gpu_pct" not in out and hasattr(lib, "ADL2_OverdriveN_PerformanceStatus_Get"):
            try:
                fn = lib.ADL2_OverdriveN_PerformanceStatus_Get
                fn.argtypes = [c_void_p, c_int, POINTER(self._ODNPerf)]
                fn.restype = c_int
                ps = self._ODNPerf()
                if fn(ctx, idx, byref(ps)) == 0 and 0 <= ps.iGPUActivityPercent <= 100:
                    out["gpu_pct"] = int(ps.iGPUActivityPercent)
            except Exception:
                pass
        if ("gpu_fan_rpm" not in out or "gpu_fan_pct" not in out) and hasattr(lib, "ADL2_Overdrive6_FanSpeed_Get"):
            try:
                fn = lib.ADL2_Overdrive6_FanSpeed_Get
                fn.argtypes = [c_void_p, c_int, POINTER(self._OD6Fan)]
                fn.restype = c_int
                f6 = self._OD6Fan(iSpeedType=3)
                if fn(ctx, idx, byref(f6)) == 0:
                    if "gpu_fan_pct" not in out and ((f6.iSpeedType & 1) or f6.iSpeedType == 0) and 0 <= f6.iFanSpeedPercent <= 100:
                        out["gpu_fan_pct"] = int(f6.iFanSpeedPercent)
                    if "gpu_fan_rpm" not in out and ((f6.iSpeedType & 2) or f6.iSpeedType == 0) and 0 <= f6.iFanSpeedRPM <= 15000:
                        out["gpu_fan_rpm"] = int(f6.iFanSpeedRPM)
            except Exception:
                pass

        if ("gpu_fan_rpm" not in out or "gpu_fan_pct" not in out) and hasattr(lib, "ADL2_OverdriveN_FanControl_Get"):
            try:
                fn = lib.ADL2_OverdriveN_FanControl_Get
                fn.argtypes = [c_void_p, c_int, POINTER(self._ODNFan)]
                fn.restype = c_int
                fc = self._ODNFan()
                if fn(ctx, idx, byref(fc)) == 0 and fc.iCurrentFanSpeed >= 0:
                    if fc.iCurrentFanSpeedMode == 2 and "gpu_fan_rpm" not in out:
                        out["gpu_fan_rpm"] = int(fc.iCurrentFanSpeed)
                    elif fc.iCurrentFanSpeedMode == 1 and fc.iCurrentFanSpeed <= 100 and "gpu_fan_pct" not in out:
                        out["gpu_fan_pct"] = int(fc.iCurrentFanSpeed)
            except Exception:
                pass

        if "gpu_temp" not in out and hasattr(lib, "ADL2_Overdrive5_Temperature_Get"):
            try:
                fn = lib.ADL2_Overdrive5_Temperature_Get
                fn.argtypes = [c_void_p, c_int, c_int, POINTER(self._OD5Temp)]
                fn.restype = c_int
                tp = self._OD5Temp(iSize=ctypes.sizeof(self._OD5Temp))
                if fn(ctx, idx, 0, byref(tp)) == 0 and tp.iTemperature > 0:
                    c = tp.iTemperature // 1000
                    if 1 <= c <= 130:
                        out["gpu_temp"] = int(c)
            except Exception:
                pass
        if "gpu_pct" not in out and hasattr(lib, "ADL2_Overdrive5_CurrentActivity_Get"):
            try:
                fn = lib.ADL2_Overdrive5_CurrentActivity_Get
                fn.argtypes = [c_void_p, c_int, POINTER(self._OD5Act)]
                fn.restype = c_int
                ac = self._OD5Act(iSize=ctypes.sizeof(self._OD5Act))
                if fn(ctx, idx, byref(ac)) == 0 and 0 <= ac.iActivityPercent <= 100:
                    out["gpu_pct"] = int(ac.iActivityPercent)
            except Exception:
                pass
        if ("gpu_fan_rpm" not in out or "gpu_fan_pct" not in out) and hasattr(lib, "ADL2_Overdrive5_FanSpeed_Get"):
            try:
                fn = lib.ADL2_Overdrive5_FanSpeed_Get
                fn.argtypes = [c_void_p, c_int, c_int, POINTER(self._OD5Fan)]
                fn.restype = c_int
                if "gpu_fan_pct" not in out:
                    fs1 = self._OD5Fan(iSize=ctypes.sizeof(self._OD5Fan), iSpeedType=1)
                    if fn(ctx, idx, 0, byref(fs1)) == 0 and 0 <= fs1.iFanSpeed <= 100:
                        out["gpu_fan_pct"] = int(fs1.iFanSpeed)
                if "gpu_fan_rpm" not in out:
                    fs2 = self._OD5Fan(iSize=ctypes.sizeof(self._OD5Fan), iSpeedType=2)
                    if fn(ctx, idx, 0, byref(fs2)) == 0 and fs2.iFanSpeed >= 0:
                        out["gpu_fan_rpm"] = int(fs2.iFanSpeed)
            except Exception:
                pass
        if (("gpu_fan_rpm" in out) ^ ("gpu_fan_pct" in out)) and hasattr(lib, "ADL2_Overdrive5_FanSpeedInfo_Get"):
            try:
                class _OD5FanInfo(Structure):
                    _fields_ = [("iSize", c_int), ("iFlags", c_int),
                                ("iMinPercent", c_int), ("iMaxPercent", c_int),
                                ("iMinRPM", c_int), ("iMaxRPM", c_int)]
                fn = lib.ADL2_Overdrive5_FanSpeedInfo_Get
                fn.argtypes = [c_void_p, c_int, c_int, POINTER(_OD5FanInfo)]
                fn.restype = c_int
                fi = _OD5FanInfo(iSize=ctypes.sizeof(_OD5FanInfo))
                if fn(ctx, idx, 0, byref(fi)) == 0 and fi.iMaxRPM > 0:
                    if "gpu_fan_pct" not in out and "gpu_fan_rpm" in out:
                        out["gpu_fan_pct"] = max(0, min(100, int(round(out["gpu_fan_rpm"] * 100.0 / fi.iMaxRPM))))
                    elif "gpu_fan_rpm" not in out and "gpu_fan_pct" in out:
                        out["gpu_fan_rpm"] = max(0, int(round(out["gpu_fan_pct"] * fi.iMaxRPM / 100.0)))
            except Exception:
                pass

        if hasattr(lib, "ADL2_Adapter_DedicatedVRAMUsage_Get"):
            try:
                fn = lib.ADL2_Adapter_DedicatedVRAMUsage_Get
                fn.argtypes = [c_void_p, c_int, POINTER(c_int)]
                fn.restype = c_int
                mb = c_int(0)
                if fn(ctx, idx, byref(mb)) == 0 and mb.value >= 0:
                    out["vram_used_gb"] = mb.value / 1024.0
            except Exception:
                pass
        return out

    def close(self):
        if self.lib and self.ctx and self.ctx.value:
            try:
                fn = self.lib.ADL2_Main_Control_Destroy
                fn.argtypes = [c_void_p]
                fn.restype = c_int
                fn(self.ctx)
            except Exception:
                pass
        self.lib = None
        self.ctx = c_void_p()


class _WinPdhGpuReader:
    """Windows native WDDM GPU Counters via pdh.dll (exact Task Manager GPU % & 64-bit VRAM on ANY GPU)."""

    class _FmtVal(Structure):
        _fields_ = [("CStatus", c_uint32), ("doubleValue", ctypes.c_double)]

    def __init__(self):
        self.pdh = None
        self.q = c_void_p()
        self.h_util = c_void_p()
        self.h_vram_u = c_void_p()
        self.h_vram_t = c_void_p()
        if not IS_WIN:
            return
        try:
            pdh = ctypes.windll.pdh
            pdh.PdhOpenQueryW.argtypes = [c_wchar_p, c_void_p, POINTER(c_void_p)]
            pdh.PdhOpenQueryW.restype = c_uint32
            pdh.PdhAddEnglishCounterW.argtypes = [c_void_p, c_wchar_p, c_void_p, POINTER(c_void_p)]
            pdh.PdhAddEnglishCounterW.restype = c_uint32
            pdh.PdhCollectQueryData.argtypes = [c_void_p]
            pdh.PdhCollectQueryData.restype = c_uint32
            pdh.PdhGetFormattedCounterArrayW.argtypes = [
                c_void_p, c_uint32, POINTER(c_uint32), POINTER(c_uint32), c_void_p
            ]
            pdh.PdhGetFormattedCounterArrayW.restype = c_uint32
            pdh.PdhCloseQuery.argtypes = [c_void_p]
            pdh.PdhCloseQuery.restype = c_uint32

            q = c_void_p()
            if pdh.PdhOpenQueryW(None, None, byref(q)) != 0:
                return
            self.pdh = pdh
            self.q = q

            h1 = c_void_p()
            if pdh.PdhAddEnglishCounterW(q, r"\GPU Engine(*engtype_3D)\Utilization Percentage", None, byref(h1)) == 0:
                self.h_util = h1
            elif pdh.PdhAddEnglishCounterW(q, r"\GPU Engine(*)\Utilization Percentage", None, byref(h1)) == 0:
                self.h_util = h1

            h2 = c_void_p()
            if pdh.PdhAddEnglishCounterW(q, r"\GPU Adapter Memory(*)\Dedicated Usage", None, byref(h2)) == 0:
                self.h_vram_u = h2
            h3 = c_void_p()
            if pdh.PdhAddEnglishCounterW(q, r"\GPU Adapter Memory(*)\Dedicated Limit", None, byref(h3)) == 0:
                self.h_vram_t = h3

            pdh.PdhCollectQueryData(q)
        except Exception:
            self.close()

    def _read_array(self, h_counter):
        if not self.pdh or not h_counter or not h_counter.value:
            return []
        try:
            class _Item(Structure):
                _fields_ = [("szName", c_wchar_p), ("FmtValue", _WinPdhGpuReader._FmtVal)]
            PDH_FMT_DOUBLE = 0x00000200
            buf_sz = c_uint32(0)
            cnt = c_uint32(0)
            self.pdh.PdhGetFormattedCounterArrayW(h_counter, PDH_FMT_DOUBLE, byref(buf_sz), byref(cnt), None)
            if buf_sz.value == 0 or cnt.value == 0:
                return []
            buf = ctypes.create_string_buffer(buf_sz.value)
            st = self.pdh.PdhGetFormattedCounterArrayW(h_counter, PDH_FMT_DOUBLE, byref(buf_sz), byref(cnt), buf)
            if st != 0:
                return []
            arr = ctypes.cast(buf, POINTER(_Item))
            vals = []
            for i in range(cnt.value):
                item = arr[i]
                if item.FmtValue.CStatus in (0, 1):
                    v = item.FmtValue.doubleValue
                    if math.isfinite(v) and v >= 0.0:
                        vals.append(v)
            return vals
        except Exception:
            return []

    def read(self):
        if not self.pdh or not self.q or not self.q.value:
            return {}
        try:
            if self.pdh.PdhCollectQueryData(self.q) != 0:
                return {}
        except Exception:
            return {}
        out = {}
        if self.h_util and self.h_util.value:
            uv = self._read_array(self.h_util)
            if uv:
                out["gpu_pct"] = int(round(max(0.0, min(100.0, sum(uv)))))
        if self.h_vram_u and self.h_vram_u.value:
            mv = self._read_array(self.h_vram_u)
            if mv:
                out["vram_used_gb"] = max(mv) / (1024.0 ** 3)
        if self.h_vram_t and self.h_vram_t.value:
            tv = self._read_array(self.h_vram_t)
            if tv:
                mx = max(tv)
                if mx > 0:
                    out["vram_total_gb"] = mx / (1024.0 ** 3)
        return out

    def close(self):
        if self.pdh and self.q and self.q.value:
            try:
                self.pdh.PdhCloseQuery(self.q)
            except Exception:
                pass
        self.pdh = None
        self.q = c_void_p()


def _read_hwinfo_shm():
    """Read live CPU/GPU temps, fan speeds, VRAM, and load from HWiNFO64 shared memory if running."""
    if not IS_WIN:
        return {}
    try:
        k32 = ctypes.windll.kernel32
        k32.OpenFileMappingW.restype = c_void_p
        k32.MapViewOfFile.restype = c_void_p
        FILE_MAP_READ = 0x0004
        hmap = k32.OpenFileMappingW(FILE_MAP_READ, False, "Global\\HWiNFO_SENS_SM2")
        if not hmap:
            return {}
        view = k32.MapViewOfFile(hmap, FILE_MAP_READ, 0, 0, 0)
        if not view:
            k32.CloseHandle(hmap)
            return {}
        try:
            hdr = ctypes.string_at(view, 44)
            sig, _ver, _rev, _pt, s_off, s_sz, s_num, r_off, r_sz, r_num = struct.unpack_from("<4sIIQIIIIII", hdr, 0)
            if sig != b"HWiS" or s_num > 512 or r_num > 4096:
                return {}
            total_len = max(s_off + s_sz * s_num, r_off + r_sz * r_num)
            if total_len <= 44 or total_len > 8 * 1024 * 1024:
                return {}
            raw = ctypes.string_at(view, total_len)
        finally:
            k32.UnmapViewOfFile(view)
            k32.CloseHandle(hmap)

        sensors = {}
        for i in range(s_num):
            base = s_off + i * s_sz
            if base + 264 > len(raw):
                break
            name_orig = raw[base + 8:base + 136].split(b"\x00", 1)[0].decode("latin1", "ignore")
            sensors[i] = name_orig.lower()

        out = {}
        cpu_temp_prio = 99
        gpu_temp_prio = 99
        fb_cpu_fan_rpm = None
        fb_cpu_fan_pct = None
        for i in range(r_num):
            base = r_off + i * r_sz
            if base + 316 > len(raw):
                break
            rtype, sidx, _rid = struct.unpack_from("<III", raw, base)
            lbl_o = raw[base + 12:base + 140].split(b"\x00", 1)[0].decode("latin1", "ignore").lower()
            lbl_u = raw[base + 140:base + 268].split(b"\x00", 1)[0].decode("latin1", "ignore").lower()
            unit = raw[base + 268:base + 284].split(b"\x00", 1)[0].decode("latin1", "ignore").lower()
            val = struct.unpack_from("<d", raw, base + 284)[0]
            if not math.isfinite(val):
                continue
            sname = sensors.get(sidx, "")
            lbl = lbl_u or lbl_o
            is_gpu_hw = ("gpu" in sname or "radeon" in sname or "geforce" in sname or "rtx" in sname or "gtx" in sname or "gpu" in lbl)

            if rtype == 1 and ("cpu" in sname or "ryzen" in sname or "intel" in sname or "cpu" in lbl):
                if 1.0 <= val <= 125.0:
                    pr = 99
                    if "package" in lbl or "tctl" in lbl or "tdie" in lbl:
                        pr = 1
                    elif "core max" in lbl or "cpu die" in lbl:
                        pr = 2
                    elif "cpu" in lbl and "gpu" not in lbl:
                        pr = 3
                    if pr < cpu_temp_prio:
                        cpu_temp_prio = pr
                        out["cpu_temp"] = int(round(val))

            if rtype == 1 and is_gpu_hw:
                if 1.0 <= val <= 125.0:
                    pr = 99
                    if lbl in ("gpu temperature", "gpu core", "gpu temp"):
                        pr = 1
                    elif "gpu" in lbl and "hot spot" not in lbl and "memory" not in lbl:
                        pr = 2
                    elif "hot spot" in lbl:
                        pr = 3
                    if pr < gpu_temp_prio:
                        gpu_temp_prio = pr
                        out["gpu_temp"] = int(round(val))

            if rtype == 5 or "rpm" in unit:
                if 0 <= val <= 15000:
                    if is_gpu_hw and "gpu_fan_rpm" not in out:
                        out["gpu_fan_rpm"] = int(round(val))
                    elif (not is_gpu_hw) and ("cpu" in lbl) and "cpu_fan_rpm" not in out:
                        out["cpu_fan_rpm"] = int(round(val))
                    elif (not is_gpu_hw) and fb_cpu_fan_rpm is None and val > 0:
                        fb_cpu_fan_rpm = int(round(val))
            elif "%" in unit and ("fan" in lbl or "pwm" in lbl):
                pv = int(round(max(0.0, min(100.0, val))))
                if is_gpu_hw and "gpu_fan_pct" not in out:
                    out["gpu_fan_pct"] = pv
                elif (not is_gpu_hw) and ("cpu" in lbl) and "cpu_fan_pct" not in out:
                    out["cpu_fan_pct"] = pv
                elif (not is_gpu_hw) and fb_cpu_fan_pct is None:
                    fb_cpu_fan_pct = pv

            if is_gpu_hw:
                if "%" in unit and ("core load" in lbl or "d3d usage" in lbl or "gpu utilization" in lbl):
                    out.setdefault("gpu_pct", int(round(max(0.0, min(100.0, val)))))
                elif "memory allocated" in lbl or "memory used" in lbl or "d3d memory dedicated" in lbl:
                    gb = val / 1024.0 if "mb" in unit else (val if "gb" in unit else None)
                    if gb is not None and gb >= 0:
                        out.setdefault("vram_used_gb", gb)
        if "cpu_fan_rpm" not in out and fb_cpu_fan_rpm is not None:
            out["cpu_fan_rpm"] = fb_cpu_fan_rpm
        if "cpu_fan_pct" not in out and fb_cpu_fan_pct is not None:
            out["cpu_fan_pct"] = fb_cpu_fan_pct
        return out
    except Exception:
        return {}


class HardwareMonitor(QObject):
    """Non-blocking multi-backend telemetry engine (NVML + nvidia-smi + AMD ADL + Win PDH + HWiNFO + LHM)."""
    updated = Signal(dict)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._stop = threading.Event()
        self._thread = None
        self._nvml = None
        self._nvsmi = None
        self._adl = None
        self._pdh = None
        self._specs_loaded = False
        self._cim_started = False
        self._lhm_ns = None
        self._acpi_ok = None
        self._prev_cpu = None
        self._last_wmi_ts = 0.0
        self._wmi_cache = {}
        self.specs = dict(
            cpu_name="CPU",
            gpu_name="GPU",
            ram_name="RAM",
            vram_total_gb=None,
            ram_total_gb=0.0,
        )

    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()

    def shutdown(self):
        self._stop.set()
        for obj in (self._nvml, self._nvsmi, self._adl, self._pdh):
            if obj:
                try:
                    obj.close()
                except Exception:
                    pass
        self._nvml = self._nvsmi = self._adl = self._pdh = None

    def _run_ps(self, script, timeout=3.5):
        if not IS_WIN:
            return ""
        try:
            r = subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden",
                 "-Command", script],
                capture_output=True, text=True, timeout=timeout, creationflags=NOWIN,
            )
            return r.stdout.strip() if r.returncode == 0 else ""
        except Exception:
            return ""

    def _load_cim_specs_async(self):
        """Fetch RAM DDR/MHz & fallback GPU name asynchronously so live HUD never blocks."""
        ps = (
            "$g = Get-CimInstance Win32_VideoController | Select-Object Name,AdapterRAM;"
            "$m = Get-CimInstance Win32_PhysicalMemory | Select-Object SMBIOSMemoryType,ConfiguredClockSpeed,Speed,Capacity;"
            "@{gpu=@($g);mem=@($m)} | ConvertTo-Json -Depth 3 -Compress"
        )
        raw = self._run_ps(ps, timeout=5.0)
        if not raw:
            return
        try:
            info = json.loads(raw)
            if self.specs.get("gpu_name") in (None, "", "GPU"):
                gpus = info.get("gpu") or []
                if isinstance(gpus, dict):
                    gpus = [gpus]
                best = None
                best_score = -1
                for g in gpus:
                    gn = (g.get("Name") or "").strip()
                    if not gn:
                        continue
                    gl = gn.lower()
                    if any(k in gl for k in ("nvidia", "geforce", "rtx", "gtx", "radeon", "rx ", "arc ")):
                        sc = 3
                    elif "basic display" in gl or "virtual" in gl or "parsec" in gl:
                        sc = 0
                    else:
                        sc = 2
                    if sc > best_score:
                        best_score = sc
                        best = g
                if best:
                    self.specs["gpu_name"] = _clean_hw_name(best.get("Name"), "GPU")
                    if not self.specs.get("vram_total_gb"):
                        aram = best.get("AdapterRAM") or 0
                        if isinstance(aram, (int, float)) and aram > 0:
                            self.specs["vram_total_gb"] = aram / (1024.0 ** 3)
            mems = info.get("mem") or []
            if isinstance(mems, dict):
                mems = [mems]
            ddr_map = {20: "DDR", 21: "DDR2", 24: "DDR3", 26: "DDR4", 30: "LPDDR4", 34: "DDR5", 35: "LPDDR5"}
            ddr = ""
            mhz = 0
            for m in mems:
                mt = m.get("SMBIOSMemoryType")
                if not ddr and mt in ddr_map:
                    ddr = ddr_map[mt]
                spd = m.get("ConfiguredClockSpeed") or m.get("Speed") or 0
                if isinstance(spd, (int, float)) and spd > mhz:
                    mhz = int(spd)
            tot_label = f"{round(self.specs['ram_total_gb']):.0f} GB" if self.specs["ram_total_gb"] else ""
            parts = [p for p in (tot_label, ddr) if p]
            base_ram = " ".join(parts) if parts else "RAM"
            self.specs["ram_name"] = f"{base_ram} · {mhz} MHz" if mhz > 0 else base_ram
        except Exception:
            pass

    def _load_static_specs(self):
        if self._specs_loaded:
            return
        self._specs_loaded = True
        if IS_WIN:
            try:
                import winreg
                with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                                    r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as k:
                    val, _ = winreg.QueryValueEx(k, "ProcessorNameString")
                    self.specs["cpu_name"] = _clean_hw_name(val, "CPU")
            except Exception:
                self.specs["cpu_name"] = _clean_hw_name(os.environ.get("PROCESSOR_IDENTIFIER"), "CPU")

            self._nvml = _NvmlReader()
            if self._nvml.name:
                self.specs["gpu_name"] = self._nvml.name
            else:
                self._nvsmi = _NvidiaSmiReader()
                self._nvsmi.start()

            if not self._nvml.lib:
                self._adl = _AmdAdlReader()
                if self._adl.name:
                    self.specs["gpu_name"] = self._adl.name
                    if self._adl.vram_total_gb:
                        self.specs["vram_total_gb"] = self._adl.vram_total_gb

            self._pdh = _WinPdhGpuReader()

            _, ram_tot, _ = self._win_ram()
            if ram_tot:
                self.specs["ram_total_gb"] = ram_tot
                self.specs["ram_name"] = f"{round(ram_tot):.0f} GB RAM"

            if not self._cim_started:
                self._cim_started = True
                threading.Thread(target=self._load_cim_specs_async, daemon=True).start()
        else:
            try:
                with open("/proc/cpuinfo", "r", encoding="utf-8", errors="ignore") as f:
                    for line in f:
                        if line.lower().startswith("model name"):
                            self.specs["cpu_name"] = _clean_hw_name(line.split(":", 1)[1], "CPU")
                            break
            except Exception:
                pass
            _, ram_tot, _ = self._linux_ram()
            if ram_tot:
                self.specs["ram_total_gb"] = ram_tot
                self.specs["ram_name"] = f"{round(ram_tot):.0f} GB RAM"

    def _win_cpu_pct(self):
        try:
            class FILETIME(Structure):
                _fields_ = [("lo", c_uint32), ("hi", c_uint32)]
            idle, kern, usr = FILETIME(), FILETIME(), FILETIME()
            if not ctypes.windll.kernel32.GetSystemTimes(byref(idle), byref(kern), byref(usr)):
                return None
            i = (idle.hi << 32) | idle.lo
            k = (kern.hi << 32) | kern.lo
            u = (usr.hi << 32) | usr.lo
            prev = self._prev_cpu
            self._prev_cpu = (i, k, u)
            if prev is None:
                return None
            di = i - prev[0]
            dk = k - prev[1]
            du = u - prev[2]
            tot = dk + du
            if tot <= 0:
                return 0
            return int(round(max(0.0, min(100.0, 100.0 * (tot - di) / tot))))
        except Exception:
            return None

    def _win_ram(self):
        try:
            class MEMORYSTATUSEX(Structure):
                _fields_ = [
                    ("dwLength", c_uint32),
                    ("dwMemoryLoad", c_uint32),
                    ("ullTotalPhys", c_uint64),
                    ("ullAvailPhys", c_uint64),
                    ("ullTotalPageFile", c_uint64),
                    ("ullAvailPageFile", c_uint64),
                    ("ullTotalVirtual", c_uint64),
                    ("ullAvailVirtual", c_uint64),
                    ("sullAvailExtendedVirtual", c_uint64),
                ]
            ms = MEMORYSTATUSEX()
            ms.dwLength = ctypes.sizeof(ms)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(byref(ms)):
                tot = ms.ullTotalPhys / (1024.0 ** 3)
                used = (ms.ullTotalPhys - ms.ullAvailPhys) / (1024.0 ** 3)
                pct = int(ms.dwMemoryLoad)
                return used, tot, pct
        except Exception:
            pass
        return 0.0, 0.0, 0

    def _linux_cpu_pct(self):
        try:
            with open("/proc/stat", "r", encoding="utf-8") as f:
                vals = [int(x) for x in f.readline().split()[1:8]]
            idle = vals[3] + (vals[4] if len(vals) > 4 else 0)
            tot = sum(vals)
            prev = self._prev_cpu
            self._prev_cpu = (idle, tot)
            if prev is None:
                return None
            dt = tot - prev[1]
            di = idle - prev[0]
            return int(round(max(0.0, min(100.0, 100.0 * (dt - di) / dt)))) if dt > 0 else 0
        except Exception:
            return None

    def _linux_ram(self):
        try:
            mem = {}
            with open("/proc/meminfo", "r", encoding="utf-8") as f:
                for line in f:
                    if line.startswith(("MemTotal:", "MemAvailable:")):
                        k, v = line.split(":", 1)
                        mem[k] = int(v.strip().split()[0])
            tot = mem.get("MemTotal", 0) / (1024.0 ** 2)
            avail = mem.get("MemAvailable", 0) / (1024.0 ** 2)
            used = max(0.0, tot - avail)
            pct = int(round(100.0 * used / tot)) if tot > 0 else 0
            return used, tot, pct
        except Exception:
            return 0.0, 0.0, 0

    def _poll_lhm_or_acpi(self, need_cpu_temp, need_gpu):
        if not IS_WIN:
            return {}
        now = time.monotonic()
        if now - self._last_wmi_ts < 2.2:
            return self._wmi_cache
        self._last_wmi_ts = now

        if self._lhm_ns is None:
            ps = (
                "foreach ($ns in @('root\\LibreHardwareMonitor','root\\OpenHardwareMonitor')){"
                "try { $x = Get-CimInstance -Namespace $ns -ClassName Sensor -ErrorAction Stop | Select-Object -First 1; "
                "if ($x) { Write-Output $ns; break } } catch {} }"
            )
            self._lhm_ns = self._run_ps(ps, timeout=2.5) or ""

        res = {}
        if self._lhm_ns:
            ps = (
                f"Get-CimInstance -Namespace '{self._lhm_ns}' -ClassName Sensor | "
                "Where-Object { $_.SensorType -in @('Temperature','Load','Fan','Control','SmallData') } | "
                "Select-Object Name,SensorType,Value,Parent | ConvertTo-Json -Compress"
            )
            raw = self._run_ps(ps, timeout=2.8)
            if raw:
                try:
                    rows = json.loads(raw)
                    if isinstance(rows, dict):
                        rows = [rows]
                    for r in rows:
                        nm = (r.get("Name") or "").lower()
                        st = (r.get("SensorType") or "").lower()
                        par = (r.get("Parent") or "").lower()
                        val = r.get("Value")
                        if val is None or not isinstance(val, (int, float)):
                            continue
                        is_cpu = ("cpu" in par or "intelcpu" in par or "amdcpu" in par or "cpu" in nm)
                        is_gpu = ("gpu" in par or "gpu" in nm or "radeon" in par or "geforce" in par or "amdgpu" in par or "nvidiagpu" in par)
                        if st == "temperature" and 1 <= val <= 125:
                            if is_cpu and ("package" in nm or "tctl" in nm or "tdie" in nm or "cpu_temp" not in res):
                                res["cpu_temp"] = int(round(val))
                            elif is_gpu and ("core" in nm or "gpu_temp" not in res):
                                res["gpu_temp"] = int(round(val))
                        elif st == "fan" and 0 <= val <= 15000:
                            if is_gpu and "gpu_fan_rpm" not in res:
                                res["gpu_fan_rpm"] = int(round(val))
                            elif (not is_gpu) and ("cpu" in nm or "fan #1" in nm or "fan 1" in nm or "cpu_fan_rpm" not in res):
                                if "cpu" in nm or "cpu_fan_rpm" not in res:
                                    res["cpu_fan_rpm"] = int(round(val))
                        elif st == "control" and 0 <= val <= 100:
                            pv = int(round(val))
                            if is_gpu and "gpu_fan_pct" not in res:
                                res["gpu_fan_pct"] = pv
                            elif (not is_gpu) and ("cpu" in nm or "fan #1" in nm or "fan 1" in nm or "cpu_fan_pct" not in res):
                                if "cpu" in nm or "cpu_fan_pct" not in res:
                                    res["cpu_fan_pct"] = pv
                        elif st == "load" and is_gpu and "core" in nm:
                            res["gpu_pct"] = int(round(max(0.0, min(100.0, val))))
                        elif st == "smalldata" and is_gpu and "memory used" in nm:
                            res["vram_used_gb"] = val / 1024.0
                        elif st == "smalldata" and is_gpu and "memory total" in nm:
                            res["vram_total_gb"] = val / 1024.0
                except Exception:
                    pass
        elif need_cpu_temp and self._acpi_ok is not False:
            ps = (
                "$o = @{}; "
                "try { $t = (Get-CimInstance -Namespace root/wmi -ClassName MSAcpi_ThermalZoneTemperature "
                "-ErrorAction Stop | Select-Object -First 1).CurrentTemperature; "
                "if ($t) { $o['t'] = [math]::Round(($t/10.0)-273.15) } } catch {}; "
                "try { $f = (Get-CimInstance -ClassName Win32_Fan -ErrorAction Stop | "
                "Where-Object { $_.DesiredSpeed -gt 0 } | Select-Object -First 1).DesiredSpeed; "
                "if ($f) { $o['f'] = [int]$f } } catch {}; "
                "$o | ConvertTo-Json -Compress"
            )
            out = self._run_ps(ps, timeout=2.0)
            got_any = False
            if out:
                try:
                    j = json.loads(out)
                    if isinstance(j, dict):
                        tc = j.get("t")
                        if isinstance(tc, (int, float)) and 10 <= tc <= 120:
                            res["cpu_temp"] = int(round(tc))
                            got_any = True
                        fr = j.get("f")
                        if isinstance(fr, (int, float)) and 1 <= fr <= 15000:
                            res["cpu_fan_rpm"] = int(round(fr))
                            got_any = True
                except Exception:
                    pass
            self._acpi_ok = True if got_any else False

        self._wmi_cache = res
        return res

    def _merge(self, dst, src, overwrite_keys=()):
        for k, v in (src or {}).items():
            if v is None:
                continue
            if k == "gpu_name" and dst.get("gpu_name") not in (None, "", "GPU"):
                continue
            if dst.get(k) is None or k in overwrite_keys:
                dst[k] = v

    def _poll_once(self):
        self._load_static_specs()
        data = dict(
            cpu_name=self.specs["cpu_name"],
            gpu_name=self.specs["gpu_name"],
            ram_name=self.specs["ram_name"],
            cpu_pct=None,
            cpu_temp=None,
            cpu_fan_pct=None,
            cpu_fan_rpm=None,
            gpu_pct=None,
            gpu_temp=None,
            vram_used_gb=None,
            vram_total_gb=self.specs.get("vram_total_gb"),
            gpu_fan_pct=None,
            gpu_fan_rpm=None,
            ram_used_gb=0.0,
            ram_total_gb=self.specs.get("ram_total_gb") or 0.0,
            ram_pct=0,
        )

        if IS_WIN:
            data["cpu_pct"] = self._win_cpu_pct()
            ru, rt, rp = self._win_ram()
            data["ram_used_gb"], data["ram_total_gb"], data["ram_pct"] = ru, rt, rp

            if self._nvml:
                nv = self._nvml.read()
                self._merge(data, nv, overwrite_keys=("gpu_name", "gpu_pct", "gpu_temp", "vram_used_gb", "vram_total_gb", "gpu_fan_pct", "gpu_fan_rpm"))
                if self._nvml.lib and (data["gpu_pct"] is None or data["gpu_temp"] is None):
                    if self._nvsmi is None:
                        self._nvsmi = _NvidiaSmiReader()
                        self._nvsmi.start()

            if self._nvsmi:
                self._merge(data, self._nvsmi.read())

            if self._adl:
                self._merge(data, self._adl.read())

            if self._pdh and (data["gpu_pct"] is None or data["vram_used_gb"] is None or data["vram_total_gb"] is None):
                self._merge(data, self._pdh.read())

            hw = _read_hwinfo_shm()
            self._merge(data, hw, overwrite_keys=("cpu_temp", "cpu_fan_rpm", "cpu_fan_pct", "gpu_fan_rpm", "gpu_fan_pct"))
            if data["cpu_temp"] is None or data["cpu_fan_rpm"] is None or data["gpu_pct"] is None or data["gpu_temp"] is None:
                fb = self._poll_lhm_or_acpi(data["cpu_temp"] is None, data["gpu_pct"] is None or data["gpu_temp"] is None)
                self._merge(data, fb)
        else:
            data["cpu_pct"] = self._linux_cpu_pct()
            ru, rt, rp = self._linux_ram()
            data["ram_used_gb"], data["ram_total_gb"], data["ram_pct"] = ru, rt, rp

        return data

    def _loop(self):
        if IS_WIN:
            self._win_cpu_pct()
        else:
            self._linux_cpu_pct()
        self._load_static_specs()
        if self._stop.wait(0.25):
            return
        while not self._stop.is_set():
            try:
                snap = self._poll_once()
                self.updated.emit(snap)
            except Exception:
                pass
            if self._stop.wait(1.0):
                break


class GameOverlayWidget(QWidget):
    """Minimal, modern frosted-glass hardware telemetry HUD — freely draggable, screenshot-safe, crisp rounded corners."""

    moved = Signal(int, int)

    STYLE_SIZES = {
        "card": (448, 168),
        "bar":  (780, 60),
        "mini": (376, 118),
    }

    def __init__(self, theme, include_in_capture=True, style="card", clickthrough=False):
        flags = (Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool |
                 Qt.WindowDoesNotAcceptFocus)
        super().__init__(None, flags)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setLayoutDirection(Qt.LeftToRight)

        self._t = dict(theme)
        self._include_capture = bool(include_in_capture)
        self._clickthrough = bool(clickthrough)
        self._drag_off = None
        self._style = style if style in self.STYLE_SIZES else "card"
        w, h = self.STYLE_SIZES[self._style]
        self.setFixedSize(w, h)
        self._apply_qt_input_mode()

        self._rec_active = False
        self._elapsed = "00:00:00"
        self._spec_pill = "1080p · 60 FPS"
        self._pulse = 0.0
        self._data = dict(
            cpu_name="Detecting CPU…",
            gpu_name="Detecting GPU…",
            ram_name="Detecting RAM…",
            cpu_pct=None,
            cpu_temp=None,
            cpu_fan_pct=None,
            cpu_fan_rpm=None,
            gpu_pct=None,
            gpu_temp=None,
            vram_used_gb=None,
            vram_total_gb=None,
            gpu_fan_pct=None,
            gpu_fan_rpm=None,
            ram_used_gb=0.0,
            ram_total_gb=0.0,
            ram_pct=0,
        )
        self._pulse_timer = QTimer(self, interval=60, timeout=self._tick_pulse)

    def _apply_qt_input_mode(self):
        self.setAttribute(Qt.WA_TransparentForMouseEvents, self._clickthrough)
        self.setCursor(Qt.ArrowCursor if self._clickthrough else Qt.OpenHandCursor)

    def _tick_pulse(self):
        self._pulse = (self._pulse + 0.14) % (math.tau)
        self.update()

    def _corner_radius(self):
        if _is_win11():
            # Match native Windows 11 DWMWCP_ROUND (8px) pixel-for-pixel -> zero hollow overhang
            return 8.0
        return 18.0 if self._style == "bar" else (14.0 if self._style == "mini" else 16.0)

    def _apply_win_backdrop(self):
        if IS_WIN and self.isVisible():
            # In preview mode (not recording), ALWAYS keep HUD visible to screenshots!
            allow_cap = True if not self._rec_active else self._include_capture
            _enable_win_acrylic_blur(
                int(self.winId()), self.width(), self.height(),
                dark=self._t["dark"], tint_hex=self._t["accent"],
                radius=int(self._corner_radius()),
                include_in_capture=allow_cap,
                clickthrough=self._clickthrough,
            )

    def showEvent(self, e):
        super().showEvent(e)
        self._apply_win_backdrop()
        if not self._pulse_timer.isActive():
            self._pulse_timer.start()

    def hideEvent(self, e):
        self._pulse_timer.stop()
        super().hideEvent(e)

    def mousePressEvent(self, e):
        if not self._clickthrough and e.button() == Qt.LeftButton:
            self._drag_off = e.globalPosition().toPoint() - self.frameGeometry().topLeft()
            self.setCursor(Qt.ClosedHandCursor)
            e.accept()
            return
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self._drag_off is not None and (e.buttons() & Qt.LeftButton):
            self.move(e.globalPosition().toPoint() - self._drag_off)
            e.accept()
            return
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        if self._drag_off is not None and e.button() == Qt.LeftButton:
            self._drag_off = None
            self.setCursor(Qt.ArrowCursor if self._clickthrough else Qt.OpenHandCursor)
            self.moved.emit(self.x(), self.y())
            e.accept()
            return
        super().mouseReleaseEvent(e)

    def set_theme(self, theme):
        self._t = dict(theme)
        self._apply_win_backdrop()
        self.update()

    def set_style(self, style):
        if style in self.STYLE_SIZES and style != self._style:
            self._style = style
            w, h = self.STYLE_SIZES[style]
            self.setFixedSize(w, h)
            self._apply_win_backdrop()
            self.update()

    def set_capture_included(self, include):
        self._include_capture = bool(include)
        self._apply_win_backdrop()

    def set_clickthrough(self, lock):
        self._clickthrough = bool(lock)
        self._drag_off = None
        self._apply_qt_input_mode()
        self._apply_win_backdrop()

    def set_recording_state(self, active, elapsed="00:00:00", spec_pill="1080p · 60 FPS"):
        changed = (bool(active) != self._rec_active)
        self._rec_active = bool(active)
        self._elapsed = elapsed
        self._spec_pill = spec_pill
        if changed:
            self._apply_win_backdrop()
        self.update()

    def update_metrics(self, data):
        if isinstance(data, dict):
            self._data.update(data)
            self.update()

    def reposition(self, screen_rect, pos_key="tl", margin=18):
        if pos_key == "tc":
            x = screen_rect.left() + (screen_rect.width() - self.width()) // 2
            y = screen_rect.top() + margin
        else:
            x = screen_rect.left() + margin
            y = screen_rect.top() + margin
            if pos_key in ("tr", "br"):
                x = screen_rect.right() - self.width() - margin
            if pos_key in ("bl", "br"):
                y = screen_rect.bottom() - self.height() - margin
        self.move(int(x), int(y))

    def _temp_color(self, temp_c, default_col):
        if temp_c is None:
            return QColor(self._t["muted"])
        if temp_c >= 83:
            return QColor("#ff4d6d")
        if temp_c >= 70:
            return QColor("#fbbf24" if self._t["dark"] else "#d97706")
        return default_col

    def _fmt_fan(self, rpm, pct, short=False):
        if rpm is not None and pct is not None:
            return f"{pct}% · {rpm} RPM" if short else f"FAN {pct}% · {rpm} RPM"
        if rpm is not None:
            return f"{rpm} RPM" if short else f"FAN {rpm} RPM"
        if pct is not None:
            return f"{pct}%" if short else f"FAN {pct}%"
        return "FAN —"

    def _paint_glass_shell(self, p, r, rad):
        t = self._t
        dark = t["dark"]
        acc = QColor(t["accent"])
        acc2 = QColor(t["accent2"])

        clip = QPainterPath()
        clip.addRoundedRect(r, rad, rad)
        p.setClipPath(clip)

        bg_grad = QLinearGradient(r.topLeft(), r.bottomRight())
        if dark:
            alpha_a = 188 if _is_win11() else 208
            alpha_b = 176 if _is_win11() else 196
            c0 = QColor(int(16 * 0.86 + acc.red() * 0.14),
                        int(12 * 0.86 + acc.green() * 0.14),
                        int(28 * 0.86 + acc.blue() * 0.14), alpha_a)
            c1 = QColor(11, 9, 20, alpha_b)
        else:
            alpha_a = 204 if _is_win11() else 222
            alpha_b = 192 if _is_win11() else 210
            c0 = QColor(252, 250, 255, alpha_a)
            c1 = QColor(int(242 * 0.92 + acc.red() * 0.08),
                        int(238 * 0.92 + acc.green() * 0.08),
                        int(252 * 0.92 + acc.blue() * 0.08), alpha_b)
        bg_grad.setColorAt(0.0, c0)
        bg_grad.setColorAt(1.0, c1)
        p.fillRect(r, bg_grad)

        # Authentic frosted-glass micro-grain texture (especially crisp on Windows 10)
        p.drawTiledPixmap(r, _get_frost_tile(dark))

        sheen = QLinearGradient(r.topLeft(), QPointF(r.left() + r.width() * 0.55, r.top() + r.height() * 0.72))
        sheen.setColorAt(0.0, QColor(255, 255, 255, 24 if dark else 85))
        sheen.setColorAt(0.42, QColor(255, 255, 255, 7 if dark else 26))
        sheen.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.fillRect(r, sheen)

        amb = QRadialGradient(r.left() + 56, r.top() + 18, 180)
        g_acc = QColor(acc)
        g_acc.setAlpha(44 if dark else 24)
        amb.setColorAt(0.0, g_acc)
        amb.setColorAt(1.0, QColor(acc.red(), acc.green(), acc.blue(), 0))
        p.fillRect(r, amb)

        top_line = QLinearGradient(r.left() + 26, r.top(), r.right() - 26, r.top())
        top_line.setColorAt(0.0, QColor(acc.red(), acc.green(), acc.blue(), 0))
        top_line.setColorAt(0.5, QColor(acc2.red(), acc2.green(), acc2.blue(), 195 if dark else 160))
        top_line.setColorAt(1.0, QColor(acc.red(), acc.green(), acc.blue(), 0))
        p.setPen(QPen(QBrush(top_line), 1.5))
        p.drawLine(QPointF(r.left() + 26, r.top() + 1.0), QPointF(r.right() - 26, r.top() + 1.0))

    def _draw_tag(self, p, rect, tag, col, dark, font):
        tag_bg = QColor(col)
        tag_bg.setAlpha(46 if dark else 34)
        tag_bd = QColor(col)
        tag_bd.setAlpha(130 if dark else 110)
        p.setPen(QPen(tag_bd, 0.9))
        p.setBrush(tag_bg)
        p.drawRoundedRect(rect, 4.5, 4.5)
        p.setFont(font)
        p.setPen(col.lighter(135) if dark else col.darker(118))
        p.drawText(rect, Qt.AlignCenter, tag)

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        # Flush to widget rect on Win11 Acrylic (zero gap), 0.5px clean anti-alias inset on Win10
        inset = 0.0 if _is_win11() else 0.5
        r = QRectF(self.rect()).adjusted(inset, inset, -inset, -inset)
        rad = self._corner_radius()
        self._paint_glass_shell(p, r, rad)

        if self._style == "bar":
            self._paint_bar(p, r)
        elif self._style == "mini":
            self._paint_mini(p, r)
        else:
            self._paint_card(p, r)

        p.setClipping(False)
        br = r.adjusted(0.6, 0.6, -0.6, -0.6)
        p.setPen(QPen(QColor(255, 255, 255, 56 if self._t["dark"] else 195), 1.15))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(br, max(0.0, rad - 0.5), max(0.0, rad - 0.5))

    def _paint_card(self, p, r):
        t = self._t
        dark = t["dark"]
        acc = QColor(t["accent"])
        acc2 = QColor(t["accent2"])
        txt = QColor("#f7f4ff" if dark else "#171126")
        sub = QColor("#b8b0d6" if dark else "#564c73")
        muted = QColor("#8e85b0" if dark else "#756a94")
        ff = active_font_family("en")
        pad_x = 14.0
        hdr_y = 9.0
        hdr_h = 20.0

        pulse_a = 0.55 + 0.45 * math.sin(self._pulse)
        dot_col = QColor("#ff3b5c") if self._rec_active else QColor(acc2)
        glow_c = QColor(dot_col)
        glow_c.setAlpha(int(120 * pulse_a))
        p.setPen(Qt.NoPen)
        p.setBrush(glow_c)
        p.drawEllipse(QPointF(pad_x + 5.0, hdr_y + hdr_h * 0.5), 6.2, 6.2)
        p.setBrush(dot_col)
        p.drawEllipse(QPointF(pad_x + 5.0, hdr_y + hdr_h * 0.5), 3.3, 3.3)

        f_hdr = QFont(ff, 9)
        f_hdr.setWeight(QFont.Bold)
        p.setFont(f_hdr)
        p.setPen(txt)
        hdr_txt = f"REC  {self._elapsed}" if self._rec_active else "SYREX HUD"
        p.drawText(QRectF(pad_x + 15.0, hdr_y, 200.0, hdr_h), Qt.AlignLeft | Qt.AlignVCenter, hdr_txt)

        f_pill = QFont(ff, 8)
        f_pill.setWeight(QFont.DemiBold)
        p.setFont(f_pill)
        pill_w = p.fontMetrics().horizontalAdvance(self._spec_pill) + 16.0
        pill_r = QRectF(r.right() - pad_x - pill_w, hdr_y + 1.0, pill_w, hdr_h - 2.0)
        p.setPen(QPen(QColor(255, 255, 255, 34 if dark else 110), 0.9))
        p.setBrush(QColor(255, 255, 255, 16 if dark else 95))
        p.drawRoundedRect(pill_r, 6.5, 6.5)
        p.setPen(sub)
        p.drawText(pill_r, Qt.AlignCenter, self._spec_pill)

        div_y = 35.0
        p.setPen(QPen(QColor(255, 255, 255, 24 if dark else 48), 0.8))
        p.drawLine(QPointF(pad_x, div_y), QPointF(r.right() - pad_x, div_y))

        d = self._data
        vu, vt = d.get("vram_used_gb"), d.get("vram_total_gb")
        if vu is not None and vt is not None and vt > 0:
            vram_txt = f"VRAM {vu:.1f} / {vt:.1f} GB"
        elif vt is not None and vt > 0:
            vram_txt = f"VRAM — / {vt:.0f} GB"
        else:
            vram_txt = "VRAM —"
        gpu_sub = f"{vram_txt}  ·  {self._fmt_fan(d.get('gpu_fan_rpm'), d.get('gpu_fan_pct'))}"
        cpu_sub = self._fmt_fan(d.get("cpu_fan_rpm"), d.get("cpu_fan_pct"))
        ru, rt = d.get("ram_used_gb") or 0.0, d.get("ram_total_gb") or 0.0
        ram_sub = f"{ru:.1f} / {rt:.1f} GB" if rt > 0 else "—"

        rows = [
            ("GPU", d.get("gpu_name") or "GPU", d.get("gpu_pct"), d.get("gpu_temp"), gpu_sub, acc2),
            ("CPU", d.get("cpu_name") or "CPU", d.get("cpu_pct"), d.get("cpu_temp"), cpu_sub, acc),
            ("RAM", d.get("ram_name") or "RAM", d.get("ram_pct"), None, ram_sub, QColor("#38bdf8" if dark else "#0284c7")),
        ]

        f_tag = QFont(ff, 7); f_tag.setWeight(QFont.Bold)
        f_name = QFont(ff, 9); f_name.setWeight(QFont.DemiBold)
        f_val = QFont(ff, 9); f_val.setWeight(QFont.Bold)
        f_sub = QFont(ff, 8); f_sub.setWeight(QFont.Medium)

        row_h = 41.0
        y0 = 40.5
        content_w = r.width() - pad_x * 2.0

        for idx, (tag, full_name, pct, temp_c, sub_text, row_col) in enumerate(rows):
            ry = y0 + idx * row_h
            if idx > 0:
                p.setPen(QPen(QColor(255, 255, 255, 14 if dark else 26), 0.7))
                p.drawLine(QPointF(pad_x, ry - 2.5), QPointF(r.right() - pad_x, ry - 2.5))

            self._draw_tag(p, QRectF(pad_x, ry + 2.0, 34.0, 16.0), tag, row_col, dark, f_tag)

            p.setFont(f_val)
            pct_str = f"{pct}%" if pct is not None else "—%"
            temp_str = f"{temp_c}°C" if temp_c is not None else ("—°C" if tag != "RAM" else "")
            temp_w = 40.0 if tag != "RAM" else 0.0
            pct_w = 38.0
            metrics_w = pct_w + (temp_w + 4.0 if temp_w > 0 else 0.0)

            p.setPen(txt)
            p.drawText(QRectF(r.right() - pad_x - metrics_w, ry + 1.0, pct_w, 18.0), Qt.AlignRight | Qt.AlignVCenter, pct_str)
            if temp_w > 0:
                p.setPen(self._temp_color(temp_c, acc2 if dark else txt))
                p.drawText(QRectF(r.right() - pad_x - temp_w, ry + 1.0, temp_w, 18.0), Qt.AlignRight | Qt.AlignVCenter, temp_str)

            p.setFont(f_name)
            name_x = pad_x + 41.0
            name_w = max(80.0, content_w - 41.0 - metrics_w - 8.0)
            elided_name = p.fontMetrics().elidedText(str(full_name), Qt.ElideRight, int(name_w))
            p.setPen(txt)
            p.drawText(QRectF(name_x, ry + 1.0, name_w, 18.0), Qt.AlignLeft | Qt.AlignVCenter, elided_name)

            bar_y = ry + 27.5
            bar_w = 122.0
            bar_h = 3.6
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 255, 255, 24 if dark else 34))
            p.drawRoundedRect(QRectF(pad_x, bar_y, bar_w, bar_h), 1.8, 1.8)
            frac = max(0.0, min(1.0, (pct or 0) / 100.0))
            if frac > 0.01:
                fill_r = QRectF(pad_x, bar_y, max(4.0, bar_w * frac), bar_h)
                fg = QLinearGradient(fill_r.topLeft(), fill_r.topRight())
                fg.setColorAt(0.0, row_col)
                fg.setColorAt(1.0, row_col.lighter(135) if dark else row_col.darker(108))
                p.setBrush(fg)
                p.drawRoundedRect(fill_r, 1.8, 1.8)

            p.setFont(f_sub)
            p.setPen(sub if "—" not in sub_text or "VRAM" in sub_text else muted)
            p.drawText(QRectF(pad_x + bar_w + 10.0, ry + 20.5, content_w - bar_w - 10.0, 15.0),
                       Qt.AlignRight | Qt.AlignVCenter, sub_text)

    def _paint_bar(self, p, r):
        """Sleek Top-Center Horizontal Strip HUD: REC | GPU | CPU | RAM in one frosted glass pill."""
        t = self._t
        dark = t["dark"]
        acc = QColor(t["accent"])
        acc2 = QColor(t["accent2"])
        txt = QColor("#f7f4ff" if dark else "#171126")
        sub = QColor("#c0b8dc" if dark else "#564c73")
        ff = active_font_family("en")
        d = self._data

        f_hdr = QFont(ff, 8); f_hdr.setWeight(QFont.Bold)
        f_tag = QFont(ff, 7); f_tag.setWeight(QFont.Bold)
        f_name = QFont(ff, 8); f_name.setWeight(QFont.DemiBold)
        f_stat = QFont(ff, 8); f_stat.setWeight(QFont.Bold)
        f_sub = QFont(ff, 7); f_sub.setWeight(QFont.Medium)

        x = r.left() + 12.0
        pulse_a = 0.55 + 0.45 * math.sin(self._pulse)
        dot_col = QColor("#ff3b5c") if self._rec_active else QColor(acc2)
        glow_c = QColor(dot_col); glow_c.setAlpha(int(120 * pulse_a))
        p.setPen(Qt.NoPen)
        p.setBrush(glow_c)
        p.drawEllipse(QPointF(x + 6.0, r.top() + 19.0), 5.6, 5.6)
        p.setBrush(dot_col)
        p.drawEllipse(QPointF(x + 6.0, r.top() + 19.0), 3.0, 3.0)

        p.setFont(f_hdr)
        p.setPen(txt)
        p.drawText(QRectF(x + 15.0, r.top() + 10.0, 86.0, 18.0), Qt.AlignLeft | Qt.AlignVCenter,
                   self._elapsed if self._rec_active else "SYREX HUD")
        p.setFont(f_sub)
        p.setPen(sub)
        p.drawText(QRectF(x + 15.0, r.top() + 31.0, 86.0, 16.0), Qt.AlignLeft | Qt.AlignVCenter, self._spec_pill)
        x += 104.0

        vu, vt = d.get("vram_used_gb"), d.get("vram_total_gb")
        vram_s = f"{vu:.1f}/{vt:.0f}G" if (vu is not None and vt) else (f"—/{vt:.0f}G" if vt else "VRAM —")
        gpu_fan = self._fmt_fan(d.get("gpu_fan_rpm"), d.get("gpu_fan_pct"), short=True)
        gpu_fan_s = f"FAN {gpu_fan}" if not gpu_fan.startswith("FAN") else gpu_fan
        cpu_fan = self._fmt_fan(d.get("cpu_fan_rpm"), d.get("cpu_fan_pct"), short=True)
        cpu_fan_s = f"FAN {cpu_fan}" if not cpu_fan.startswith("FAN") else cpu_fan
        ru, rt = d.get("ram_used_gb") or 0.0, d.get("ram_total_gb") or 0.0
        ram_s = f"{ru:.1f}/{rt:.0f} GB" if rt > 0 else "—"

        blocks = [
            (276.0, "GPU", d.get("gpu_name") or "GPU", d.get("gpu_pct"), d.get("gpu_temp"),
             f"{vram_s} · {gpu_fan_s}", acc2),
            (218.0, "CPU", d.get("cpu_name") or "CPU", d.get("cpu_pct"), d.get("cpu_temp"),
             cpu_fan_s, acc),
            (152.0, "RAM", d.get("ram_name") or "RAM", d.get("ram_pct"), None,
             ram_s, QColor("#38bdf8" if dark else "#0284c7")),
        ]

        for bw, tag, full_name, pct, temp_c, extra, col in blocks:
            p.setPen(QPen(QColor(255, 255, 255, 26 if dark else 52), 0.9))
            p.drawLine(QPointF(x - 6.0, r.top() + 11.0), QPointF(x - 6.0, r.bottom() - 11.0))

            self._draw_tag(p, QRectF(x, r.top() + 11.0, 30.0, 15.0), tag, col, dark, f_tag)
            p.setFont(f_name)
            p.setPen(txt)
            nm_w = bw - 38.0
            el_nm = p.fontMetrics().elidedText(str(full_name), Qt.ElideRight, int(nm_w))
            p.drawText(QRectF(x + 35.0, r.top() + 10.0, nm_w, 17.0), Qt.AlignLeft | Qt.AlignVCenter, el_nm)

            bx = x
            p.setFont(f_stat)
            pct_s = f"{pct}%" if pct is not None else "—%"
            p.setPen(txt)
            pw = p.fontMetrics().horizontalAdvance(pct_s) + 4.0
            p.drawText(QRectF(bx, r.top() + 31.0, pw, 17.0), Qt.AlignLeft | Qt.AlignVCenter, pct_s)
            bx += pw + 4.0

            if tag != "RAM":
                ts = f"{temp_c}°C" if temp_c is not None else "—°C"
                p.setPen(self._temp_color(temp_c, col if dark else txt))
                tw = p.fontMetrics().horizontalAdvance(ts) + 4.0
                p.drawText(QRectF(bx, r.top() + 31.0, tw, 17.0), Qt.AlignLeft | Qt.AlignVCenter, ts)
                bx += tw + 5.0

            p.setFont(f_sub)
            p.setPen(sub)
            rem_w = max(20.0, (x + bw - 4.0) - bx)
            el_ex = p.fontMetrics().elidedText(extra, Qt.ElideRight, int(rem_w))
            p.drawText(QRectF(bx, r.top() + 31.5, rem_w, 16.0), Qt.AlignRight | Qt.AlignVCenter, el_ex)

            x += bw + 6.0

    def _paint_mini(self, p, r):
        """Compact Minimal Card HUD: tiny footprint with full hardware names + inline metrics."""
        t = self._t
        dark = t["dark"]
        acc = QColor(t["accent"])
        acc2 = QColor(t["accent2"])
        txt = QColor("#f7f4ff" if dark else "#171126")
        sub = QColor("#b8b0d6" if dark else "#564c73")
        ff = active_font_family("en")
        d = self._data
        pad_x = 12.0

        pulse_a = 0.55 + 0.45 * math.sin(self._pulse)
        dot_col = QColor("#ff3b5c") if self._rec_active else QColor(acc2)
        p.setPen(Qt.NoPen)
        gc = QColor(dot_col); gc.setAlpha(int(115 * pulse_a))
        p.setBrush(gc); p.drawEllipse(QPointF(pad_x + 4.5, 16.0), 5.2, 5.2)
        p.setBrush(dot_col); p.drawEllipse(QPointF(pad_x + 4.5, 16.0), 2.8, 2.8)

        f_hdr = QFont(ff, 8); f_hdr.setWeight(QFont.Bold)
        f_tag = QFont(ff, 6); f_tag.setWeight(QFont.Bold)
        f_nm = QFont(ff, 8); f_nm.setWeight(QFont.DemiBold)
        f_val = QFont(ff, 8); f_val.setWeight(QFont.Bold)
        f_sub = QFont(ff, 7); f_sub.setWeight(QFont.Medium)

        p.setFont(f_hdr); p.setPen(txt)
        p.drawText(QRectF(pad_x + 13.0, 8.0, 150.0, 16.0), Qt.AlignLeft | Qt.AlignVCenter,
                   f"REC {self._elapsed}" if self._rec_active else "SYREX HUD")
        p.setFont(f_sub); p.setPen(sub)
        p.drawText(QRectF(r.right() - pad_x - 110.0, 8.0, 110.0, 16.0), Qt.AlignRight | Qt.AlignVCenter, self._spec_pill)

        p.setPen(QPen(QColor(255, 255, 255, 22 if dark else 44), 0.7))
        p.drawLine(QPointF(pad_x, 27.5), QPointF(r.right() - pad_x, 27.5))

        vu, vt = d.get("vram_used_gb"), d.get("vram_total_gb")
        vram_s = f"{vu:.1f}/{vt:.0f}G" if (vu is not None and vt) else "—"
        ru, rt = d.get("ram_used_gb") or 0.0, d.get("ram_total_gb") or 0.0
        ram_s = f"{ru:.1f}/{rt:.0f}G" if rt > 0 else "—"
        gpu_fan = self._fmt_fan(d.get("gpu_fan_rpm"), d.get("gpu_fan_pct"), short=True)
        gpu_fan_s = f"FAN {gpu_fan}" if not gpu_fan.startswith("FAN") else gpu_fan
        cpu_fan = self._fmt_fan(d.get("cpu_fan_rpm"), d.get("cpu_fan_pct"), short=True)
        cpu_fan_s = f"FAN {cpu_fan}" if not cpu_fan.startswith("FAN") else cpu_fan

        rows = [
            ("GPU", d.get("gpu_name") or "GPU", d.get("gpu_pct"), d.get("gpu_temp"), f"VRAM {vram_s} · {gpu_fan_s}", acc2),
            ("CPU", d.get("cpu_name") or "CPU", d.get("cpu_pct"), d.get("cpu_temp"), cpu_fan_s, acc),
            ("RAM", d.get("ram_name") or "RAM", d.get("ram_pct"), None, ram_s, QColor("#38bdf8" if dark else "#0284c7")),
        ]

        y0 = 32.0
        row_h = 27.5
        cw = r.width() - pad_x * 2.0
        for idx, (tag, full_name, pct, temp_c, extra, col) in enumerate(rows):
            ry = y0 + idx * row_h
            self._draw_tag(p, QRectF(pad_x, ry + 1.0, 28.0, 13.5), tag, col, dark, f_tag)
            p.setFont(f_val)
            pct_s = f"{pct}%" if pct is not None else "—%"
            t_s = f"{temp_c}°C" if temp_c is not None else ("—°C" if tag != "RAM" else "")
            mw = 68.0 if tag != "RAM" else 34.0
            p.setPen(txt)
            p.drawText(QRectF(r.right() - pad_x - mw, ry, 32.0, 15.0), Qt.AlignRight | Qt.AlignVCenter, pct_s)
            if tag != "RAM":
                p.setPen(self._temp_color(temp_c, acc2 if dark else txt))
                p.drawText(QRectF(r.right() - pad_x - 34.0, ry, 34.0, 15.0), Qt.AlignRight | Qt.AlignVCenter, t_s)

            p.setFont(f_nm); p.setPen(txt)
            nw = max(60.0, cw - 33.0 - mw - 6.0)
            p.drawText(QRectF(pad_x + 33.0, ry, nw, 15.0), Qt.AlignLeft | Qt.AlignVCenter,
                       p.fontMetrics().elidedText(str(full_name), Qt.ElideRight, int(nw)))

            p.setFont(f_sub); p.setPen(sub)
            p.drawText(QRectF(pad_x + 33.0, ry + 13.5, cw - 33.0, 12.5), Qt.AlignRight | Qt.AlignVCenter, extra)


class RegionIndicator(QWidget):
    """Semi-transparent, click-through crop outline shown during region recordings."""
    def __init__(self, rect, accent):
        flags = (Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool |
                 Qt.WindowTransparentForInput | Qt.WindowDoesNotAcceptFocus)
        super().__init__(None, flags)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.accent = QColor(accent)
        self.setGeometry(rect)
        if IS_WIN:
            try:
                hwnd = c_void_p(int(self.winId()))
                ctypes.windll.user32.SetWindowDisplayAffinity(hwnd, 0x11)
            except Exception:
                pass

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        edge = QColor(self.accent)
        edge.setAlpha(145)
        pen = QPen(edge, 2)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawRect(self.rect().adjusted(1, 1, -2, -2))


class RegionOverlay(QWidget):
    """Full-screen overlay for dragging a custom recording region with the mouse."""
    done = Signal(object)

    def __init__(self, screen, accent, hint_text="Drag with mouse to select region   ·   Esc = Cancel"):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setCursor(Qt.CrossCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.sc = screen
        self.accent = QColor(accent)
        self.hint_text = hint_text
        self.setGeometry(screen.geometry())
        self.p0 = self.p1 = None

    def sel(self):
        return QRect(self.p0, self.p1).normalized() if self.p0 and self.p1 else None

    def paintEvent(self, e):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(0, 0, 0, 125))
        r = self.sel()
        dpr = self.sc.devicePixelRatio()
        if r:
            p.setCompositionMode(QPainter.CompositionMode_Source)
            p.fillRect(r, QColor(0, 0, 0, 2))
            p.setCompositionMode(QPainter.CompositionMode_SourceOver)
            edge = QColor(self.accent)
            edge.setAlpha(110)
            p.setPen(QPen(edge, 2))
            p.setBrush(Qt.NoBrush)
            p.drawRect(r)
            p.setPen(QColor("#ffffff"))
            p.drawText(r.left() + 6, max(16, r.top() - 8),
                       f"{int(r.width() * dpr) // 2 * 2} × {int(r.height() * dpr) // 2 * 2}")
        else:
            p.setPen(QColor("#ffffff"))
            f = p.font()
            f.setPointSize(16)
            p.setFont(f)
            p.drawText(self.rect(), Qt.AlignCenter, self.hint_text)

    def mousePressEvent(self, e):
        self.p0 = self.p1 = e.position().toPoint()
        self.update()

    def mouseMoveEvent(self, e):
        if self.p0:
            self.p1 = e.position().toPoint()
            self.update()

    def mouseReleaseEvent(self, e):
        r = self.sel()
        if not r or r.width() < 40 or r.height() < 40:
            self.p0 = self.p1 = None
            self.update()
            return
        d = self.sc.devicePixelRatio()
        x, y = int(r.left() * d), int(r.top() * d)
        w, h = int(r.width() * d) // 2 * 2, int(r.height() * d) // 2 * 2
        self.done.emit((x, y, w, h))

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.done.emit(None)


def main():
    if IS_WIN:
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            pass
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Syrex.Rec.App.1")
        except Exception:
            pass
    app = QApplication(sys.argv)
    font_count = load_app_fonts()
    icon = make_icon()
    app.setWindowIcon(icon)
    w = Main()
    w.log(f"UI font registration: {font_count}/{len(BUNDLED_FONTS)} · family={APP_FONT_FAMILY} · lang={w.lang}")
    w.setWindowIcon(icon)
    w.show()
    w.apply_theme()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()

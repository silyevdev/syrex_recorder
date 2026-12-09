<p align="center">
  <img src="logo.png" alt="SYREX REC Logo" width="110" />
</p>

<h1 align="center">🎬 SYREX REC</h1>

<p align="center">
  A modern, lightweight, GPU-accelerated <b>Windows Screen &amp; Game Recorder</b> built with <b>PySide6</b> and <b>FFmpeg</b> — featuring a frameless Neon UI, full <b>English / Persian (RTL)</b> support with bundled <b>Peyda</b> typography, and a real-time frosted-glass <b>Game Performance HUD</b>.
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Version-1.1.0-8B5CF6?style=for-the-badge" alt="Version 1.1.0" />
  <img src="https://img.shields.io/badge/Platform-Windows%2010%20%2F%2011-0078D6?style=for-the-badge&logo=windows&logoColor=white" alt="Windows" />
  <img src="https://img.shields.io/badge/Python-3.10%2B-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python" />
  <img src="https://img.shields.io/badge/UI-PySide6%20(Qt6)-41CD52?style=for-the-badge&logo=qt&logoColor=white" alt="PySide6" />
  <img src="https://img.shields.io/badge/Engine-FFmpeg-007808?style=for-the-badge&logo=ffmpeg&logoColor=white" alt="FFmpeg" />
</p>

---

## 📸 Screenshots

<p align="center">
  <img src="screenshots/photo_1_2026-12-09_13-29-18.jpg" alt="SYREX REC Screenshot 1" width="48%" />
  &nbsp;
  <img src="screenshots/photo_2_2026-12-09_13-29-18.jpg" alt="SYREX REC Screenshot 2" width="48%" />
</p>

---

## ✨ Features

### 🎥 Video Capture & Recording
- [x] **Multiple Capture Modes** — Full Display (multi-monitor support), Specific Window / Game, and Custom Screen Region with a semi-transparent crop frame
- [x] **Hardware-Accelerated Encoding** — Automatic & manual selection of **NVIDIA NVENC (`h264_nvenc`)**, **AMD AMF (`h264_amf`)**, **Intel Quick Sync (`h264_qsv`)**, plus **CPU (`libx264`)** fallback
- [x] **Flexible Resolution & FPS** — Quick toggles for `480p` / `720p` / `1080p` at `30`, `60`, or `120 FPS`
- [x] **Safe & Compatible Formats** — Export to **MP4** (most compatible) or **MKV** (crash & power-loss safe) with accurate **BT.709** color space
- [x] **Pause / Resume & Countdown** — Segmented recording with automatic final merge, optional pre-record countdown, and mouse cursor visibility toggle
- [x] **Global In-Game Hotkeys** — Customizable Start/Stop shortcut (default `F9`) that works inside fullscreen games without stealing focus, with automatic conflict fallback

### 🎧 Audio Recording
- [x] **System Audio Capture** — Clean desktop audio recording via Windows **WASAPI** loopback
- [x] **Per-App / Game Audio Isolation** — Capture audio from a specific application or game independently
- [x] **Microphone Recording** — Simultaneous mic capture with adjustable audio quality

### 📊 Frosted-Glass Game Performance HUD
- [x] **Real-Time Hardware Telemetry** — Displays **GPU** (usage %, temperature °C, VRAM, fan `%` & `RPM`), **CPU** (usage %, temperature °C, fan `%` & `RPM`), and **RAM** usage live
- [x] **Multi-Backend Sensor Engine** — Native **AMD ADL** (Overdrive6 / OverdriveN / Overdrive5 + MaxRPM), **NVIDIA NVML** (`+ nvidia-smi`), Windows **PDH**, **HWiNFO64 Shared Memory**, **LibreHardwareMonitor / OpenHardwareMonitor WMI**, and **Win32_Fan** fallback
- [x] **Live Game FPS** — Real in-game frame rate (DirectX 9–12, Vulkan, OpenGL) read from Windows present events; needs the app to run **as administrator** (one-click *Restart as admin*), or **RTSS / MSI Afterburner** running
- [x] **Sleek Horizontal Glass Bar** — One clean frosted strip: `REC · FPS · GPU · CPU · RAM`
- [x] **Manual GPU Fan Control** — Tick *Manual GPU fan speed* and drag the slider (`20–100 %`) on **AMD** (ADL Overdrive 5/6, e.g. RX 400/500) and **NVIDIA** (NVML, recent drivers). The fan returns to the driver's automatic curve when you untick it, close the app, or the GPU reaches `85 °C`
- [x] **5 Icon-Based Positions + Free Drag** — Bottom-Left, Top-Left, **Top-Center**, Top-Right, Bottom-Right — plus click-and-drag placement anywhere across monitors
- [x] **Screenshot & Game Friendly** — Toggle visibility in videos/screenshots plus optional **Lock HUD (click-through)** for games
- [x] **Live HUD Preview** — Tick *Preview HUD on screen* to test and position the HUD anytime before recording

### 🎨 Interface & Customization
- [x] **Modern Frameless Neon UI** — Dark & Light modes with **5 accent color themes** (`Violet`, `Cyber`, `Ocean`, `Wine`, `Amber`)
- [x] **Full Bilingual Support (EN / FA)** — Instant switching between English (LTR) and Persian (RTL) with **7 bundled Peyda font weights** (no manual installation required)
- [x] **First-Run FFmpeg Setup** — FFmpeg is not bundled; the app offers to download, verify and install it on first launch (resumable, with progress), or lets you pick an existing `ffmpeg.exe`
- [x] **Installer Ready** — Includes `BUILD_ALL.bat`, `SyrexRec.spec` (PyInstaller), and `installer.iss` (Inno Setup)

---

## 🚀 Quick Start (Run from Source)

```bash
pip install PySide6
python app.py
```

> **Note:** FFmpeg is not bundled. On first launch SYREX REC offers to **download and install it** (about 115 MB, one time, resumable); you can also point it to an `ffmpeg.exe` you already have, or place `ffmpeg.exe` next to `app.py`.
>
> **CPU Fan Tip:** GPU stats & fan speed (`%` + `RPM`) are read natively from AMD/NVIDIA drivers. On motherboards that don't expose CPU fan speed natively to Windows, run **HWiNFO64** (enable *Shared Memory Support*) or **LibreHardwareMonitor** in the background.

---

## 🛠️ Build Executable & Installer

Double-click **`BUILD_ALL.bat`** to generate:
- `installer\SyrexRec_Portable.zip` — portable build: unzip anywhere and run `SyrexRec.exe` (**no Python, no install**)
- `installer\SyrexRec_Setup.exe` — Windows installer *(requires Inno Setup)*

> Both files bundle Python and Qt, so they run on any 64-bit Windows 10 / 11 PC. Download them from the **[Releases](../../releases)** page.
>
> **FFmpeg is not inside** (that keeps the downloads small): on first run the app asks to download and install it, and the uninstaller removes it again. For an offline build with FFmpeg bundled, run `BUILD_ALL.bat full`.

---

## 💬 Community & Updates

Telegram: [t.me/Syrex_Tech](https://t.me/Syrex_Tech)

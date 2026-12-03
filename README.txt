<p align="center">
  <img src="logo.png" alt="SYREX REC Logo" width="110" />
</p>

<h1 align="center">🎬 SYREX REC</h1>

<p align="center">
  A modern, lightweight, GPU-accelerated <b>Windows Screen &amp; Game Recorder</b> built with <b>PySide6</b> and <b>FFmpeg</b> — featuring a frameless Neon UI, full <b>English / Persian (RTL)</b> support with bundled <b>Peyda</b> typography, and a real-time frosted-glass <b>Game Performance HUD</b>.
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Platform-Windows%2010%20%2F%2011-0078D6?style=for-the-badge&logo=windows&logoColor=white" alt="Windows" />
  <img src="https://img.shields.io/badge/Python-3.10%2B-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python" />
  <img src="https://img.shields.io/badge/UI-PySide6%20(Qt6)-41CD52?style=for-the-badge&logo=qt&logoColor=white" alt="PySide6" />
  <img src="https://img.shields.io/badge/Engine-FFmpeg-007808?style=for-the-badge&logo=ffmpeg&logoColor=white" alt="FFmpeg" />
</p>

---

## 📸 Screenshots

<p align="center">
  <img src="screenshots/photo_1_2026-12-03_14-35-29.jpg" alt="SYREX REC Screenshot 1" width="48%" />
  &nbsp;
  <img src="screenshots/photo_2_2026-12-03_14-35-29.jpg" alt="SYREX REC Screenshot 2" width="48%" />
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
- [x] **3 Minimal HUD Layouts** — Top-Center Horizontal Bar, Full Frosted-Glass Card, and Compact Mini Card (selectable via icon buttons)
- [x] **5 Icon-Based Positions + Free Drag** — Bottom-Left, Top-Left, **Top-Center**, Top-Right, Bottom-Right — plus click-and-drag placement anywhere across monitors
- [x] **Screenshot & Game Friendly** — Toggle visibility in videos/screenshots plus optional **Lock HUD (click-through)** for games
- [x] **Live HUD Preview** — Test and position the HUD anytime before recording

### 🎨 Interface & Customization
- [x] **Modern Frameless Neon UI** — Dark & Light modes with **5 accent color themes** (`Violet`, `Cyber`, `Ocean`, `Wine`, `Amber`)
- [x] **Full Bilingual Support (EN / FA)** — Instant switching between English (LTR) and Persian (RTL) with **7 bundled Peyda font weights** (no manual installation required)
- [x] **Installer Ready** — Includes `BUILD_ALL.bat`, `SyrexRec.spec` (PyInstaller), and `installer.iss` (Inno Setup)

---

## 🚀 Quick Start (Run from Source)

```bash
pip install PySide6
python app.py
```

> **Note:** Place `ffmpeg.exe` next to `app.py` (or pick it on first launch).
>
> **CPU Fan Tip:** GPU stats & fan speed (`%` + `RPM`) are read natively from AMD/NVIDIA drivers. On motherboards that don't expose CPU fan speed natively to Windows, run **HWiNFO64** (enable *Shared Memory Support*) or **LibreHardwareMonitor** in the background.

---

## 🛠️ Build Executable & Installer

Double-click **`BUILD_ALL.bat`** to generate:
- `dist\SyrexRec\SyrexRec.exe`
- `installer\SyrexRec_Setup.exe` *(requires Inno Setup)*

---

## 💬 Community & Updates

Telegram: [t.me/Syrex_Tech](https://t.me/Syrex_Tech)

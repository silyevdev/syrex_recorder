================================================================================
  SYREX REC — Modern Screen & Game Recorder for Windows (PySide6 + FFmpeg)
================================================================================

A lightweight, GPU-accelerated Windows screen & game recorder featuring a sleek
frameless neon interface, full English / Persian (RTL) support with bundled
Peyda typography, and a real-time frosted-glass Game Performance HUD.


--------------------------------------------------------------------------------
  KEY FEATURES
--------------------------------------------------------------------------------

[Video Capture & Recording]
  [x] Capture modes: Full Display (multi-monitor), Specific Window / Game,
      and Custom Screen Region with a semi-transparent crop frame
  [x] Hardware-accelerated encoding: NVIDIA NVENC (h264_nvenc), AMD AMF
      (h264_amf), Intel Quick Sync (h264_qsv), plus CPU fallback (libx264)
  [x] Quick resolution & FPS toggles: 480p / 720p / 1080p at 30 / 60 / 120 FPS
  [x] Output formats: MP4 (most compatible) & MKV (safe against crash/power loss)
  [x] Accurate BT.709 video color space
  [x] Pause / Resume recording with automatic final merge
  [x] Optional pre-record countdown & mouse cursor visibility toggle
  [x] Global Start/Stop hotkey (default: F9) that works inside fullscreen games
      without stealing focus, with automatic conflict fallback

[Audio Recording]
  [x] System Audio capture via Windows WASAPI loopback
  [x] Per-App / Game Audio isolated recording
  [x] Simultaneous Microphone capture with adjustable audio quality

[Frosted-Glass Game Performance HUD]
  [x] Live GPU metrics: usage %, temperature (°C), VRAM, fan speed (% & RPM)
  [x] Live CPU metrics: usage %, temperature (°C), fan speed (% & RPM)
  [x] Live RAM usage (GB & %)
  [x] Multi-backend telemetry engine: AMD ADL (OD6 / ODN / OD5 + MaxRPM),
      NVIDIA NVML (+ nvidia-smi), Windows PDH, HWiNFO64 Shared Memory,
      LibreHardwareMonitor / OpenHardwareMonitor WMI, and Win32_Fan fallback
  [x] 3 minimal HUD styles: Top-Center Bar, Full Glass Card, Compact Mini Card
  [x] 5 icon-based screen positions (Bottom-Left, Top-Left, Top-Center,
      Top-Right, Bottom-Right) + free mouse drag anywhere across monitors
  [x] Screenshot & video capture visibility option + Lock HUD (click-through)
  [x] Live HUD Preview button to test and position before recording

[Interface & Customization]
  [x] Frameless neon UI with Dark & Light modes and 5 accent themes
      (Violet, Cyber, Ocean, Wine, Amber)
  [x] Live English (LTR) / Persian (RTL) switching with 7 bundled Peyda fonts
      (no manual font installation needed)


--------------------------------------------------------------------------------
  QUICK START (RUN FROM SOURCE)
--------------------------------------------------------------------------------
  1. Install Python 3.10+ on Windows.
  2. Install PySide6:
       pip install PySide6
  3. Place ffmpeg.exe next to app.py (or select it when prompted on first run).
  4. Run:
       python app.py


--------------------------------------------------------------------------------
  BUILD EXECUTABLE & INSTALLER
--------------------------------------------------------------------------------
  Double-click BUILD_ALL.bat to build:
    - dist\SyrexRec\SyrexRec.exe
    - installer\SyrexRec_Setup.exe  (requires Inno Setup)

  Note: FFmpeg is downloaded automatically on the first build and cached in
  %LOCALAPPDATA%\SYREX REC so subsequent builds reuse it. You can delete
  %LOCALAPPDATA%\SYREX REC\ffmpeg.exe anytime to reclaim space.


--------------------------------------------------------------------------------
  SENSOR NOTES (GPU & CPU FAN SPEED)
--------------------------------------------------------------------------------
  - GPU usage, temperature, VRAM, and fan (% + RPM) are read natively from
    AMD (atiadlxx.dll) and NVIDIA (nvml.dll) drivers.
  - On motherboards that do not expose CPU fan speed natively to Windows, run
    HWiNFO64 (enable "Shared Memory Support") or LibreHardwareMonitor in the
    background to show live CPU temperature and CPU fan (% + RPM) in the HUD.


--------------------------------------------------------------------------------
  PROJECT FILES
--------------------------------------------------------------------------------
  app.py          Main application source code
  BUILD_ALL.bat   Automated build script (PyInstaller + Inno Setup)
  SyrexRec.spec   PyInstaller bundle configuration
  installer.iss   Inno Setup installer script
  icon.ico        Application icon
  logo.png        Header logo
  fonts/          Bundled 7-weight Peyda font family (Light through Black)
  assets/         Bundled 3D UI icon assets
  README.txt      This documentation file

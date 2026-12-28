<div align="center">

# ⚡ Peakry

### Turn Long Streams & Videos Into Clean, High-Energy Vertical Shorts

[![Python](https://img.shields.io/badge/Python-3.10%2B-blue?logo=python&logoColor=white)](https://www.python.org/)
[![FFmpeg](https://img.shields.io/badge/Compositor-FFmpeg_HD-007808?logo=ffmpeg&logoColor=white)](https://ffmpeg.org/)
[![NVIDIA](https://img.shields.io/badge/GPU-NVENC_Auto--Detect-76B900?logo=nvidia&logoColor=white)](https://developer.nvidia.com/video-codec-sdk)
[![Streamlit](https://img.shields.io/badge/Web_UI-Streamlit-FF4B4B?logo=streamlit&logoColor=white)](https://streamlit.io/)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

<p align="center">
  <b>Fast, clean, watermark-free short clipping powered by RMS audio peak detection and hardware-accelerated compositing.</b>
</p>

---

</div>

## 📌 Overview

**Peakry** is a deployment-ready, multi-user web app and CLI pipeline that scans any video file or online stream (YouTube, Twitch, etc.) for high-energy moments using sliding-window RMS decibel peak detection, cuts those highlights cleanly, and renders crisp **`9:16`**, **`16:9`**, or **`1:1`** clips — with zero watermarks and clean output by default.

Key engineering highlights:
- **Single-Pass Peak Detection**: Audio peaks are detected once in the dashboard and passed straight to `peakry.py` via `--highlights-file` (no redundant re-scanning).
- **Clean Output (Optional Subtitles)**: Zero forced banners or messy overlays; minimal Whisper captions are strictly opt-in via a toggle (off by default).
- **Fast Online Stream Extraction**: Uses `python -m yt_dlp` with automatic Node.js runtime detection (`--js-runtimes node`) and direct `ffmpeg` stream seeking.
- **Multi-User & Cloud Ready**: Every visitor gets an isolated session workspace (`shorts_output/sessions/<session_id>/`), unique per-run temp folders, safe browser uploads, and native browser `.mp4` / `.zip` downloads.

---

## 🚀 Features

| Feature | Description |
| :--- | :--- |
| **🎯 RMS Audio Peak Detection** | Analyzes waveform loudness spikes (`scipy.signal.find_peaks`) to automatically pinpoint hype moments and reactions. |
| **⏱️ Configurable Scan Range** | Choose **First 10 min** (fastest), **First 30 min**, or **Full video**, with a **Detected Peak Energy Chart** showing timestamps & scores. |
| **📐 Multi-Ratio Export** | Export clean **`9:16`** (`1080×1920`), **`16:9`** (`1920×1080`), or **`1:1`** (`1080×1080`) clips. |
| **🎬 3 Layout Modes** | • **Universal Blurred Background** (`blur_background`)<br>• **Streamer Split** (`streamer_split`)<br>• **Direct Full Screen Crop** (`center_crop`) |
| **✂️ Manual Trim / Re-cut** | Fine-tune `Start (sec)` / `End (sec)` of any clip and re-cut just that single highlight without re-scanning. |
| **✏️ Custom Clip Naming** | Rename any generated clip (`peakry_01.mp4`) directly inside the dashboard before downloading. |
| **💬 Optional Clean Subtitles** | Toggle on minimal Whisper subtitles (off by default) with zero hook title overlays. |
| **📊 Live Render Progress** | Streams real-time `Clip 1/3 → Clip 2/3 → Clip 3/3` progress during rendering. |
| **📦 Browser-Native Downloads** | One-click **Download Short (.mp4)** and **Download All (.zip)** — works on desktop, mobile, and cloud hosting. |
| **🔒 Safe Session Isolation** | Fresh session library on open/refresh, isolated per-user upload & output folders, and strict `http://`/`https://` URL validation. |

---

## 🏗️ Pipeline Architecture

```mermaid
flowchart LR
    A["YouTube / Twitch URL<br>or Uploaded Video"] --> B["Fast Audio Stream<br>(HLS / low-bitrate FFmpeg)"]
    B --> C["RMS Energy Detector<br>(Peak Windows JSON)"]
    C --> D["Direct FFmpeg Stream Cut<br>(yt-dlp -g + Node.js JS runtime)"]
    D --> E["Multi-Ratio Compositor<br>(NVENC GPU / libx264 CPU)"]
    E --> F["Clean Clips<br>(peakry_01.mp4 ...)"]
    F --> G["Peakry Web UI<br>(Preview · Trim · Rename · Download)"]
```

---

## ⚡ Quick Start (Local)

### 1. Prerequisites
- **Python 3.10+**
- **FFmpeg** installed and available in your `PATH`
- **Node.js** *(recommended)* — automatically detected by Peakry for reliable YouTube extraction via `yt-dlp --js-runtimes node`
- *(Optional)* **NVIDIA GPU** with NVENC support for faster rendering

### 2. Installation

```bash
git clone <your-repo-url>
cd clip

python -m venv .venv_clips
# Windows:
.venv_clips\Scripts\activate
# Linux / macOS:
source .venv_clips/bin/activate

pip install -r requirements.txt
```

### 3. Run the Peakry Dashboard

```bash
python -m streamlit run peakry_ui/app.py --server.port 8501
```

Open **http://localhost:8501** in your browser.

> On Windows with `uv`-managed virtual environments, always launch via `python -m streamlit` instead of calling `streamlit.exe` directly to avoid script-trampoline path errors. Peakry already runs `yt-dlp` via `python -m yt_dlp` automatically.

---

## ☁️ Deploying to Streamlit Community Cloud

`packages.txt` already includes `ffmpeg`, `fonts-noto-core`, and `nodejs` for reliable Linux cloud rendering and YouTube extraction.

1. Push your repo to **GitHub**.
2. Go to [share.streamlit.io](https://share.streamlit.io/) and sign in with GitHub.
3. Click **New app** and select your repository and branch.
4. Set **Main file path** to:
   ```text
   peakry_ui/app.py
   ```
5. Click **Deploy**.

> Note: Public cloud hosts share datacenter IPs that YouTube can occasionally rate-limit. The **Upload Video File** tab always works regardless of IP limits.

---

## 💻 CLI Usage

```bash
# Local video with Universal Blurred Background
python peakry.py --source "C:/Videos/match.mp4" --layout blur_background --clips 3

# YouTube / livestream URL with 9:16 Center Crop
python peakry.py --source "https://www.youtube.com/watch?v=EXAMPLE" --layout center_crop --aspect-ratio 9:16 --clips 5 --duration 26

# Landscape 16:9 clip with optional clean subtitles
python peakry.py --source "C:/Videos/podcast.mp4" --aspect-ratio 16:9 --subtitles

# Force CPU rendering
python peakry.py --source "C:/Videos/sample.mp4" --cpu
```

### CLI Options

| Flag | Default | Description |
| :--- | :--- | :--- |
| `--source` | *(required)* | Local video path or online stream/video URL |
| `--out` | `shorts_output/peakry` | Output folder for rendered `peakry_XX.mp4` clips |
| `--clips` | `3` | Number of highlights to extract |
| `--duration` | `26.0` | Target duration per clip (seconds) |
| `--layout` | `blur_background` | `blur_background`, `streamer_split`, or `center_crop` |
| `--aspect-ratio` | `9:16` | `9:16`, `16:9`, or `1:1` |
| `--subtitles` | `false` | Enable optional clean burned-in Whisper subtitles |
| `--cpu` | `false` | Force `libx264` CPU encoding instead of NVENC |
| `--highlights-file` | `None` | Path to a precomputed JSON highlights file to skip re-scanning audio |

---

## 📁 Key Project Files

```text
clip/
├── peakry.py                          # CLI pipeline (single-pass cutting + clean multi-ratio render)
├── peakry_ui/
│   └── app.py                         # Peakry dark studio Streamlit dashboard (multi-user safe)
├── peakry_core/
│   ├── detectors/
│   │   └── audio_detector.py          # Fast HLS/FFmpeg RMS audio peak detector
│   ├── renderers/
│   │   └── video_renderer.py          # 9:16 / 16:9 / 1:1 NVENC/CPU compositor
│   └── transcribers/
│       └── whisper_transcriber.py     # Optional clean Whisper subtitle generator
├── packages.txt                       # Cloud system deps (ffmpeg, fonts-noto-core, nodejs)
├── requirements.txt                   # Python dependencies
├── backend/                           # SupoClip FastAPI backend & async workers
├── frontend/                          # SupoClip Next.js web app
├── mcp/                               # MCP server client
└── docker-compose.yml                 # Full-stack Docker setup
```

---

## 🔧 Troubleshooting

- **`HTTP Error 403: Forbidden` on YouTube URLs**: Ensure **Node.js** is installed and on your `PATH`. Peakry automatically passes `--js-runtimes node` to `yt-dlp`.
- **`uv trampoline failed to canonicalize script path`**: Run via `python -m streamlit run peakry_ui/app.py`.
- **No GPU detected**: Peakry automatically falls back to CPU (`libx264`) without needing any manual toggle.

---

## 📄 License

This project is licensed under the [MIT License](LICENSE).

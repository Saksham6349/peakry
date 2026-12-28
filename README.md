<div align="center">

# ⚡ Peakry

### Turn Any Video or Stream Into Clean, High-Energy Shorts

[![Python](https://img.shields.io/badge/Python-3.10%2B-blue?logo=python&logoColor=white)](https://www.python.org/)
[![Peakry CI](https://github.com/Saksham6349/peakry/actions/workflows/peakry-ci.yml/badge.svg)](https://github.com/Saksham6349/peakry/actions/workflows/peakry-ci.yml)
[![FFmpeg](https://img.shields.io/badge/Compositor-FFmpeg_HD-007808?logo=ffmpeg&logoColor=white)](https://ffmpeg.org/)
[![Streamlit](https://img.shields.io/badge/Web_UI-Streamlit-FF4B4B?logo=streamlit&logoColor=white)](https://streamlit.io/)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

<p align="center">
  <b>Fast, clean, watermark-free clipping powered by YouTube Most Replayed heatmaps and RMS audio peak detection.</b>
</p>

---

</div>

## 📌 Overview

**Peakry** is a lightweight, standalone Python web app and CLI engine that finds the best moments in any video or stream and exports clean **`9:16`**, **`16:9`**, or **`1:1`** clips — zero watermarks and zero forced overlays.

- **All-Rounder Highlight Detection**: Uses **YouTube "Most Replayed" heatmaps** when available (works even on quiet tutorials, lectures, and interviews) and automatically falls back to **RMS audio energy peaks** for uploaded videos and live reactions.
- **Single-Pass Pipeline**: Peaks are detected once in the UI and passed to `peakry.py` via `--highlights-file`.
- **Clean Multi-Ratio Output**: Crisp `1080×1920`, `1920×1080`, or `1080×1080` video with optional minimal subtitles (off by default).
- **Multi-User & Cloud Safe**: Isolated per-session workspaces with automatic TTL cleanup, cached browser `.mp4` / `.zip` downloads, unique per-run filenames, and resolution-safe FFmpeg filters.

---

## 🚀 Features

| Feature | Description |
| :--- | :--- |
| **🔥 Auto Detection Mode** | **Most Replayed (YouTube)** → automatic fallback to **Audio Energy (RMS)**, or pick either mode manually. |
| **⏱️ Scan Range + Energy Chart** | Choose **First 10 min**, **First 30 min**, or **Full video**, and inspect detected peak scores in a bar chart. |
| **📐 Multi-Ratio Export** | Export **`9:16`** (`1080×1920`), **`16:9`** (`1920×1080`), or **`1:1`** (`1080×1080`). |
| **🎬 3 Layout Modes** | **Blurred Background**, **Streamer Split** (relative percentage crops across any resolution), and **Full Screen Crop** (safe across landscape, square, and vertical inputs). |
| **✂️ Per-Clip Trim / Re-cut** | Adjust `Start` / `End` on any clip and re-cut just that clip while preserving its layout, ratio, and subtitle toggle. |
| **✏️ Custom Clip Naming** | Rename generated clips directly inside the dashboard before downloading. |
| **💬 Optional Clean Subtitles** | Toggle on minimal cross-platform Whisper subtitles (`DejaVu Sans`, scaled to `9:16` / `16:9` / `1:1`) — off by default. |
| **📦 Cached Downloads** | One-click **Download Short (.mp4)** and **Download All (.zip)** cached per session so UI interactions stay snappy and memory-light. |
| **🔒 TLS & Session Safety** | Standard TLS verification enabled (no `--no-check-certificates`), strict URL checks, per-session isolation, and auto-cleanup after 2 hours of inactivity. |

---

## 🏗️ Architecture

```mermaid
flowchart LR
    A["Uploaded Video<br>or YouTube / Stream URL"] --> B["Smart Highlight Detector<br>(Most Replayed → RMS Audio)"]
    B --> C["Highlight Windows JSON<br>(start, end, score, source)"]
    C --> D["Direct FFmpeg Cut<br>(HLS-safe + multi-client yt-dlp)"]
    D --> E["Multi-Ratio Compositor<br>(NVENC GPU / libx264 CPU)"]
    E --> F["Peakry Web UI<br>(Preview · Trim · Rename · ZIP)"]
```

---

## ⚡ Quick Start (Local)

### Prerequisites
- **Python 3.10+**
- **FFmpeg** installed and on your `PATH`
- **Node.js** *(recommended for YouTube URLs via `yt-dlp --js-runtimes node`)*

### Install & Run

```bash
git clone https://github.com/Saksham6349/peakry.git
cd peakry

python -m venv .venv_clips
# Windows:
.venv_clips\Scripts\activate
# Linux / macOS:
source .venv_clips/bin/activate

pip install -r requirements.txt
python -m streamlit run peakry_ui/app.py --server.port 8501
```

Open **http://localhost:8501** in your browser.

---

## 🐳 Docker

```bash
docker compose up --build
```

Open **http://localhost:8501**.

---

## ☁️ Deploy on Streamlit Community Cloud

`packages.txt` already includes `ffmpeg`, `fonts-noto-core`, and `nodejs`.

1. Go to **[share.streamlit.io](https://share.streamlit.io/)**.
2. Select **`Saksham6349/peakry`**, branch **`main`**.
3. Set **Main file path** to `peakry_ui/app.py` (or `streamlit_app.py`).
4. Click **Deploy**.

> **Note on cloud YouTube links:** Free cloud hosts share datacenter IPs that YouTube frequently throttles or blocks (`HTTP 403` / timeouts). **Upload Video File** is the default cloud input because it works reliably 100% of the time; YouTube URLs work best when running Peakry locally on your own machine.

---

## 💻 CLI Usage

```bash
# Auto mode (Most Replayed -> RMS Audio)
python peakry.py --source "https://www.youtube.com/watch?v=EXAMPLE" --mode auto --clips 3

# Uploaded/local video with Blurred Background
python peakry.py --source "C:/Videos/match.mp4" --layout blur_background --aspect-ratio 9:16 --clips 3

# 16:9 landscape clip with optional clean subtitles
python peakry.py --source "C:/Videos/podcast.mp4" --aspect-ratio 16:9 --subtitles --cpu
```

### CLI Flags

| Flag | Default | Description |
| :--- | :--- | :--- |
| `--source` | *(required)* | Local video path or `http://`/`https://` URL |
| `--out` | `shorts_output/peakry` | Output directory |
| `--prefix` | `peakry` | Output filename prefix |
| `--clips` | `3` | Number of clips to generate |
| `--duration` | `26.0` | Target duration per clip (seconds) |
| `--mode` | `auto` | `auto`, `heatmap`, or `audio` |
| `--layout` | `blur_background` | `blur_background`, `streamer_split`, or `center_crop` |
| `--aspect-ratio` | `9:16` | `9:16`, `16:9`, or `1:1` |
| `--subtitles` | `false` | Enable optional clean burned-in subtitles |
| `--cpu` | `false` | Force `libx264` CPU encoding |
| `--highlights-file` | `None` | Precomputed JSON highlights file |

---

## 📁 Project Structure

```text
peakry/
├── peakry.py                          # CLI pipeline
├── streamlit_app.py                   # Streamlit Cloud entrypoint -> peakry_ui/app.py
├── peakry_ui/
│   └── app.py                         # Dark studio Streamlit dashboard
├── peakry_core/
│   ├── detectors/
│   │   ├── heatmap_detector.py        # YouTube Most Replayed heatmap detector
│   │   ├── audio_detector.py          # Vectorized RMS audio peak detector
│   │   └── chat_detector.py           # Chat velocity detector
│   ├── renderers/
│   │   └── video_renderer.py          # Multi-ratio FFmpeg NVENC/CPU compositor
│   └── transcribers/
│       └── whisper_transcriber.py     # Optional resolution-aware ASS subtitles
├── tests/
│   └── test_peakry.py                 # Unit tests
├── .github/workflows/peakry-ci.yml    # Fast syntax + pytest CI
├── Dockerfile                         # Lightweight Python + FFmpeg + Node.js image
├── docker-compose.yml                 # One-command container launch
├── packages.txt                       # Streamlit Cloud system dependencies
└── requirements.txt                   # Python dependencies
```

---

## 🧪 Testing

```bash
python -m py_compile peakry.py streamlit_app.py peakry_ui/app.py peakry_core/detectors/audio_detector.py peakry_core/detectors/heatmap_detector.py peakry_core/renderers/video_renderer.py peakry_core/transcribers/whisper_transcriber.py
pytest -v tests/
```

---

## 📄 License

This project is licensed under the [MIT License](LICENSE).

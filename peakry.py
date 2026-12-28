import json
import os
import sys
import argparse
import tempfile
import subprocess
from pathlib import Path
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn

from peakry_core.detectors.audio_detector import AudioEnergyDetector
from peakry_core.detectors.heatmap_detector import HeatmapDetector
from peakry_core.renderers.video_renderer import VideoRenderer

console = Console()

def run_pipeline(
    source_url_or_file: str,
    output_dir: str = "shorts_output/peakry",
    num_clips: int = 3,
    clip_duration: float = 26.0,
    use_gpu: bool = True,
    whisper_model: str = "base",
    layout_mode: str = "blur_background",
    highlights_file: str | None = None,
    aspect_ratio: str = "9:16",
    enable_subtitles: bool = False,
    detection_mode: str = "auto",
):
    console.print(Panel.fit(
        "[bold cyan]⚡ Peakry Pipeline[/bold cyan]\n"
        "[dim]Stream-to-Shorts Engine[/dim]",
        border_style="cyan"
    ))

    out_path = Path(output_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    # 1. Highlight Detection (reuse precomputed highlights when supplied by the UI)
    if highlights_file and Path(highlights_file).exists():
        with open(highlights_file, "r", encoding="utf-8") as hf:
            highlights = json.load(hf)
    else:
        highlights = []
        is_url = str(source_url_or_file).startswith(("http://", "https://"))
        if is_url and detection_mode in ("auto", "heatmap"):
            with console.status("[bold cyan]🔥 Step 1: Checking YouTube Most Replayed heatmap...", spinner="dots"):
                highlights = HeatmapDetector().detect_highlights(
                    source_url_or_file,
                    clip_duration=clip_duration,
                    top_k=num_clips,
                )
        if not highlights:
            if detection_mode == "heatmap":
                raise RuntimeError("No YouTube Most Replayed heatmap found for this URL. Use --mode auto or --mode audio.")
            with console.status("[bold green]🔍 Step 1: Scanning Audio Energy & Scream Decibel Peaks...", spinner="dots"):
                detector = AudioEnergyDetector()
                highlights = detector.detect_highlights(
                    source_url_or_file,
                    clip_duration=clip_duration,
                    top_k=num_clips,
                )

    table = Table(title="🎯 Detected High-Energy Moments", header_style="bold magenta")
    table.add_column("Clip #", style="dim", width=8)
    table.add_column("Start Time", justify="right")
    table.add_column("End Time", justify="right")
    table.add_column("Peak Time", justify="right")
    table.add_column("Energy Score", justify="right")
    for i, h in enumerate(highlights, 1):
        table.add_row(f"#{i}", f"{h['start']}s", f"{h['end']}s", f"{h['peak_time']}s", f"{h['score']}")
    console.print(table)

    # Initialize video renderer (Whisper/captions removed)
    renderer = VideoRenderer(use_gpu=use_gpu)

    generated_clips = []

    # 2. Process each detected highlight in an isolated per-run temp directory
    tmp_scratch = Path(tempfile.mkdtemp(prefix="peakry_"))

    # Pre-resolve direct stream URLs once for online sources (much faster than per-clip yt-dlp)
    import shutil
    ytdlp_cmd = [sys.executable, "-m", "yt_dlp"]
    if shutil.which("node"):
        ytdlp_cmd.extend(["--js-runtimes", "node"])
    src_str = str(source_url_or_file)
    is_remote = src_str.startswith("http://") or src_str.startswith("https://")
    stream_urls = []
    if is_remote:
        res_urls = subprocess.run(
            [
                *ytdlp_cmd,
                "-g",
                "-f", "bestvideo[ext=mp4][height<=1080]+bestaudio[ext=m4a]/best[ext=mp4][height<=1080]/best",
                "--no-playlist",
                "--no-check-certificates",
                src_str,
            ],
            capture_output=True, text=True, timeout=60,
        )
        if res_urls.returncode == 0:
            stream_urls = [l.strip() for l in res_urls.stdout.splitlines() if l.strip().startswith("http")]

    try:
        for idx, h in enumerate(highlights, 1):
            console.print(f"\n[bold yellow]🎬 Processing Highlight #{idx} ({h['start']}s -> {h['end']}s)...[/bold yellow]")
            
            raw_clip = tmp_scratch / f"raw_clip_{idx}.mp4"
            audio_track = tmp_scratch / f"audio_{idx}.wav"
            ass_subs = tmp_scratch / f"subs_{idx}.ass"
            final_clip = out_path / f"peakry_{idx:02d}.mp4"

            # A. Cut segment (fast direct ffmpeg stream seek for online streams, ffmpeg for local files)
            if is_remote and stream_urls:
                if len(stream_urls) >= 2:
                    cmd_cut = [
                        "ffmpeg",
                        "-user_agent", "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                        "-reconnect", "1", "-reconnect_streamed", "1", "-reconnect_delay_max", "5",
                        "-ss", str(h["start"]), "-i", stream_urls[0],
                        "-user_agent", "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                        "-reconnect", "1", "-reconnect_streamed", "1", "-reconnect_delay_max", "5",
                        "-ss", str(h["start"]), "-i", stream_urls[1],
                        "-t", str(h["duration"]),
                        "-map", "0:v:0", "-map", "1:a:0",
                        "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                        str(raw_clip), "-y"
                    ]
                else:
                    cmd_cut = [
                        "ffmpeg",
                        "-user_agent", "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                        "-reconnect", "1", "-reconnect_streamed", "1", "-reconnect_delay_max", "5",
                        "-ss", str(h["start"]), "-i", stream_urls[0],
                        "-t", str(h["duration"]),
                        "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                        str(raw_clip), "-y"
                    ]
            elif is_remote:
                cmd_cut = [
                    *ytdlp_cmd,
                    "--download-sections", f"*{h['start']}-{h['end']}",
                    "-f", "bestvideo[ext=mp4][height<=1080]+bestaudio[ext=m4a]/best[height<=1080]",
                    "--merge-output-format", "mp4",
                    src_str,
                    "-o", str(raw_clip),
                    "--no-playlist",
                    "--force-overwrites",
                    "--no-check-certificates"
                ]
            else:
                cmd_cut = [
                    "ffmpeg", "-ss", str(h["start"]),
                    "-i", src_str,
                    "-t", str(h["duration"]),
                    "-c:v", "copy", "-c:a", "copy",
                    str(raw_clip), "-y"
                ]
            res_cut = subprocess.run(cmd_cut, capture_output=True, text=True, timeout=180)
            if res_cut.returncode != 0 or not raw_clip.exists() or raw_clip.stat().st_size == 0:
                err_msg = (res_cut.stderr or res_cut.stdout or "Unknown error")[-400:]
                raise RuntimeError(f"Failed to cut highlight #{idx} ({h['start']}s-{h['end']}s): {err_msg}")

            # B. Optional clean subtitles (disabled by default)
            sub_path: str | None = None
            if enable_subtitles:
                from peakry_core.transcribers.whisper_transcriber import WhisperTranscriber
                if idx == 1:
                    transcriber = WhisperTranscriber(model_size=whisper_model)
                cmd_wav = [
                    "ffmpeg", "-i", str(raw_clip),
                    "-vn", "-ac", "1", "-ar", "16000",
                    str(audio_track), "-y"
                ]
                res_wav = subprocess.run(cmd_wav, capture_output=True, text=True, timeout=60)
                if res_wav.returncode == 0 and audio_track.exists() and audio_track.stat().st_size > 0:
                    words = transcriber.transcribe(str(audio_track), max_duration=h["duration"])
                    transcriber.generate_ass(words, hook_title="", ass_path=str(ass_subs))
                    sub_path = str(ass_subs)

            # C. Render clip
            print(f"CLIP_PROGRESS:{idx}/{len(highlights)}", flush=True)
            with console.status(f"  [green]Compositing {aspect_ratio} clip via {'NVENC' if use_gpu else 'CPU'}...", spinner="dots"):
                success = renderer.render_short(
                    raw_video=str(raw_clip),
                    ass_subtitles=sub_path,
                    output_path=str(final_clip),
                    duration=h["duration"],
                    layout_mode=layout_mode,
                    aspect_ratio=aspect_ratio,
                )

            if success:
                console.print(f"  [bold green]✅ Generated:[/bold green] [underline]{final_clip}[/underline]")
                generated_clips.append(final_clip)
            else:
                console.print(f"  [bold red]❌ Failed to render clip #{idx}[/bold red]")
    finally:
        # Clean up temporary scratch folder
        import shutil
        if tmp_scratch.exists():
            shutil.rmtree(tmp_scratch, ignore_errors=True)

    console.print(f"\n[bold green]🎉 Pipeline Complete! Generated {len(generated_clips)} shorts in '{output_dir}'.[/bold green]")
    return generated_clips

def main():
    parser = argparse.ArgumentParser(description="Peakry — Stream to Viral Shorts Engine")
    parser.add_argument("--source", required=True, help="Video file path or live stream URL")
    parser.add_argument("--out", default="shorts_output/peakry", help="Output directory")
    parser.add_argument("--clips", type=int, default=3, help="Number of clips to generate")
    parser.add_argument("--duration", type=float, default=26.0, help="Clip duration in seconds")
    parser.add_argument("--cpu", action="store_true", help="Force CPU rendering instead of NVENC GPU")
    parser.add_argument("--model", default="base", help="Whisper model (tiny, base, small, medium)")
    parser.add_argument("--layout", default="blur_background", choices=["blur_background", "streamer_split", "center_crop"], help="Vertical short composition layout")
    parser.add_argument("--highlights-file", default=None, help="Optional JSON file of precomputed highlights to skip re-scanning audio")
    parser.add_argument("--aspect-ratio", default="9:16", choices=["9:16", "16:9", "1:1"], help="Output aspect ratio")
    parser.add_argument("--subtitles", action="store_true", help="Enable optional clean burned-in subtitles (off by default)")
    parser.add_argument("--mode", default="auto", choices=["auto", "heatmap", "audio"], help="Highlight detection mode: auto (Most Replayed -> Audio), heatmap, or audio")
    args = parser.parse_args()

    run_pipeline(
        source_url_or_file=args.source,
        output_dir=args.out,
        num_clips=args.clips,
        clip_duration=args.duration,
        use_gpu=not args.cpu,
        whisper_model=args.model,
        layout_mode=args.layout,
        highlights_file=args.highlights_file,
        aspect_ratio=args.aspect_ratio,
        enable_subtitles=args.subtitles,
        detection_mode=args.mode,
    )

if __name__ == "__main__":
    main()

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from peakry_core.detectors.audio_detector import AudioEnergyDetector
from peakry_core.detectors.heatmap_detector import HeatmapDetector
from peakry_core.renderers.video_renderer import VideoRenderer

console = Console()

_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


def _is_hls_url(url: str) -> bool:
    return ".m3u8" in url or "hls_playlist" in url


def _resolve_stream_urls(ytdlp_cmd: list[str], source_url: str) -> list[str]:
    """Resolve direct video/audio URLs via yt-dlp with multi-client fallback."""
    fmt = "bestvideo[protocol=https][ext=mp4][height<=1080]+bestaudio[protocol=https][ext=m4a]/best[protocol=https][ext=mp4][height<=1080]/bestvideo[height<=1080]+bestaudio/best"
    attempts = [
        [],
        ["--extractor-args", "youtube:player_client=android_vr"],
        ["--extractor-args", "youtube:player_client=mweb"],
    ]
    for extra_args in attempts:
        try:
            res = subprocess.run(
                [*ytdlp_cmd, *extra_args, "-g", "-f", fmt, "--no-playlist", source_url],
                capture_output=True,
                text=True,
                timeout=60,
            )
            if res.returncode == 0:
                urls = [line.strip() for line in res.stdout.splitlines() if line.strip().startswith("http")]
                if urls:
                    return urls
        except subprocess.TimeoutExpired:
            continue
    return []


def _ffmpeg_input_args(url: str, start: float) -> list[str]:
    args = ["-user_agent", _USER_AGENT]
    if not _is_hls_url(url):
        args.extend(["-reconnect", "1", "-reconnect_streamed", "1", "-reconnect_delay_max", "5"])
    args.extend(["-ss", str(start), "-i", url])
    return args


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
    file_prefix: str = "peakry",
):
    console.print(
        Panel.fit(
            "[bold cyan]⚡ Peakry Pipeline[/bold cyan]\n"
            "[dim]Stream-to-Shorts Engine[/dim]",
            border_style="cyan",
        )
    )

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
            with console.status("[bold green]🔍 Step 1: Scanning Audio Energy peaks...", spinner="dots"):
                highlights = AudioEnergyDetector().detect_highlights(
                    source_url_or_file,
                    clip_duration=clip_duration,
                    top_k=num_clips,
                )

    table = Table(title="🎯 Detected Moments", header_style="bold magenta")
    table.add_column("Clip #", style="dim", width=8)
    table.add_column("Start Time", justify="right")
    table.add_column("End Time", justify="right")
    table.add_column("Peak Time", justify="right")
    table.add_column("Score", justify="right")
    for i, h in enumerate(highlights, 1):
        table.add_row(f"#{i}", f"{h['start']}s", f"{h['end']}s", f"{h['peak_time']}s", f"{h['score']}")
    console.print(table)

    renderer = VideoRenderer(use_gpu=use_gpu)
    generated_clips: list[Path] = []
    transcriber = None

    # 2. Process each highlight in an isolated per-run temp directory
    tmp_scratch = Path(tempfile.mkdtemp(prefix="peakry_"))

    ytdlp_cmd = [sys.executable, "-m", "yt_dlp"]
    if shutil.which("node"):
        ytdlp_cmd.extend(["--js-runtimes", "node"])

    src_str = str(source_url_or_file)
    is_remote = src_str.startswith(("http://", "https://"))
    stream_urls = _resolve_stream_urls(ytdlp_cmd, src_str) if is_remote else []

    try:
        for idx, h in enumerate(highlights, 1):
            console.print(f"\n[bold yellow]🎬 Processing Highlight #{idx} ({h['start']}s -> {h['end']}s)...[/bold yellow]")

            raw_clip = tmp_scratch / f"raw_clip_{idx}.mp4"
            audio_track = tmp_scratch / f"audio_{idx}.wav"
            ass_subs = tmp_scratch / f"subs_{idx}.ass"
            final_clip = out_path / f"{file_prefix}_{idx:02d}.mp4"

            # A. Cut segment
            if is_remote and stream_urls:
                if len(stream_urls) >= 2:
                    cmd_cut = [
                        "ffmpeg",
                        *_ffmpeg_input_args(stream_urls[0], h["start"]),
                        *_ffmpeg_input_args(stream_urls[1], h["start"]),
                        "-t", str(h["duration"]),
                        "-map", "0:v:0", "-map", "1:a:0",
                        "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                        str(raw_clip), "-y",
                    ]
                else:
                    cmd_cut = [
                        "ffmpeg",
                        *_ffmpeg_input_args(stream_urls[0], h["start"]),
                        "-t", str(h["duration"]),
                        "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                        str(raw_clip), "-y",
                    ]
            elif is_remote:
                cmd_cut = [
                    *ytdlp_cmd,
                    "--download-sections", f"*{h['start']}-{h['end']}",
                    "-f", "bestvideo[ext=mp4][height<=1080]+bestaudio[ext=m4a]/best[height<=1080]/best",
                    "--merge-output-format", "mp4",
                    src_str,
                    "-o", str(raw_clip),
                    "--no-playlist",
                    "--force-overwrites",
                ]
            else:
                cmd_cut = [
                    "ffmpeg", "-ss", str(h["start"]),
                    "-i", src_str,
                    "-t", str(h["duration"]),
                    "-c:v", "copy", "-c:a", "copy",
                    str(raw_clip), "-y",
                ]

            res_cut = subprocess.run(cmd_cut, capture_output=True, text=True, timeout=180)
            if res_cut.returncode != 0 or not raw_clip.exists() or raw_clip.stat().st_size == 0:
                err_msg = (res_cut.stderr or res_cut.stdout or "Unknown error")[-400:]
                raise RuntimeError(f"Failed to cut highlight #{idx} ({h['start']}s-{h['end']}s): {err_msg}")

            # B. Optional clean subtitles (disabled by default)
            sub_path: str | None = None
            if enable_subtitles:
                if transcriber is None:
                    from peakry_core.transcribers.whisper_transcriber import WhisperTranscriber

                    transcriber = WhisperTranscriber(model_size=whisper_model)
                cmd_wav = [
                    "ffmpeg", "-i", str(raw_clip),
                    "-vn", "-ac", "1", "-ar", "16000",
                    str(audio_track), "-y",
                ]
                res_wav = subprocess.run(cmd_wav, capture_output=True, text=True, timeout=60)
                if res_wav.returncode == 0 and audio_track.exists() and audio_track.stat().st_size > 0:
                    words = transcriber.transcribe(str(audio_track), max_duration=h["duration"])
                    transcriber.generate_ass(
                        words,
                        hook_title="",
                        ass_path=str(ass_subs),
                        aspect_ratio=aspect_ratio,
                    )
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

            if success and final_clip.exists() and final_clip.stat().st_size > 0:
                console.print(f"  [bold green]✅ Generated:[/bold green] [underline]{final_clip}[/underline]")
                generated_clips.append(final_clip)
            else:
                console.print(f"  [bold red]❌ Failed to render clip #{idx}[/bold red]")
    finally:
        if tmp_scratch.exists():
            shutil.rmtree(tmp_scratch, ignore_errors=True)

    if not generated_clips:
        raise RuntimeError("No clips could be rendered. Check input video format and FFmpeg logs.")

    console.print(f"\n[bold green]🎉 Pipeline Complete! Generated {len(generated_clips)} clip(s) in '{output_dir}'.[/bold green]")
    return generated_clips


def main():
    parser = argparse.ArgumentParser(description="Peakry — Stream to Viral Shorts Engine")
    parser.add_argument("--source", required=True, help="Video file path or live stream URL")
    parser.add_argument("--out", default="shorts_output/peakry", help="Output directory")
    parser.add_argument("--prefix", default="peakry", help="Filename prefix for rendered clips")
    parser.add_argument("--clips", type=int, default=3, help="Number of clips to generate")
    parser.add_argument("--duration", type=float, default=26.0, help="Clip duration in seconds")
    parser.add_argument("--cpu", action="store_true", help="Force CPU rendering instead of NVENC GPU")
    parser.add_argument("--model", default="base", help="Whisper model (tiny, base, small, medium)")
    parser.add_argument("--layout", default="blur_background", choices=["blur_background", "streamer_split", "center_crop"], help="Composition layout")
    parser.add_argument("--highlights-file", default=None, help="Optional JSON file of precomputed highlights to skip re-scanning")
    parser.add_argument("--aspect-ratio", default="9:16", choices=["9:16", "16:9", "1:1"], help="Output aspect ratio")
    parser.add_argument("--subtitles", action="store_true", help="Enable optional clean burned-in subtitles (off by default)")
    parser.add_argument("--mode", default="auto", choices=["auto", "heatmap", "audio"], help="Detection mode: auto, heatmap, or audio")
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
        file_prefix=args.prefix,
    )


if __name__ == "__main__":
    main()

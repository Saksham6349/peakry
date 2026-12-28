import os
import subprocess
from pathlib import Path


class VideoRenderer:
    """
    Hardware-accelerated multi-ratio short compositor (9:16, 16:9, 1:1).
    Supports Blurred Background, Streamer Split (relative crop), and Center Crop
    with NVIDIA NVENC GPU acceleration and automatic CPU fallback.
    """

    def __init__(self, use_gpu: bool = True):
        self.use_gpu = use_gpu

    @staticmethod
    def build_filter_complex(
        layout_mode: str = "blur_background",
        aspect_ratio: str = "9:16",
        ass_subtitles: str | None = None,
    ) -> str:
        """Build a resolution-safe FFmpeg filter_complex string."""
        ass_suffix = ""
        if ass_subtitles:
            try:
                rel = os.path.relpath(ass_subtitles, os.getcwd())
                ass_escaped = rel.replace("\\", "/").replace("'", r"\'")
            except Exception:
                ass_escaped = (
                    str(Path(ass_subtitles).resolve())
                    .replace("\\", "/")
                    .replace(":", r"\:")
                    .replace("'", r"\'")
                )
            ass_suffix = f",ass='{ass_escaped}'"

        if aspect_ratio == "16:9":
            if layout_mode == "blur_background":
                return (
                    f"[0:v]split=2[bg][fg];"
                    f"[bg]scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,boxblur=25:5[bg_blur];"
                    f"[fg]scale=1920:1080:force_original_aspect_ratio=decrease[fg_scaled];"
                    f"[bg_blur][fg_scaled]overlay=(W-w)/2:(H-h)/2{ass_suffix}"
                )
            return f"[0:v]scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080{ass_suffix}"

        if aspect_ratio == "1:1":
            if layout_mode == "blur_background":
                return (
                    f"[0:v]split=2[bg][fg];"
                    f"[bg]scale=1080:1080:force_original_aspect_ratio=increase,crop=1080:1080,boxblur=25:5[bg_blur];"
                    f"[fg]scale=1080:1080:force_original_aspect_ratio=decrease[fg_scaled];"
                    f"[bg_blur][fg_scaled]overlay=(W-w)/2:(H-h)/2{ass_suffix}"
                )
            return f"[0:v]scale=1080:1080:force_original_aspect_ratio=increase,crop=1080:1080{ass_suffix}"

        # Default: 9:16 (1080x1920)
        if layout_mode == "streamer_split":
            # Relative crops work on any input resolution (720p, 1080p, 1440p, 4K)
            return (
                f"[0:v]split=2[cam][game];"
                f"[cam]crop=iw*0.28:ih*0.36:0:ih*0.32,scale=1080:720:force_original_aspect_ratio=increase,crop=1080:720[top];"
                f"[game]crop=iw*0.72:ih:iw*0.20:0,scale=1080:1200:force_original_aspect_ratio=increase,crop=1080:1200[bot];"
                f"[top][bot]vstack{ass_suffix}"
            )
        if layout_mode == "blur_background":
            return (
                f"[0:v]split=2[bg][fg];"
                f"[bg]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=25:5[bg_blur];"
                f"[fg]scale=1080:1920:force_original_aspect_ratio=decrease[fg_scaled];"
                f"[bg_blur][fg_scaled]overlay=(W-w)/2:(H-h)/2{ass_suffix}"
            )
        # Safe center crop for any input aspect ratio (landscape, square, or vertical)
        return f"[0:v]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920{ass_suffix}"

    def render_short(
        self,
        raw_video: str,
        ass_subtitles: str | None = None,
        output_path: str = "",
        duration: float = 26.0,
        layout_mode: str = "blur_background",
        aspect_ratio: str = "9:16",
    ) -> bool:
        filter_complex = self.build_filter_complex(
            layout_mode=layout_mode,
            aspect_ratio=aspect_ratio,
            ass_subtitles=ass_subtitles,
        )

        if self.use_gpu:
            cmd = [
                "ffmpeg", "-i", str(raw_video),
                "-t", str(duration),
                "-filter_complex", filter_complex,
                "-c:v", "h264_nvenc", "-preset", "p5", "-cq", "20", "-b:v", "8M", "-maxrate", "12M",
                "-c:a", "aac", "-b:a", "192k",
                "-pix_fmt", "yuv420p",
                "-movflags", "+faststart",
                str(output_path), "-y",
            ]
            try:
                res = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
                if res.returncode == 0:
                    return True
            except subprocess.TimeoutExpired:
                print("NVENC render timed out. Falling back to CPU...")
            print("NVENC unavailable or encountered an error. Falling back to CPU...")

        cmd_cpu = [
            "ffmpeg", "-i", str(raw_video),
            "-t", str(duration),
            "-filter_complex", filter_complex,
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "19",
            "-c:a", "aac", "-b:a", "192k",
            "-pix_fmt", "yuv420p",
            "-movflags", "+faststart",
            str(output_path), "-y",
        ]
        try:
            res_cpu = subprocess.run(cmd_cpu, capture_output=True, text=True, timeout=600)
            return res_cpu.returncode == 0
        except subprocess.TimeoutExpired:
            print("CPU render timed out.")
            return False

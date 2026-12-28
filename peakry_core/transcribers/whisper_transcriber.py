"""Speech-to-Text engine with word timestamps and resolution-aware ASS subtitles."""

from __future__ import annotations

from typing import Dict, List

import whisper

_ASPECT_METRICS = {
    "9:16": (1080, 1920, 62, 420),
    "16:9": (1920, 1080, 56, 85),
    "1:1": (1080, 1080, 54, 120),
}


class WhisperTranscriber:
    """Transcribes audio with OpenAI Whisper and compiles clean cross-platform ASS subtitles."""

    def __init__(self, model_size: str = "base"):
        print(f"Initializing Whisper model ({model_size})...")
        self.model = whisper.load_model(model_size)

    def transcribe(self, audio_path: str, max_duration: float = 30.0) -> List[Dict]:
        result = self.model.transcribe(audio_path, word_timestamps=True)
        words: List[Dict] = []
        for segment in result.get("segments", []):
            for w in segment.get("words", []):
                words.append(
                    {
                        "word": w["word"].strip(),
                        "start": max(0.0, min(max_duration, w["start"])),
                        "end": max(0.0, min(max_duration, w["end"])),
                    }
                )
        return words

    def generate_ass(
        self,
        words: List[Dict],
        hook_title: str = "",
        ass_path: str = "",
        aspect_ratio: str = "9:16",
    ) -> None:
        """Compile word timestamps into clean ASS subtitles scaled to the target aspect ratio."""
        res_x, res_y, font_size, margin_v = _ASPECT_METRICS.get(aspect_ratio, _ASPECT_METRICS["9:16"])

        header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {res_x}
PlayResY: {res_y}
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Subtitle,DejaVu Sans,{font_size},&H00FFFFFF,&H0000FF66,&H00000000,&H90000000,-1,0,0,0,100,100,0,0,1,6,2,2,60,60,{margin_v},1
Style: Hook,DejaVu Sans,{font_size},&H0000FFFF,&H00000000,&H00000000,&HA0000000,-1,0,0,0,100,100,1,0,1,6,3,8,40,40,45,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
        events: List[str] = []
        clean_hook = (hook_title or "").strip()
        if clean_hook:
            events.append(
                f"Dialogue: 1,0:00:00.00,0:00:04.50,Hook,,0,0,0,,{{\\an8\\bord6\\shad3\\c&H0000FFFF&}}{clean_hook}"
            )

        chunk_size = 3
        chunks = [words[i : i + chunk_size] for i in range(0, len(words), chunk_size)]
        for chunk in chunks:
            if not chunk:
                continue
            for active_idx, active_w in enumerate(chunk):
                w_start = active_w["start"]
                w_end = max(active_w["end"], w_start + 0.25)
                text_parts = []
                for j, w in enumerate(chunk):
                    rw = w["word"].strip().upper()
                    if not rw:
                        continue
                    if j == active_idx:
                        text_parts.append(
                            f"{{\\c&H0000FF66&\\fscx108\\fscy108}}{rw}{{\\c&H00FFFFFF&\\fscx100\\fscy100}}"
                        )
                    else:
                        text_parts.append(f"{{\\c&H00FFFFFF&}}{rw}")
                line_text = " ".join(text_parts)
                events.append(
                    f"Dialogue: 0,{self._format_time(w_start)},{self._format_time(w_end)},Subtitle,,0,0,0,,{{\\an2\\bord6\\shad2}}{line_text}"
                )

        with open(ass_path, "w", encoding="utf-8") as f:
            f.write(header + "\n".join(events) + "\n")

    def _format_time(self, seconds: float) -> str:
        h = int(seconds // 3600)
        m = int((seconds % 3600) // 60)
        s = int(seconds % 60)
        cs = int(round((seconds - int(seconds)) * 100))
        if cs >= 100:
            cs = 99
        return f"{h}:{m:02d}:{s:02d}.{cs:02d}"

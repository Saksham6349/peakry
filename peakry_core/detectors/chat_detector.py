import re
import json
from pathlib import Path
from typing import List, Dict

class ChatSpamDetector:
    """
    Detects viral hype moments by analyzing chat velocity and spam frequency
    (e.g., bursts of 'W', 'L', 'LOL', '💀', 'OMEGALUL', 'KEKW', 'WHAT').
    """
    SPAM_PATTERNS = [
        re.compile(r"\b(w|W)\b"),
        re.compile(r"\b(l|L)\b"),
        re.compile(r"(lol|lmao|dead|skull|bro|nah|wild)", re.IGNORECASE),
        re.compile(r"[💀😭🔥😱🤬]")
    ]

    def __init__(self, window_size_sec: float = 15.0):
        self.window_size_sec = window_size_sec

    def parse_chat_messages(self, chat_data: List[Dict]) -> List[Dict]:
        """
        Parses messages with timestamp and content, computing rolling hype density.
        chat_data format: [{'time_in_seconds': float, 'message': str}, ...]
        """
        if not chat_data:
            return []

        # Find max timestamp
        max_time = max(m.get("time_in_seconds", 0) for m in chat_data)
        bins = int(max_time // self.window_size_sec) + 1
        density = [0] * bins

        for msg in chat_data:
            t = msg.get("time_in_seconds", 0)
            text = msg.get("message", "")
            bin_idx = int(t // self.window_size_sec)
            
            # Weight spam matches
            weight = 1
            for pattern in self.SPAM_PATTERNS:
                if pattern.search(text):
                    weight += 2
            if bin_idx < len(density):
                density[bin_idx] += weight

        # Identify top hype windows
        indexed_density = [(i * self.window_size_sec, count) for i, count in enumerate(density)]
        indexed_density.sort(key=lambda x: x[1], reverse=True)

        highlights = []
        for start_time, score in indexed_density[:10]:
            if score > 0:
                highlights.append({
                    "start": start_time,
                    "end": start_time + self.window_size_sec,
                    "score": score,
                    "reason": "chat_velocity_spike"
                })
        return highlights

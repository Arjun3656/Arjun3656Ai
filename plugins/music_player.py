"""Audio-only music playback and transport controls."""
from __future__ import annotations

import re
from pathlib import Path, PureWindowsPath


PLUGIN = {
    "name": "music_player",
    "description": (
        "Plays music or audio without taking over the HUD video display. Accepts "
        "local audio file paths, direct audio URLs, YouTube links, and search "
        "terms. Can pause, resume, stop, mute, unmute, set volume from 0 to 100, "
        "and seek to a position in seconds. Use for music/audio playback and its "
        "controls; use video_player for videos shown on the HUD."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "enum": ["play", "pause", "resume", "stop", "mute", "unmute", "volume", "seek"],
                "description": "Playback operation. Use 'play' by default when a source is given.",
            },
            "source": {
                "type": "STRING",
                "description": "Local file path, direct audio URL, YouTube link, or music search phrase.",
            },
            "volume": {
                "type": "INTEGER",
                "description": "Volume from 0 to 100 for the 'volume' action.",
            },
            "position_seconds": {
                "type": "NUMBER",
                "description": "Position in seconds for the 'seek' action.",
            },
        },
        "required": ["action"],
    },
}


_YOUTUBE = re.compile(r"(?:youtube\.com/|youtu\.be/)", re.IGNORECASE)


def _local_file(source: str) -> str:
    cleaned = (source or "").strip().strip('"').strip("'")
    try:
        path = Path(cleaned).expanduser()
        if path.is_file():
            return str(path)
    except (OSError, ValueError):
        pass
    return ""


def _resolve_audio(source: str) -> tuple[str, str]:
    try:
        import yt_dlp
    except ImportError:
        return "", "YouTube playback needs yt-dlp. Install it with: pip install yt-dlp"

    query = source if _YOUTUBE.search(source) else f"ytsearch1:{source}"
    try:
        options = {
            "quiet": True,
            "no_warnings": True,
            "skip_download": True,
            "noplaylist": True,
            "format": "bestaudio/best",
        }
        with yt_dlp.YoutubeDL(options) as downloader:
            info = downloader.extract_info(query, download=False)
        if info and info.get("entries"):
            entries = [item for item in info["entries"] if item and not item.get("is_live")]
            info = entries[0] if entries else None
        if info and info.get("is_live"):
            return "", "That source is a live stream, which the music player cannot play."
        if not info:
            return "", "No audio source was found."
        url = info.get("url")
        if not url:
            formats = [item for item in (info.get("formats") or [])
                       if item.get("url") and item.get("acodec") not in (None, "none")]
            if formats:
                url = max(formats, key=lambda item: item.get("abr") or 0).get("url")
        return (url or ""), (info.get("title") or source)
    except Exception as error:
        return "", f"Audio could not be resolved: {error}"


def run(parameters: dict, player=None, session_memory=None) -> str:
    params = parameters or {}
    action = str(params.get("action") or "play").strip().lower()
    source = str(params.get("source") or "").strip()
    if player is None:
        return "There is no audio player available."

    if action == "play":
        if not source:
            return "What audio should I play?"
        local = _local_file(source)
        if local:
            player.play_music(local, Path(local).name)
            return f"Playing {Path(local).name}."
        if Path(source).is_absolute() or PureWindowsPath(source).is_absolute():
            return f"I can't access '{source}' as a local audio file."
        if source.lower().startswith(("http://", "https://", "file://")) and not _YOUTUBE.search(source):
            player.play_music(source, source.rsplit("/", 1)[-1][:60])
            return "Playing the audio URL."
        url, result = _resolve_audio(source)
        if not url:
            return result
        player.play_music(url, result)
        return f"Playing {result}."

    if action not in ("pause", "resume", "stop", "mute", "unmute", "volume", "seek"):
        return "That music player action is not supported."
    if not hasattr(player, "control_music"):
        return "Music controls are not available in this display."

    value = None
    if action == "volume":
        try:
            value = int(params.get("volume"))
        except (TypeError, ValueError):
            return "Give me a volume from 0 to 100."
        if not 0 <= value <= 100:
            return "Volume must be between 0 and 100."
    elif action == "seek":
        try:
            value = max(0, int(float(params.get("position_seconds")) * 1000))
        except (TypeError, ValueError):
            return "Give me a seek position in seconds."

    player.control_music(action, value)
    if action == "volume":
        return f"Set music volume to {value} percent."
    if action == "seek":
        return f"Moved playback to {value // 1000} seconds."
    return {
        "pause": "Paused the music.",
        "resume": "Resumed the music.",
        "stop": "Stopped the music.",
        "mute": "Muted the music.",
        "unmute": "Turned the music volume on.",
    }[action]
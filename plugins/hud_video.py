"""Plugin entry point for playing video in the avatar's HUD area."""

from actions.video_player import video_player as _video_player


PLUGIN = {
    "name": "video_player",
    "description": (
        "Plays a video on the assistant's own display, where the avatar normally "
        "is, and pauses, resumes, seeks, adjusts volume, or mutes it. Use whenever the user wants to "
        "watch something on screen: a local video file, direct video URL, YouTube "
        "link, a 'yt:' search phrase, or a description to search YouTube for. "
        "The HUD also has buttons for opening a local file or entering a URL. "
        "Trigger phrases include "
        "'play the new Dune trailer', 'play C:/Videos/clip.mp4', 'put that "
        "YouTube video on screen', 'stop the video', 'turn the sound on', and "
        "'mute it'. Video always starts muted; only unmute when the user asks. "
        "For pause, resume, volume, or seek requests, control the video already "
        "playing instead of opening another source. Volume is 0-100 and seek is "
        "in seconds. "
        "A Windows drive path must be accessible to this app. If the result is "
        "status=opening, say briefly that you are putting it on the display and "
        "do not call the tool again. Do not use a browser or a transcript tool "
        "for HUD playback."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "enum": ["play", "stop", "mute", "unmute", "pause", "resume", "volume", "seek"],
                "description": (
                    "'play' to open a source (default), 'stop' to close it, "
                    "'pause' or 'resume' playback, 'volume' to set 0-100, "
                    "'seek' to jump to a time in seconds, or 'mute'/'unmute'."
                ),
            },
            "source": {
                "type": "STRING",
                "description": (
                    "For play: pass the local file path, direct video URL, YouTube "
                    "link, or search phrase the user gave."
                ),
            },
            "volume": {
                "type": "INTEGER",
                "description": "Volume level from 0 to 100 when action is 'volume'.",
            },
            "position_seconds": {
                "type": "NUMBER",
                "description": "Playback position in seconds when action is 'seek'.",
            },
        },
        "required": ["action"],
    },
}


def run(parameters: dict, player=None, session_memory=None) -> str:
    """Reuse the existing HUD video workflow; it owns resolution and playback."""
    try:
        return _video_player(
            parameters=parameters,
            player=player,
            session_memory=session_memory,
        )
    except Exception as e:
        return f"Sir, HUD video failed: {e}"
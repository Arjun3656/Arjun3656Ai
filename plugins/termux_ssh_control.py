"""
JARVIS plugin — control a Termux phone over SSH.

Termux:API commands run on the phone. This plugin uses the SSH protocol with
password authentication, validates commands before sending them, and rejects
unknown phone host keys.

Set the phone host, SSH port, Termux username and password in JARVIS Plugin
Settings. The password is saved in the app's plugin settings file. Do not share
that file: its contents, including the password, are stored as readable text.
"""
from __future__ import annotations

import ipaddress
import os
import re
import shlex
import socket
import time
from typing import Optional

_TIMEOUT = 10
_STDOUT_LIMIT = 4000
_STDERR_LIMIT = 1200
_TEXT_LIMIT = 1000

_HOST_LABEL = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?$")
_USER = re.compile(r"^[A-Za-z_][A-Za-z0-9_.-]{0,31}$")
_PHONE = re.compile(r"^\+?[0-9][0-9 ()-]{2,24}$")
_PACKAGE = re.compile(r"^[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)+$")
_ACTIONS = [
    "battery", "storage", "wifi", "brightness", "volume", "notification",
    "vibrate", "clipboard_get", "clipboard_set", "media", "call", "sms",
    "open_app", "command",
]

PLUGIN = {
    "name": "termux_ssh_control",
    "description": (
        "Control a configured Android phone over SSH using Termux and Termux:API. "
        "The user can ask in ordinary language; infer their intent and call this "
        "tool with the matching action and required arguments. For example, map "
        "'how much battery is left?' to battery, 'turn the brightness down to 80' "
        "to brightness with level 80, 'set music volume to 8' to volume, 'copy "
        "this text to my phone' to clipboard_set, 'open YouTube' to open_app with "
        "package_name com.google.android.youtube, or 'call +15551234567' to call. "
        "For any other request, translate the requested task into an appropriate "
        "Termux/Linux shell command and use the command action; the user should not "
        "need to write shell syntax. Commands run as the configured Termux user and "
        "can change or delete phone data. Before destructive, irreversible, "
        "privacy-sensitive, or externally visible commands, explain the effect and "
        "obtain clear user confirmation. Never add actions beyond what was asked. "
        "Supported operations are battery, storage, Wi-Fi, brightness, volume, "
        "notifications, vibration, clipboard, media playback, calls, SMS, opening "
        "installed apps, and general Termux/Linux commands. For open_app use the "
        "Android package ID, not a guessed shell command; ask which app if unclear. "
        "Configure host, port, Termux username and SSH "
        "password in JARVIS Plugin Settings. Password is stored in readable form "
        "in the app config file. Requires Termux:API and sshd on the phone, "
        "Paramiko installed, and the phone host key already trusted in the user's "
        "SSH known_hosts file. Do not use commands to bypass Android permissions, "
        "security controls, or another person's access restrictions."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "enum": _ACTIONS,
                "description": (
                    "Use a direct action when it matches. Otherwise choose command and "
                    "generate a Termux/Linux command to perform only the user's requested "
                    "task. Do not ask the user to write shell syntax. Obtain confirmation "
                    "before destructive, irreversible, privacy-sensitive, or externally "
                    "visible commands."
                ),
            },
            "host": {
                "type": "STRING",
                "description": "Phone IP or hostname; otherwise use the saved Settings value or TERMUX_SSH_HOST.",
            },
            "port": {
                "type": "INTEGER",
                "description": "SSH port 1-65535; defaults to the saved value or 8022.",
            },
            "user": {
                "type": "STRING",
                "description": "Termux SSH username; otherwise use the saved Settings value or TERMUX_SSH_USER.",
            },
            "level": {
                "type": "INTEGER",
                "description": "Brightness 0-255 or volume 0-15.",
            },
            "stream": {
                "type": "STRING",
                "enum": ["alarm", "call", "music", "notification", "ring", "system"],
                "description": "Volume stream; defaults to music.",
            },
            "title": {
                "type": "STRING",
                "description": "Notification title.",
            },
            "text": {
                "type": "STRING",
                "description": "Notification or clipboard text.",
            },
            "duration_ms": {
                "type": "INTEGER",
                "description": "Vibration duration 1-10000 ms; defaults to 500.",
            },
            "media_action": {
                "type": "STRING",
                "enum": ["play", "pause", "resume", "stop"],
                "description": "Termux media-player operation.",
            },
            "media_file": {
                "type": "STRING",
                "description": "Phone-side audio path; required for media_action=play.",
            },
            "phone_number": {
                "type": "STRING",
                "description": "Phone number for a call or SMS.",
            },
            "package_name": {
                "type": "STRING",
                "description": "Android package ID of an installed app (for example com.google.android.youtube). Required for open_app.",
            },
            "message": {
                "type": "STRING",
                "description": "SMS text.",
            },
            "command": {
                "type": "STRING",
                "description": (
                    "Termux/Linux shell command generated from the user's natural-language "
                    "request. Used only with action=command. Runs on the configured phone "
                    "as the configured Termux user. Ask first before destructive, "
                    "irreversible, privacy-sensitive, or externally visible operations."
                ),
            },
        },
        "required": ["action"],
    },
}


def _settings() -> dict:
    from memory.config_manager import get_plugin_config

    return get_plugin_config("termux_ssh_control")


def _text(value, label: str, limit: int = _TEXT_LIMIT) -> str:
    if not isinstance(value, str):
        raise ValueError(label + " must be text.")
    value = value.strip()
    if not value or len(value) > limit or "\x00" in value:
        raise ValueError(label + " must be non-empty and no longer than "
                         + str(limit) + " characters.")
    return value


def _password(value) -> str:
    if not isinstance(value, str) or not value or len(value) > 1024 or "\x00" in value:
        raise ValueError("SSH password must be non-empty and at most 1024 characters.")
    return value


def _host(value) -> str:
    host = _text(value, "Phone host", 253)
    if any(char in host for char in "/\\@#%") or host.startswith("-"):
        raise ValueError("Phone host contains invalid characters.")
    try:
        return str(ipaddress.ip_address(host))
    except ValueError:
        if ":" in host or not all(
            _HOST_LABEL.fullmatch(label) for label in host.rstrip(".").split(".")
        ):
            raise ValueError("Phone host must be a hostname or IP address.")
        return host.rstrip(".")


def _integer(value, label: str, low: int, high: int, default=None) -> int:
    if value is None and default is not None:
        value = default
    if isinstance(value, bool):
        raise ValueError(label + " must be from " + str(low) + " to " + str(high) + ".")
    try:
        result = int(value)
    except (TypeError, ValueError):
        raise ValueError(label + " must be from " + str(low) + " to " + str(high) + ".")
    if str(result) != str(value).strip() or not low <= result <= high:
        raise ValueError(label + " must be from " + str(low) + " to " + str(high) + ".")
    return result


def _connection(parameters: dict) -> tuple[str, int, str, str]:
    saved = _settings()
    host = _host(parameters.get("host") or saved.get("host") or os.environ.get("TERMUX_SSH_HOST", ""))
    raw_port = parameters.get("port")
    if raw_port in (None, ""):
        raw_port = saved.get("port") or os.environ.get("TERMUX_SSH_PORT", "8022")
    port = _integer(raw_port, "SSH port", 1, 65535)
    user = _text(
        parameters.get("user") or saved.get("user") or os.environ.get("TERMUX_SSH_USER", ""),
        "Termux username", 32,
    )
    if not _USER.fullmatch(user):
        raise ValueError("Termux username contains invalid characters.")

    password = parameters.get("password")
    if password is None:
        password = saved.get("password") or os.environ.get("TERMUX_SSH_PASSWORD", "")
    password = _password(password)
    return host, port, user, password


def _shell_command(value) -> str:
    if not isinstance(value, str):
        raise ValueError("Generated phone command must be text.")
    command = value.strip()
    if not command or len(command) > 2000 or "\x00" in command:
        raise ValueError("Generated phone command must be 1-2000 characters.")
    return command


def _phone_command(parameters: dict) -> tuple[list[str], str]:
    action = parameters.get("action")
    if action == "battery":
        return ["termux-battery-status"], "Phone battery status retrieved."
    if action == "storage":
        return ["df", "-h"], "Phone storage status retrieved."
    if action == "wifi":
        return ["termux-wifi-connectioninfo"], "Phone Wi-Fi information retrieved."
    if action == "brightness":
        return ["termux-brightness", str(_integer(parameters.get("level"), "Brightness", 0, 255))], "Phone brightness adjusted."
    if action == "volume":
        stream = parameters.get("stream", "music")
        if stream not in ("alarm", "call", "music", "notification", "ring", "system"):
            raise ValueError("Volume stream is not supported.")
        return [
            "termux-volume", stream,
            str(_integer(parameters.get("level"), "Volume", 0, 15)),
        ], "Phone volume adjusted."
    if action == "notification":
        return [
            "termux-notification", "--title",
            _text(parameters.get("title"), "Notification title", 100),
            "--content", _text(parameters.get("text"), "Notification text"),
        ], "Phone notification sent."
    if action == "vibrate":
        duration = _integer(parameters.get("duration_ms"), "Vibration duration", 1, 10000, 500)
        return ["termux-vibrate", "-d", str(duration)], "Phone vibration triggered."
    if action == "clipboard_get":
        return ["termux-clipboard-get"], "Phone clipboard retrieved."
    if action == "clipboard_set":
        return ["termux-clipboard-set", _text(parameters.get("text"), "Clipboard text")], "Phone clipboard updated."
    if action == "media":
        media_action = parameters.get("media_action")
        if media_action not in ("play", "pause", "resume", "stop"):
            raise ValueError("Media action must be play, pause, resume, or stop.")
        command = ["termux-media-player", media_action]
        if media_action == "play":
            command.append(_text(parameters.get("media_file"), "Phone-side media path", 1024))
        return command, "Phone media player " + media_action + " command sent."
    if action in ("call", "sms"):
        number = _text(parameters.get("phone_number"), "Phone number", 25)
        if not _PHONE.fullmatch(number) or sum(c.isdigit() for c in number) < 3:
            raise ValueError("Phone number has an invalid format.")
        if action == "call":
            return ["termux-telephony-call", number], "Phone call initiated."
        message = _text(parameters.get("message"), "SMS message", 1600)
        return ["termux-sms-send", "-n", number, message], "SMS sent."
    raise ValueError("Action is not supported.")


def _open_app_command(parameters: dict) -> tuple[list[str], str]:
    package = _text(parameters.get("package_name"), "Android package name", 255)
    if not _PACKAGE.fullmatch(package):
        raise ValueError("Android package name is invalid.")
    return [
        "am", "start",
        "-a", "android.intent.action.MAIN",
        "-c", "android.intent.category.LAUNCHER",
        "-p", package,
    ], "Phone app launch requested."


def _run_ssh(
    parameters: dict,
    remote_argv: list[str] | None = None,
    command_text: Optional[str] = None,
) -> tuple[int, str, str]:
    try:
        import paramiko
    except ImportError as exc:
        raise RuntimeError("SSH password support requires Paramiko; install project requirements.") from exc

    host, port, user, password = _connection(parameters)
    client = paramiko.SSHClient()
    client.load_system_host_keys()
    client.set_missing_host_key_policy(paramiko.RejectPolicy())
    if command_text is not None:
        remote_command = _shell_command(command_text)
    elif remote_argv is not None:
        remote_command = " ".join(shlex.quote(arg) for arg in remote_argv)
    else:
        raise ValueError("A phone command is required.")
    started = time.monotonic()
    try:
        client.connect(
            hostname=host,
            port=port,
            username=user,
            password=password,
            timeout=3,
            banner_timeout=3,
            auth_timeout=3,
            allow_agent=False,
            look_for_keys=False,
        )
        remaining = max(0.1, _TIMEOUT - (time.monotonic() - started))
        _stdin, stdout, stderr = client.exec_command(
            remote_command, timeout=remaining, get_pty=False,
        )
        channel = stdout.channel
        out = bytearray()
        err = bytearray()
        while True:
            while channel.recv_ready():
                chunk = channel.recv(4096)
                if len(out) < _STDOUT_LIMIT:
                    out.extend(chunk[:_STDOUT_LIMIT - len(out)])
            while channel.recv_stderr_ready():
                chunk = channel.recv_stderr(4096)
                if len(err) < _STDERR_LIMIT:
                    err.extend(chunk[:_STDERR_LIMIT - len(err)])
            if channel.exit_status_ready() and not channel.recv_ready() and not channel.recv_stderr_ready():
                break
            if time.monotonic() - started >= _TIMEOUT:
                raise TimeoutError("SSH command timed out after 10 seconds.")
            time.sleep(0.02)
        return (
            channel.recv_exit_status(),
            bytes(out).decode("utf-8", errors="replace"),
            bytes(err).decode("utf-8", errors="replace"),
        )
    finally:
        client.close()


def _clip(text: str, limit: int) -> str:
    text = text.strip()
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"


def _show(player, action: str, detail: str) -> None:
    if player:
        try:
            player.show_content("PHONE — " + action.upper(), detail)
        except Exception:
            pass


def _test_connection(values: dict) -> tuple[bool, str]:
    try:
        code, _stdout, stderr = _run_ssh(values, ["true"])
        if code == 0:
            return True, "SSH connection verified."
        return False, _clip(stderr or "Connection failed with exit code " + str(code) + ".", 240)
    except TimeoutError:
        return False, "SSH connection test timed out."
    except Exception as exc:
        try:
            import paramiko
        except ImportError:
            return False, "Paramiko is not installed. Install project requirements and restart JARVIS."

        if isinstance(exc, paramiko.AuthenticationException):
            return False, (
                "Phone reached, but SSH rejected the username/password. In Termux run "
                "'whoami' to confirm the username and 'passwd' to set its SSH password."
            )
        if isinstance(exc, paramiko.BadHostKeyException):
            return False, (
                "Phone host key changed from the trusted key. Verify the phone identity "
                "before updating its entry in ~/.ssh/known_hosts."
            )
        if isinstance(exc, paramiko.SSHException):
            message = str(exc)
            if "not found in known_hosts" in message or "not found in host keys" in message:
                return False, (
                    "Phone host key is not trusted yet. First connect with "
                    "'ssh -p PORT USER@HOST' from a terminal, verify the fingerprint, "
                    "and accept it; then test again."
                )
            return False, "SSH protocol error: " + _clip(message, 220)
        if isinstance(exc, (socket.timeout, TimeoutError)):
            return False, "SSH timed out. Check the phone IP, Wi-Fi, port 8022, and that sshd is running."
        if isinstance(exc, OSError):
            detail = str(exc).lower()
            if "refused" in detail:
                return False, "Connection refused. Check the SSH port and run 'sshd -p 8022' in Termux."
            if "unreachable" in detail or "network is down" in detail:
                return False, "Phone is unreachable. Check that both devices are on the same Wi-Fi and verify its IP."
        return False, _clip(str(exc) or exc.__class__.__name__, 240)


PLUGIN_SETTINGS = {
    "namespace": "termux_ssh_control",
    "title": "ANDROID PHONE — SSH",
    "fields": [
        {
            "key": "host",
            "label": "Phone IP address",
            "type": "text",
            "placeholder": "e.g. 192.168.1.42",
            "default": "",
        },
        {
            "key": "port",
            "label": "SSH port",
            "type": "text",
            "placeholder": "8022",
            "default": "8022",
        },
        {
            "key": "user",
            "label": "Termux username (from whoami)",
            "type": "text",
            "placeholder": "e.g. u0_a123",
            "default": "",
        },
        {
            "key": "password",
            "label": "Termux SSH password (saved in local config)",
            "type": "password",
            "placeholder": "Enter SSH password",
            "default": "",
        },
    ],
    "action": {
        "label": "TEST SSH CONNECTION",
        "run": _test_connection,
    },
}


def run(parameters: dict, player=None, session_memory=None) -> str:
    """Run a validated Termux command and return a concise spoken result."""
    try:
        if not isinstance(parameters, dict):
            return "Sir, phone control needs operation parameters."
        action = parameters.get("action")
        if action not in _ACTIONS:
            return "Sir, that phone action is not supported."

        if action == "open_app":
            remote_argv, spoken = _open_app_command(parameters)
            code, stdout, stderr = _run_ssh(parameters, remote_argv)
        elif action == "command":
            command_text = _shell_command(parameters.get("command"))
            spoken = "Phone command completed."
            code, stdout, stderr = _run_ssh(
                parameters, command_text=command_text,
            )
        else:
            remote_argv, spoken = _phone_command(parameters)
            code, stdout, stderr = _run_ssh(parameters, remote_argv)
        if (
            action == "open_app"
            and code == 0
            and re.search(r"(?im)^\s*(?:error|exception)\b", stdout)
        ):
            code, stderr = 1, stdout
        if code:
            error = _clip(stderr or "OpenSSH exited with status " + str(code) + ".", 240)
            _show(player, str(action), error)
            if action == "open_app":
                return "Sir, Android could not launch that app: " + error
            return "Sir, the phone SSH command failed: " + error

        detail = stdout or "Completed with no output."
        _show(player, str(action), detail)
        if not player and action in ("battery", "storage", "wifi", "clipboard_get", "command"):
            return _clip(detail, 300)
        return spoken
    except TimeoutError:
        return "Sir, the phone SSH command timed out after 10 seconds."
    except (ValueError, RuntimeError) as exc:
        return "Sir, phone control could not run: " + str(exc)
    except Exception as exc:
        return "Sir, phone control failed: " + str(exc)

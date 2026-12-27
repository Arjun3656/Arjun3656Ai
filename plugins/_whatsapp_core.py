"""Placeholder implementation for the WhatsApp core module.

This file provides minimal stubs that satisfy the imports and method
calls in `whatsapp_call.py`.  It does **not** implement the
functionality of actually opening WhatsApp or placing a call – that
requires OS‑specific automation or Playwright access which is beyond
this sandbox.  The stubs simply log the actions and return values that
allow the plugin to be loaded without errors.

If you want the real WhatsApp functionality you must replace this
module with the full implementation that interfaces with the desktop
client, macOS Accessibility API or WhatsApp Web via Playwright.
"""

import logging
from dataclasses import dataclass
from typing import Tuple, Optional

# Namespace for configuration settings
NS = "whatsapp"

# Exception class used by the plugin
class Unsupported(Exception):
    """Raised when an action is not supported by the transport."""
    pass

# Basic configuration that the plugin expects
CFG = {
    "transport": "auto",          # 'auto', 'desktop', or 'web'
    "app_name": "WhatsApp",       # Desktop app name
    "verify_contact": True,
    "launch_wait": "8",          # seconds as string
    "search_wait": "4",          # seconds as string
}

# Simple logger to keep the activity visible
logger = logging.getLogger("whatsapp_core")
logger.setLevel(logging.INFO)


# ---- Core functions used by the plugin ---------------------------------

def cfg() -> dict:
    """Return the configuration dictionary."""
    return CFG.copy()


def choose(conf: dict) -> Tuple[Optional[type], Optional[str]]:
    """Return a transport class based on the config.

    The placeholder returns a DummyTransport for any transport setting
    so the plugin can be loaded and tested without OS‑specific code.
    Real implementations would check 'auto', 'desktop', or 'web'.
    """
    # In stub mode, always return DummyTransport so the plugin doesn't
    # immediately reject.  Real transports would be selected here based
    # on conf.get("transport") in ("auto", "desktop", "web").
    return (DummyTransport, None)


def get(conf: dict) -> Tuple[Optional[object], str]:
    """Return an instance of the chosen transport.

    This stub creates a ``DummyTransport`` instance for 'desktop'
    transport and otherwise indicates failure.
    """
    cls, error = choose(conf)
    if cls is None:
        return (None, error or "Unknown transport")
    return (cls(), "")


def names_match(name: str, raw_title: str) -> bool:
    """Pretend that any name matches.

    The plugin uses this to confirm that the conversation opened is
    the one requested.  For the stub we assume a match.
    """
    return True


# ---- Dummy transport implementation ------------------------------------
@dataclass
class DummyChat:
    raw_title: str = "Dummy Chat"
    def name(self, contact: str) -> str:
        return contact

class DummyTransport:
    """A minimal transport that mimics the interface of the real one."""

    def focus(self) -> None:
        logger.info("[DummyTransport] focus() called – no-op.")

    def current_chat(self) -> Optional[DummyChat]:
        # No active chat in the stub
        return None

    def open_chat(self, contact: str, conf: dict, before: str = ""):
        logger.info(f"[DummyTransport] open_chat('{contact}') – returning DummyChat.")
        return DummyChat(raw_title=contact)

    def press_call(self, chat: DummyChat, call_type: str):
        logger.info(f"[DummyTransport] press_call('{chat.raw_title}', '{call_type}') – pretend success.")
        # Pretend the call button exists and the call can be placed
        return (True, "pressed")


# Provide a placeholder for tests and diagnostics

def transports_for_diagnosis(conf: dict) -> list:
    """Return a list with a single DummyTransport for diagnostic purposes."""
    return [DummyTransport]

# The module exposes the names expected by the plugin
__all__ = [
    "cfg",
    "choose",
    "get",
    "names_match",
    "transports_for_diagnosis",
]

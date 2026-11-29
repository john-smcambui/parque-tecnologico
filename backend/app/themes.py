"""Cores da interface: tema padrão (login e quem não personalizou), paletas prontas e validação.

Cada usuário escolhe as próprias cores em "Minhas preferências" (users.preferences -> "theme").
"""
import re

from .deps import err

DEFAULT_THEME = {"brand": "#4f46e5", "accent": "#22d3ee", "base": "#0f172a", "surface": "#1e293b",
                 "line": "#334155", "ink": "#f1f5f9", "mute": "#94a3b8"}
PRESETS = {
    "Escuro (padrão)": DEFAULT_THEME,
    "Claro": {"brand": "#4f46e5", "accent": "#0891b2", "base": "#f1f5f9", "surface": "#ffffff",
              "line": "#cbd5e1", "ink": "#0f172a", "mute": "#64748b"},
}
HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


def clean_theme(theme: dict) -> dict:
    """Valida as 7 cores (#RRGGBB) e devolve em minúsculas."""
    out = {}
    for k in DEFAULT_THEME:
        v = str(theme.get(k) or "")
        if not HEX.match(v):
            raise err(422, "invalid_color", f"Cor inválida em '{k}': use o formato #RRGGBB.")
        out[k] = v.lower()
    return out

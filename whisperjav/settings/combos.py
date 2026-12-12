"""
Ensemble pass1+pass2 combos for WhisperJAV.

Stores named "combo" configurations (a complete pass1 + pass2 + merge
setup captured from the Ensemble tab) as individual JSON files in a
platform-specific combos directory, alongside the presets directory.

Storage layout:
    %APPDATA%/WhisperJAV/combos/   (Windows)
    ~/Library/Application Support/WhisperJAV/combos/   (macOS)
    ~/.config/WhisperJAV/combos/    (Linux)

Each file:  <sanitized-name>.json

Unlike presets, a combo is stored verbatim from the frontend: the backend
adds only metadata (name, schema_version, timestamps) and does no field
mapping or content validation beyond requiring a dict.
"""

import json
import logging
import re
import time
from pathlib import Path
from typing import Dict, List, Optional

from .gui_settings import get_gui_settings_path

logger = logging.getLogger(__name__)

# Maximum length for a combo name (before sanitization)
_MAX_NAME_LENGTH = 80

# Combo schema version
COMBO_SCHEMA_VERSION = "1.0.0"


def get_combos_dir() -> Path:
    """Return the platform-specific combos directory.

    Derived from the GUI settings path — same parent, ``combos/`` subdirectory.
    """
    return get_gui_settings_path().parent / "combos"


def _sanitize_filename(name: str) -> str:
    """Convert a human-readable combo name into a safe filename stem.

    Same rules as the preset sanitizer in presets.py.
    """
    name = name.strip()
    # Replace filesystem-unsafe characters: \ / : * ? " < > |
    name = re.sub(r'[\\/:*?"<>|]', '_', name)
    # Collapse whitespace and underscores
    name = re.sub(r'[\s_]+', ' ', name).strip()
    # Truncate
    name = name[:_MAX_NAME_LENGTH]
    # Fallback
    if not name:
        name = "combo"
    return name


def _combo_path(name: str) -> Path:
    """Return the full path for a combo with the given name."""
    return get_combos_dir() / f"{_sanitize_filename(name)}.json"


def list_combos() -> List[Dict]:
    """List all saved combos.

    Returns a list of dicts with summary info (name, created_at, updated_at)
    sorted by name.  Returns an empty list if the directory doesn't exist.
    """
    combos_dir = get_combos_dir()
    if not combos_dir.exists():
        return []

    result = []
    for path in sorted(combos_dir.glob("*.json")):
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict) or "name" not in data:
                logger.warning("Skipping invalid combo file: %s", path.name)
                continue
            result.append({
                "name": data["name"],
                "created_at": data.get("created_at", ""),
                "updated_at": data.get("updated_at", ""),
            })
        except (json.JSONDecodeError, OSError) as exc:
            logger.warning("Failed to read combo %s: %s", path.name, exc)

    return result


def load_combo(name: str) -> Optional[Dict]:
    """Load a combo by name.

    Returns the full combo dict, or None if not found / corrupt.
    """
    path = _combo_path(name)
    if not path.exists():
        logger.warning("Combo not found: %s", path)
        return None

    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict) or "name" not in data:
            logger.warning("Invalid combo structure in %s", path)
            return None
        return data
    except (json.JSONDecodeError, OSError) as exc:
        logger.warning("Failed to load combo %s: %s", name, exc)
        return None


def save_combo(name: str, data: Dict) -> bool:
    """Save a combo.

    *data* is the combo payload as sent by the frontend (pass1, pass2,
    merge_strategy, serial_mode, ...); it is stored verbatim.  The ``name``
    key is set/overridden to *name*.  Timestamps are managed automatically.

    Uses atomic write (.tmp -> rename) for crash safety.
    Returns True on success.
    """
    if not name or not name.strip():
        logger.error("Cannot save combo with empty name")
        return False
    if not isinstance(data, dict):
        logger.error("Cannot save combo %s: data is not a dict", name)
        return False

    path = _combo_path(name)

    try:
        combos_dir = get_combos_dir()
        combos_dir.mkdir(parents=True, exist_ok=True)

        # Set metadata
        now = time.strftime("%Y-%m-%dT%H:%M:%S")
        data["name"] = name.strip()
        data["schema_version"] = COMBO_SCHEMA_VERSION
        data["updated_at"] = now
        if "created_at" not in data:
            # Preserve original creation time on update
            existing = load_combo(name)
            if existing and "created_at" in existing:
                data["created_at"] = existing["created_at"]
            else:
                data["created_at"] = now

        # Atomic write with junction-safe fallback (#309)
        from .gui_settings import atomic_write_json
        atomic_write_json(path, data, logger_=logger)

        logger.debug("Combo saved: %s -> %s", name, path)
        return True

    except Exception as exc:
        logger.error("Failed to save combo %s: %s", name, exc)
        # Clean up tmp
        tmp_path = path.with_suffix(".json.tmp") if 'path' in dir() else None
        if tmp_path and tmp_path.exists():
            try:
                tmp_path.unlink()
            except Exception:
                pass
        return False


def delete_combo(name: str) -> bool:
    """Delete a combo by name.  Returns True if deleted, False otherwise."""
    path = _combo_path(name)
    if not path.exists():
        logger.warning("Cannot delete combo — not found: %s", name)
        return False

    try:
        path.unlink()
        logger.debug("Combo deleted: %s", name)
        return True
    except Exception as exc:
        logger.error("Failed to delete combo %s: %s", name, exc)
        return False

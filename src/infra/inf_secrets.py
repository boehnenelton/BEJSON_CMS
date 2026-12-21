# Domains: [global, python, data_bejson, branding, libraries_104]
"""
Tier 2 Infrastructure: Unified Secrets Adapter (`ENV:` / `secureenv_file.json`).

Cross-platform fallback order:
1. `os.environ`
2. `$DEFINITIONS_FILE` -> `SECUREENV_FILE`
3. Platform home `~/.env/secure/secureenv_file.json` or Android `/storage/emulated/0/.env/secure/secureenv_file.json`
"""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Optional

from infra.inf_paths import ensure_lib_on_syspath

ensure_lib_on_syspath()
from lib_bejson_Core_bejson_core import bejson_core_get_field_map  # noqa: E402


def _candidate_definitions_paths() -> list[Path]:
    candidates: list[Path] = []
    env_defs = os.environ.get("DEFINITIONS_FILE", "").strip()
    if env_defs:
        candidates.append(Path(env_defs))
    candidates.append(Path.home() / ".env" / "user" / "definitions.json")
    android_root = Path("/storage/emulated/0")
    if android_root.exists():
        candidates.append(android_root / ".env" / "user" / "definitions.json")
    return candidates


def _candidate_secureenv_paths() -> list[Path]:
    candidates: list[Path] = [Path.home() / ".env" / "secure" / "secureenv_file.json"]
    android_root = Path("/storage/emulated/0")
    if android_root.exists():
        candidates.append(android_root / ".env" / "secure" / "secureenv_file.json")
    return candidates


def _find_secureenv_path() -> Optional[str]:
    """Locate `secureenv_file.json` via $DEFINITIONS_FILE or platform-aware fallback paths."""
    for defs_path in _candidate_definitions_paths():
        if not defs_path.exists():
            continue
        try:
            defs_doc = json.loads(defs_path.read_text(encoding="utf-8"))
            field_map = bejson_core_get_field_map(defs_doc) if defs_doc.get("Fields") else {}
            key_idx = field_map.get("key", field_map.get("name", field_map.get("variable_name", 0)))
            val_idx = field_map.get("value", field_map.get("path", field_map.get("variable_value", 1)))
            for row in defs_doc.get("Values", []):
                if isinstance(row, list) and len(row) > max(key_idx, val_idx) and row[key_idx] == "SECUREENV_FILE":
                    sec_candidate = Path(str(row[val_idx]))
                    if sec_candidate.exists():
                        return str(sec_candidate)
        except (OSError, json.JSONDecodeError, KeyError, TypeError) as exc:
            logging.debug("[Secrets] Skipping unreadable definitions file %s: %s", defs_path, exc)

    for fallback_path in _candidate_secureenv_paths():
        if fallback_path.exists():
            return str(fallback_path)
    return None


def resolve_secure_secret(var_name_or_pointer: str) -> str:
    """Resolve an environment pointer (`ENV:VAR`, `SECUREENV:VAR`, or bare `VAR`) without logging secrets."""
    if not var_name_or_pointer:
        return ""

    clean_var = str(var_name_or_pointer).strip()
    if clean_var.startswith("ENV:"):
        clean_var = clean_var[4:].strip()
    elif clean_var.startswith("SECUREENV:"):
        clean_var = clean_var[10:].strip()

    if not clean_var:
        return ""

    env_val = os.environ.get(clean_var)
    if env_val:
        return env_val

    sec_path = _find_secureenv_path()
    if sec_path:
        try:
            sec_doc = json.loads(Path(sec_path).read_text(encoding="utf-8"))
            sec_field_map = bejson_core_get_field_map(sec_doc) if sec_doc.get("Fields") else {}
            var_col_idx = sec_field_map.get("var_name", sec_field_map.get("name", 0))
            val_col_idx = sec_field_map.get("var_value", sec_field_map.get("value", 1))
            for row in sec_doc.get("Values", []):
                if isinstance(row, list) and len(row) > max(var_col_idx, val_col_idx) and row[var_col_idx] == clean_var:
                    return str(row[val_col_idx] or "")
        except (OSError, json.JSONDecodeError, KeyError, TypeError) as exc:
            logging.debug("[Secrets] Failed reading secureenv store %s: %s", sec_path, exc)

    return ""


def redact_secret(value: Optional[str], visible_tail: int = 4) -> str:
    """Return a log-safe redacted representation of a secret token."""
    if not value:
        return "<unset>"
    text = str(value)
    if len(text) <= visible_tail:
        return "****"
    return ("*" * min(8, len(text) - visible_tail)) + text[-visible_tail:]

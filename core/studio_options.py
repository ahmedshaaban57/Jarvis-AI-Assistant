"""The allowlist for settings shown in the local optional-features panel."""

import os
from pathlib import Path

from .security_lookup import SOURCES


FLAGS = ("camel_normalize", "catalog_papers", "zotero_search", "lecture_magika",
         "github_tool", "linkedin_tool", "linkedin_posting")
SECURITY_FLAGS = (*SOURCES, "attack_lookup", "rya_file_details", "rya_check_summary", "local_system_questions",
                  "rya_check_tool", "rya_evtx_tool")
ENGINES = {"wake_backend": ("openwakeword", "sherpa-onnx"), "speech_backend": ("faster-whisper", "whisper.cpp")}
VOICE_PATHS = {"whisper_cpp_cli": ".exe", "whisper_cpp_model": ".bin"}
SECURITY_PATHS = {"attack_stix": ".json", "rya_check_reports": ""}
ACCOUNT_PATHS = {"linkedin_certificates": ""}
DEFAULTS = {**dict.fromkeys(FLAGS, False), **{key: names[0] for key, names in ENGINES.items()},
            **dict.fromkeys(VOICE_PATHS, ""), **dict.fromkeys(ACCOUNT_PATHS, "")}


def snapshot(cfg):
    entry = {key: cfg.get(key, default) for key, default in DEFAULTS.items()}
    security = cfg.get("security_helpers")
    security = security if isinstance(security, dict) else {}
    entry["security_helpers"] = {**{key: security.get(key) is True for key in SECURITY_FLAGS},
                                 **{key: security.get(key, "") for key in SECURITY_PATHS}}
    return entry


def _toggle(value):
    if type(value) is not bool:
        raise ValueError("Use on or off for an optional feature.")
    return value


def _path(value, suffix):
    if not isinstance(value, str) or len(value) > 1000:
        raise ValueError("Enter a local path or leave it blank.")
    clean = value.strip().strip('"')
    if not clean:
        return ""
    path = Path(clean)
    if not path.is_absolute() or clean.startswith(("\\\\", "//")):
        raise ValueError("Enter an absolute path on this computer.")
    if suffix and (path.suffix.lower() != suffix or not path.is_file()):
        raise ValueError(f"Choose an existing {suffix} file.")
    if not suffix and not path.is_dir():
        raise ValueError("Choose an existing report folder.")
    return os.path.normpath(clean)


def changes(body, cfg):
    if not isinstance(body, dict) or body.keys() - (set(DEFAULTS) | {"security_helpers"}):
        raise ValueError("Choose a supported option from this panel.")
    updates = {}
    for key, value in body.items():
        if key in FLAGS:
            updates[key] = _toggle(value)
        elif key in ENGINES:
            if value not in ENGINES[key]:
                raise ValueError("Choose a supported voice backend.")
            updates[key] = value
        elif key in VOICE_PATHS:
            updates[key] = _path(value, VOICE_PATHS[key])
        elif key in ACCOUNT_PATHS:
            updates[key] = _path(value, ACCOUNT_PATHS[key]) if value else ""
        elif key == "security_helpers":
            if not isinstance(value, dict) or value.keys() - (set(SECURITY_FLAGS) | set(SECURITY_PATHS)):
                raise ValueError("Choose a supported local security setting.")
            current = snapshot(cfg)[key]
            for name, setting in value.items():
                current[name] = _toggle(setting) if name in SECURITY_FLAGS else _path(setting, SECURITY_PATHS[name])
            updates[key] = current
    return updates

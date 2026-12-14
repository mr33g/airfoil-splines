"""Desktop preferences; numerical policy lives in airfoil-splines-core."""
import json
import math
import os
import sys
from pathlib import Path
from airfoil_splines_core import config as core_config

DEBUG_WORKER_LOGGING: bool = True
DEFAULT_CHORD_LENGTH_MM: float = 200.0
DEFAULT_TE_THICKNESS_MM: float = 0.0
DEFAULT_FIT_BIAS_PERCENT: int = 0
ENABLE_BSP_EXPORT: bool = True
ENABLE_DAT_EXPORT: bool = True
PLOT_POINTS_PER_SURFACE: int = 500
COMB_DENSITY_MIN: int = 100
COMB_DENSITY_MAX: int = 1000
COMB_DENSITY_DEFAULT: int = 200
COMB_SCALE_DEFAULT: float = 0.020

# Auto-fitter overrides (defaults inherited from airfoil_splines_core.config)
AUTO_FIT_DEGREE: int = core_config.AUTO_FIT_DEGREE
AUTO_FIT_CONTINUITY: int = core_config.AUTO_FIT_CONTINUITY
AUTO_FIT_TARGET_MAX_PPM: float = core_config.AUTO_FIT_TARGET_MAX_PPM
AUTO_FIT_TARGET_RMS_PPM: float = core_config.AUTO_FIT_TARGET_RMS_PPM
AUTO_FIT_MAX_POLES: int = core_config.AUTO_FIT_MAX_POLES
AUTO_FIT_ALLOW_ASYMMETRIC: bool = core_config.AUTO_FIT_ALLOW_ASYMMETRIC

USER_CONFIG_FILENAME = "airfoil_splines.config.json"


def _candidate_user_config_paths() -> list[Path]:
    candidates: list[Path] = []

    env_path = os.environ.get("AIRFOIL_SPLINES_CONFIG", "").strip()
    if env_path:
        candidates.append(Path(env_path).expanduser())

    if getattr(sys, "frozen", False):
        candidates.append(Path(sys.executable).resolve().parent / USER_CONFIG_FILENAME)
    else:
        project_root = Path(__file__).resolve().parents[1]
        candidates.append(project_root / USER_CONFIG_FILENAME)

    return candidates


def _coerce_override_value(default_value: object, override_value: object) -> object | None:
    if isinstance(default_value, str):
        return override_value if isinstance(override_value, str) else None
    if isinstance(default_value, bool):
        return override_value if isinstance(override_value, bool) else None
    if isinstance(default_value, int):
        if isinstance(override_value, bool):
            return None
        return override_value if isinstance(override_value, int) else None
    if isinstance(default_value, float):
        if isinstance(override_value, bool):
            return None
        if isinstance(override_value, (int, float)):
            val = float(override_value)
            return val if math.isfinite(val) else None
        return None
    return None


def _validate_override_value(name: str, value: object) -> str | None:
    if name == "AUTO_FIT_DEGREE" and not (3 <= int(value) <= 9):
        return "must be an integer between 3 and 9"
    if name == "AUTO_FIT_CONTINUITY" and int(value) not in (2, 3):
        return "must be 2 (G2) or 3 (G3)"
    if name in ("AUTO_FIT_TARGET_MAX_PPM", "AUTO_FIT_TARGET_RMS_PPM") and not (
        math.isfinite(float(value)) and float(value) > 0.0
    ):
        return "must be finite and positive"
    if name == "AUTO_FIT_MAX_POLES" and not (4 <= int(value) <= 30):
        return "must be an integer between 4 and 30"
    return None


def _apply_overrides_from_path(cfg_path: Path, target: dict[str, object]) -> None:
    try:
        with cfg_path.open("r", encoding="utf-8-sig") as handle:
            payload = json.load(handle)
    except Exception as exc:
        print(f"[config] Failed to read '{cfg_path}': {exc}")
        return

    if not isinstance(payload, dict):
        print(f"[config] Ignoring '{cfg_path}': top-level JSON object expected.")
        return

    for name, value in payload.items():
        if not isinstance(name, str) or not name.isupper():
            continue
        if name not in target:
            print(f"[config] Ignoring unknown key '{name}' in '{cfg_path}'.")
            continue

        current_value = target[name]
        new_value = _coerce_override_value(current_value, value)
        if new_value is None:
            print(
                f"[config] Ignoring invalid value for '{name}' in '{cfg_path}'. "
                f"Expected finite {type(current_value).__name__}."
            )
            continue

        reason = _validate_override_value(name, new_value)
        if reason is not None:
            print(f"[config] Ignoring invalid value for '{name}' in '{cfg_path}': {reason}.")
            continue

        target[name] = new_value

    if "AUTO_FIT_MAX_POLES" in target and "AUTO_FIT_DEGREE" in target:
        min_poles = int(target["AUTO_FIT_DEGREE"]) + 1
        if int(target["AUTO_FIT_MAX_POLES"]) < min_poles:
            adjusted = max(core_config.AUTO_FIT_MAX_POLES, min_poles)
            print(
                f"[config] Adjusting 'AUTO_FIT_MAX_POLES' ({target['AUTO_FIT_MAX_POLES']}) "
                f"to {adjusted} (>= AUTO_FIT_DEGREE + 1)."
            )
            target["AUTO_FIT_MAX_POLES"] = adjusted


def _apply_user_overrides() -> None:
    for cfg_path in _candidate_user_config_paths():
        if not cfg_path.is_file():
            continue
        _apply_overrides_from_path(cfg_path, globals())
        return


_apply_user_overrides()

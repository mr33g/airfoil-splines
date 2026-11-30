"""Desktop preferences; numerical policy lives in airfoil-splines-core."""
import json
import os
import sys
from pathlib import Path
from airfoil_splines_core import config as core_config

DEBUG_WORKER_LOGGING: bool = True
DEFAULT_CHORD_LENGTH_MM: float = 200.0
DEFAULT_TE_THICKNESS_MM: float = 0.0
ENABLE_BSP_EXPORT: bool = True
ENABLE_DAT_EXPORT: bool = True
ENABLE_DXF_BEZIER_EXPORT: bool = False
PLOT_POINTS_PER_SURFACE: int = 500
PLOT_CURVATURE_WEIGHT: float = 0.85  # 0 = uniform, 1 = fully curvature-driven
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
AUTO_FIT_NOISE_MAX_MULTIPLIER: float = core_config.AUTO_FIT_NOISE_MAX_MULTIPLIER
AUTO_FIT_NOISE_RMS_MULTIPLIER: float = core_config.AUTO_FIT_NOISE_RMS_MULTIPLIER
AUTO_FIT_MIN_RELATIVE_IMPROVEMENT: float = core_config.AUTO_FIT_MIN_RELATIVE_IMPROVEMENT
AUTO_FIT_AFT_TURN_PROMINENCE: float = core_config.AUTO_FIT_AFT_TURN_PROMINENCE
AUTO_FIT_MAX_TV_JUMP_RATIO: float = core_config.AUTO_FIT_MAX_TV_JUMP_RATIO
AUTO_FIT_MAX_TV_JUMP_WITH_TURNS_RATIO: float = core_config.AUTO_FIT_MAX_TV_JUMP_WITH_TURNS_RATIO
AUTO_FIT_MAX_EXTRA_TURNS_TV_RATIO: float = core_config.AUTO_FIT_MAX_EXTRA_TURNS_TV_RATIO
AUTO_FIT_GUARD_MIN_RMS_DROP: float = core_config.AUTO_FIT_GUARD_MIN_RMS_DROP
AUTO_FIT_MAX_TE_CURVATURE_JUMP: float = core_config.AUTO_FIT_MAX_TE_CURVATURE_JUMP
AUTO_FIT_FWD_X_MIN: float = core_config.AUTO_FIT_FWD_X_MIN
AUTO_FIT_FWD_X_MAX: float = core_config.AUTO_FIT_FWD_X_MAX
AUTO_FIT_MAX_FWD_ASINH_EXCESS_TV: float = core_config.AUTO_FIT_MAX_FWD_ASINH_EXCESS_TV
AUTO_FIT_FWD_ASINH_MIN_JUMP: float = core_config.AUTO_FIT_FWD_ASINH_MIN_JUMP

USER_CONFIG_FILENAME = "airfoil_splines.config.json"
LOADED_USER_CONFIG_PATH: str | None = None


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
            return float(override_value)
        return None
    return None


def _apply_user_overrides() -> None:
    global LOADED_USER_CONFIG_PATH

    for cfg_path in _candidate_user_config_paths():
        if not cfg_path.is_file():
            continue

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
            if name not in globals():
                print(f"[config] Ignoring unknown key '{name}' in '{cfg_path}'.")
                continue

            current_value = globals()[name]
            new_value = _coerce_override_value(current_value, value)
            if new_value is None:
                print(
                    f"[config] Ignoring invalid value for '{name}' in '{cfg_path}'. "
                    f"Expected type like {type(current_value).__name__}."
                )
                continue

            globals()[name] = new_value

        LOADED_USER_CONFIG_PATH = str(cfg_path)
        return


_apply_user_overrides()

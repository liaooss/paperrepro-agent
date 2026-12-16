"""Runtime configuration, all of it optional and environment-driven."""

from __future__ import annotations

import os
from dataclasses import dataclass

DEFAULT_MAX_FILE_BYTES = 512 * 1024
DEFAULT_MAX_FILES = 4000
# A separate, smaller budget for non-code files (data, logs, notes). Without a
# dedicated cap, a repo that commits thousands of small CSV rows consumes the
# whole scan budget before the source files are reached.
DEFAULT_MAX_NONCODE_FILES = 400
DEFAULT_LLM_TIMEOUT = 90


def _env_bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None or raw == "":
        return default
    return raw.strip().lower() not in {"0", "false", "no", "off"}


def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


@dataclass
class Settings:
    """Everything the pipeline needs to know about its environment."""

    # Repository scanning limits.
    max_file_bytes: int = DEFAULT_MAX_FILE_BYTES
    max_files: int = DEFAULT_MAX_FILES
    max_noncode_files: int = DEFAULT_MAX_NONCODE_FILES

    # LLM enrichment. Any OpenAI-compatible endpoint works; when the key is
    # missing the pipeline degrades to rules-only and says so in the report.
    llm_enabled: bool = True
    llm_base_url: str = "https://api.openai.com/v1"
    llm_api_key: str = ""
    llm_model: str = ""
    llm_timeout: int = DEFAULT_LLM_TIMEOUT
    llm_cache_dir: str = ""

    # Autonomous end-to-end operation. When enabled (the default) a run with
    # only a paper and a code address plans and executes without --yes. Set
    # PAPERREPRO_AUTONOMY=0 to restore the reviewed-recipe gate.
    autonomy_enabled: bool = True
    # When true, a run without an LLM refuses to start instead of falling
    # back to deterministic planning. Off by default so the engine still works
    # in an offline CI environment.
    autonomy_llm_required: bool = False
    # Upper bound on adaptive repair attempts taken by an autonomous run.
    autonomy_max_repairs: int = 3

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            max_file_bytes=_env_int("PAPERREPRO_MAX_FILE_BYTES", DEFAULT_MAX_FILE_BYTES),
            max_files=_env_int("PAPERREPRO_MAX_FILES", DEFAULT_MAX_FILES),
            max_noncode_files=_env_int("PAPERREPRO_MAX_NONCODE_FILES", DEFAULT_MAX_NONCODE_FILES),
            llm_enabled=_env_bool("PAPERREPRO_LLM", True),
            llm_base_url=(
                os.environ.get("PAPERREPRO_BASE_URL")
                or os.environ.get("OPENAI_BASE_URL")
                or "https://api.openai.com/v1"
            ).rstrip("/"),
            llm_api_key=(
                os.environ.get("PAPERREPRO_API_KEY")
                or os.environ.get("OPENAI_API_KEY")
                or ""
            ),
            llm_model=(
                os.environ.get("PAPERREPRO_MODEL")
                or os.environ.get("OPENAI_MODEL")
                or ""
            ),
            llm_timeout=_env_int("PAPERREPRO_LLM_TIMEOUT", DEFAULT_LLM_TIMEOUT),
            llm_cache_dir=os.environ.get("PAPERREPRO_CACHE_DIR", ""),
            autonomy_enabled=_env_bool("PAPERREPRO_AUTONOMY", True),
            autonomy_llm_required=_env_bool("PAPERREPRO_AUTONOMY_LLM_REQUIRED", False),
            autonomy_max_repairs=_env_int("PAPERREPRO_AUTONOMY_MAX_REPAIRS", 3),
        )

    @property
    def llm_available(self) -> bool:
        return bool(self.llm_enabled and self.llm_api_key and self.llm_model)

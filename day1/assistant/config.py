"""Where things live: one frozen object, read once from the environment and `.env`."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _path(name: str, default: Path) -> Path:
    """A path from the environment. A relative one is taken from the project root."""
    value = os.environ.get(name, "").strip()
    if not value:
        return default
    path = Path(value).expanduser()
    return path if path.is_absolute() else (PROJECT_ROOT / path).resolve()


@dataclass(frozen=True)
class Settings:
    """The paths the day-1 code needs. Override them with ZOS_DATA_DIR and ZOS_BUILD_DIR."""

    root: Path = PROJECT_ROOT
    data_dir: Path = PROJECT_ROOT / "data"
    build_dir: Path = PROJECT_ROOT / "build"

    @property
    def docling_dir(self) -> Path:
        """The shared Docling JSON cache: share it through the team channel, never through git."""
        return self.build_dir / "docling"

    @property
    def goldens_path(self) -> Path:
        return self.root / "goldens.jsonl"

    @classmethod
    def load(cls) -> Settings:
        """Read `.env` (real environment variables win), then the ZOS_* overrides."""
        load_dotenv(PROJECT_ROOT / ".env", override=False)
        return cls(
            data_dir=_path("ZOS_DATA_DIR", PROJECT_ROOT / "data"),
            build_dir=_path("ZOS_BUILD_DIR", PROJECT_ROOT / "build"),
        )

"""Load and validate config.toml."""

from __future__ import annotations

import tomllib
from pathlib import Path

from pydantic import BaseModel, Field


class StockRules(BaseModel):
    min_months: float = 4
    max_months: float = 7
    emergency_order_point_months: float = 1
    amc_window_months: int = 3
    seasonal_amc_window_months: int = 6


class Planning(BaseModel):
    delivery_delay_allowance_days: int = 14
    coverage_buffer_days: int = 14
    safety_margin_days: int = 2
    backup_reliability_threshold: float = 0.70
    informal_max_km: float = 15
    short_dated_window_days: int = 90


class Season(BaseModel):
    rainy_months: list[int] = Field(default_factory=lambda: [11, 12, 1, 2, 3])
    gravel_rainy_multiplier: float = 1.5


class AgentSettings(BaseModel):
    model: str = "claude-opus-5-5"
    effort: str = "high"
    max_tokens: int = 16000


class DataSettings(BaseModel):
    baseline_dir: str = "data/baseline"
    scenarios_dir: str = "scenarios"


class Config(BaseModel):
    stock_rules: StockRules = Field(default_factory=StockRules)
    planning: Planning = Field(default_factory=Planning)
    season: Season = Field(default_factory=Season)
    agent: AgentSettings = Field(default_factory=AgentSettings)
    data: DataSettings = Field(default_factory=DataSettings)
    root: Path = Path(".")

    def path(self, relative: str) -> Path:
        return self.root / relative


def find_project_root(start: Path | None = None) -> Path:
    """Walk up from `start` to the directory holding config.toml."""
    here = (start or Path.cwd()).resolve()
    for candidate in (here, *here.parents):
        if (candidate / "config.toml").is_file():
            return candidate
    raise FileNotFoundError("config.toml not found; run medaccess from the project directory")


def load_config(root: Path | None = None) -> Config:
    root = root or find_project_root()
    with open(root / "config.toml", "rb") as fh:
        raw = tomllib.load(fh)
    return Config(**raw, root=root)

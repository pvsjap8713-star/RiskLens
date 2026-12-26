"""The gate between Stage 1 and later stages.

Stage 1 saves the clean prices with a small record of what produced them.
Later stages may load the prices only if that record still holds.
"""

import json
from pathlib import Path

import pandas as pd

from risklens import config
from risklens.data_loader import file_fingerprint
from risklens.data_provider import latest_end_exclusive
from risklens.validation import validate_prices

RERUN = "Run: python run_stage1.py"


def active_end_date() -> str:
    """Pinned END_DATE if configured, else the last validated clean dataset's end, else today."""
    if config.END_DATE is not None:
        return config.END_DATE
    record_file = config.CLEAN_FILE.with_suffix(".json")
    if record_file.exists():
        try:
            saved = json.loads(record_file.read_text(encoding="utf-8"))
            value = saved.get("inputs", {}).get("end_exclusive")
            if isinstance(value, str) and value:
                return value
        except (OSError, ValueError):
            pass
    return latest_end_exclusive()


def stage1_inputs(
    raw_file: Path | None = None,
    end_exclusive: str | None = None,
    auto_verified_file: Path | None = None,
) -> dict:
    """Everything that decides what the clean prices should look like.

    Stage 1 passes raw_file (and end_exclusive / auto_verified_file) while new files
    are still in its temporary folder.
    """
    raw_file = raw_file or config.RAW_FILE
    auto_file = auto_verified_file or config.AUTO_VERIFIED_FILE
    return {
        "tickers": sorted(config.TICKERS),
        "start": config.START_DATE,
        "end_exclusive": end_exclusive or active_end_date(),
        "large_move_limit": config.LARGE_MOVE_LIMIT,
        "non_trading_dates": config.NON_TRADING_DATES,
        "raw_file": file_fingerprint(raw_file) if raw_file.exists() else "missing",
        "verified_closes": file_fingerprint(config.VERIFIED_FILE),
        "auto_verified_closes": file_fingerprint(auto_file) if auto_file.exists() else "none",
    }


def save_clean_prices(prices: pd.DataFrame, file: Path, inputs: dict) -> None:
    """Save clean prices with a record of their inputs."""
    file.parent.mkdir(parents=True, exist_ok=True)
    prices.to_csv(file)
    record = {"inputs": inputs, "sha256": file_fingerprint(file)}
    file.with_suffix(".json").write_text(json.dumps(record, indent=2), encoding="utf-8")


def load_clean_prices(file: Path, inputs: dict) -> pd.DataFrame:
    """Load clean prices, or stop if they are missing, outdated or edited."""
    record_file = file.with_suffix(".json")
    if not file.exists() or not record_file.exists():
        raise ValueError(f"No validated clean prices found. {RERUN}")

    record = json.loads(record_file.read_text(encoding="utf-8"))
    changed = [key for key, value in inputs.items() if record["inputs"].get(key) != value]
    if changed:
        raise ValueError(f"Clean prices are outdated (changed: {', '.join(changed)}). {RERUN}")
    if record["sha256"] != file_fingerprint(file):
        raise ValueError(f"{file.name} was edited after Stage 1 saved it. {RERUN}")

    prices = pd.read_csv(file, index_col="Date", parse_dates=True)
    issues = validate_prices(prices, inputs["large_move_limit"])
    # Stage 1 has already confirmed any large move that is still present.
    issues = issues[issues["check"] != "large_move"]
    if not issues.empty:
        raise ValueError(f"Clean prices fail validation: {issues['check'].unique().tolist()}. {RERUN}")
    return prices

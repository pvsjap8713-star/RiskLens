"""Stage 1: load, validate, clean and display real market prices.

Run latest data:      python run_stage1.py
Force fresh download: python run_stage1.py --refresh
Pinned snapshot date: python run_stage1.py --end 2026-11-30
Refresh NSE symbols:  python run_stage1.py --update-symbols

Everything is prepared in a temporary folder. The raw data, clean data,
auto-verified NSE closes and reports of the last successful run are replaced
together, and only at the end.
"""

import argparse
import shutil
import sys
from pathlib import Path

import pandas as pd
import plotly.express as px

from risklens import config
from risklens.clean_data import load_clean_prices, save_clean_prices, stage1_inputs
from risklens.cleaning import (
    CleaningResult, auto_verify_with_nse, clean_prices, load_verified_closes,
)
from risklens.data_loader import load_prices
from risklens.data_provider import inclusive_to_exclusive_end, resolve_end_date
from risklens.nse_data import NseUnavailable, update_symbol_reference
from risklens.outputs import describe_problem, publish, replace_files
from risklens.report import write_report
from risklens.validation import find_stale_prices, validate_prices


def write_evidence(
    raw: pd.DataFrame, raw_issues: pd.DataFrame, result: CleaningResult, folder: Path
) -> None:
    """Write the report and the log of every change."""
    write_report(raw, raw_issues, result, folder / config.REPORT_FILE.name)
    result.log.to_csv(folder / config.LOG_FILE.name, index=False)


def save_chart(prices: pd.DataFrame, file: Path) -> None:
    """Rebase every series to 100 so differently priced assets share one chart."""
    chart = px.line(
        (prices / prices.iloc[0] * 100).rename(columns=config.TICKERS),
        title="Cleaned adjusted prices (first day = 100)",
        labels={"value": "Index level", "variable": "Asset"},
    )
    chart.write_html(file)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Download, verify and clean RiskLens price data.")
    parser.add_argument("--refresh", action="store_true", help="Force a fresh download from the data provider.")
    parser.add_argument("--end", metavar="YYYY-MM-DD", help="Inclusive end date (e.g. 2026-11-30 for the Stage 1b snapshot).")
    parser.add_argument("--update-symbols", action="store_true", help="Refresh official NSE symbol and symbol-change CSVs.")
    parser.add_argument("--no-auto-nse", action="store_true", help="Use only reference/verified_closes.csv without fetching new NSE bhavcopies.")
    return parser.parse_args(argv)


def build(
    folder: Path,
    *,
    refresh: bool = False,
    end_exclusive: str | None = None,
    auto_nse: bool = True,
) -> dict[str, Path]:
    """Do all the work in a temporary folder. Return where each file belongs."""
    target_end = end_exclusive or resolve_end_date(config.END_DATE)

    # Work on a copy of the saved raw data, so the original cannot be damaged.
    raw_file = folder / config.RAW_FILE.name
    for saved in (config.RAW_FILE, config.RAW_FILE.with_suffix(".json")):
        if saved.exists():
            shutil.copy2(saved, folder / saved.name)

    raw = load_prices(list(config.TICKERS), config.START_DATE, target_end, raw_file, refresh=refresh)
    raw_issues = validate_prices(raw, config.LARGE_MOVE_LIMIT)
    print(f"\nRAW: {raw.shape[0]} rows ({raw.index.min():%Y-%m-%d} to {raw.index.max():%Y-%m-%d}), "
          f"{raw.shape[1]} columns, {len(raw_issues)} issues flagged")
    if not raw_issues.empty:
        print(raw_issues.to_string(index=False))

    print("\nRepeated prices per ticker (raw):")
    print(find_stale_prices(raw).to_string())

    verified = load_verified_closes(config.VERIFIED_FILE)
    non_trading_dates = dict(config.NON_TRADING_DATES)
    auto_file = folder / config.AUTO_VERIFIED_FILE.name
    if auto_nse:
        auto_df, auto_holidays, warnings = auto_verify_with_nse(
            raw, verified, non_trading_dates, config.LARGE_MOVE_LIMIT, target_end
        )
        for warning in warnings:
            print(f"NSE auto-verify note: {warning}")
        non_trading_dates |= auto_holidays
        if not auto_df.empty:
            print(f"NSE auto-verify: {len(auto_df)} new price fix(es), {len(auto_holidays)} holiday(s)")
            auto_df.to_csv(auto_file, index=False, date_format="%Y-%m-%d")
            verified = pd.concat([verified, auto_df], ignore_index=True).sort_values(["date", "ticker"])
        elif auto_holidays:
            print(f"NSE auto-verify: {len(auto_holidays)} holiday(s) detected")

    result = clean_prices(
        raw,
        verified,
        non_trading_dates,
        config.LARGE_MOVE_LIMIT,
        max_date=pd.Timestamp(target_end) - pd.Timedelta(days=1),
    )
    print(f"\nCLEANING: {len(result.log)} changes, {len(result.unresolved)} unresolved issues")
    if not result.log.empty:
        print(result.log.groupby(["issue", "treatment"]).size().to_string())

    if not result.unresolved.empty:
        print("\nInvestigate these first:")
        print(result.unresolved.to_string(index=False))

        def write_failed_run(failed: Path) -> None:
            write_evidence(raw, raw_issues, result, failed)
            shutil.copy2(raw_file, failed / raw_file.name)

        publish(config.STAGE1_FAILED_FOLDER, failed_run_files(), write_failed_run)
        raise ValueError(
            f"{len(result.unresolved)} unresolved data issues. "
            f"Report, log and rejected raw data: outputs/{config.STAGE1_FAILED_FOLDER.name}"
        )

    write_evidence(raw, raw_issues, result, folder)
    save_chart(result.prices, folder / config.CHART_FILE.name)
    clean_file = folder / config.CLEAN_FILE.name
    inputs = stage1_inputs(
        raw_file,
        end_exclusive=target_end,
        auto_verified_file=auto_file if auto_file.exists() else folder / "__no_auto_verified__.csv",
    )
    save_clean_prices(result.prices, clean_file, inputs)
    load_clean_prices(clean_file, inputs)  # the same check that Stages 2 and 3 will make

    # Raw data is replaced only if it changed. This also covers backups of older raw files.
    targets = {
        f.name: config.RAW_FILE.with_name(f.name)
        for f in sorted(folder.glob(f"{config.RAW_FILE.stem}*"))
        if not f.name.startswith(config.CLEAN_FILE.stem)
    }
    targets = {
        name: target for name, target in targets.items()
        if not target.exists() or target.read_bytes() != (folder / name).read_bytes()
    }
    if auto_file.exists():
        targets[auto_file.name] = config.AUTO_VERIFIED_FILE
    for final in (
        config.CLEAN_FILE, config.CLEAN_FILE.with_suffix(".json"),
        config.REPORT_FILE, config.LOG_FILE, config.CHART_FILE,
    ):
        targets[final.name] = final
    return targets


def failed_run_files() -> list[str]:
    return [config.REPORT_FILE.name, config.LOG_FILE.name, config.RAW_FILE.name]


def remove_failed_run() -> None:
    """After a success, evidence from an earlier failed run is out of date."""
    try:
        for name in failed_run_files():
            (config.STAGE1_FAILED_FOLDER / name).unlink(missing_ok=True)
        if config.STAGE1_FAILED_FOLDER.exists():
            config.STAGE1_FAILED_FOLDER.rmdir()  # works only if the folder is empty
    except OSError:
        print(f"Note: outputs/{config.STAGE1_FAILED_FOLDER.name} is from an earlier failed run.")


def refresh_stage1(
    *,
    refresh: bool = False,
    end_exclusive: str | None = None,
    auto_nse: bool = True,
) -> pd.DataFrame:
    """Run Stage 1 atomically and return the validated clean prices."""
    replace_files(
        config.CLEAN_FILE.parent.parent,
        lambda folder: build(folder, refresh=refresh, end_exclusive=end_exclusive, auto_nse=auto_nse),
    )
    # If the new validated run produced no auto-verified rows, drop any stale file from an earlier run.
    import json

    record = json.loads(config.CLEAN_FILE.with_suffix(".json").read_text(encoding="utf-8"))
    if record.get("inputs", {}).get("auto_verified_closes") == "none":
        config.AUTO_VERIFIED_FILE.unlink(missing_ok=True)
    remove_failed_run()
    return load_clean_prices(config.CLEAN_FILE, stage1_inputs())


def main() -> None:
    args = parse_args(sys.argv[1:])
    if args.update_symbols:
        try:
            symbol_count, change_count = update_symbol_reference()
        except (NseUnavailable, OSError, ValueError) as problem:
            sys.exit(describe_problem(problem))
        print(f"Updated NSE reference files: {symbol_count} symbols, {change_count} symbol changes.")
        if not (args.refresh or args.end or args.no_auto_nse):
            return

    end_exclusive = inclusive_to_exclusive_end(args.end) if args.end else None
    try:
        prices = refresh_stage1(
            refresh=args.refresh,
            end_exclusive=end_exclusive,
            auto_nse=not args.no_auto_nse,
        )
    except (ValueError, OSError) as problem:
        message = describe_problem(problem)
        if config.CLEAN_FILE.exists():
            message += (
                "\nNothing was replaced. The raw data, clean data, log and report of the last "
                "successful run are still in place.\nStages 2 and 3 will use them only if they "
                "still match your current settings."
            )
        sys.exit(message)

    print(f"\nCLEAN: {prices.shape[0]} rows saved to data/clean/{config.CLEAN_FILE.name}")
    print(prices.tail().round(2).to_string())
    print(f"\nReport saved: outputs/{config.REPORT_FILE.name}")
    print(f"Chart saved: outputs/{config.CHART_FILE.name} (open it in your browser)")


if __name__ == "__main__":
    main()

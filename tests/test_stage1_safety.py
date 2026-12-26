"""Stage 1 must keep the last validated data whenever a later run fails."""

import json
import os

import numpy as np
import pandas as pd
import pytest

import run_stage1
from risklens import config, data_loader, outputs
from risklens.clean_data import load_clean_prices, stage1_inputs
from risklens.outputs import replace_files

START, END = "2024-01-01", "2024-01-31"


def good_prices(shift: float = 0.0) -> pd.DataFrame:
    dates = pd.bdate_range(START, END, inclusive="left", name="Date")
    steps = np.arange(len(dates))
    return pd.DataFrame({"A": 100 + steps + shift, "B": 50 + 0.5 * steps + shift}, index=dates)


class Project:
    """A small copy of the project, with a fake Yahoo download."""

    def __init__(self, root):
        self.root = root
        self.answer = good_prices()
        self.downloads = 0

    def download(self, tickers, start, end):
        self.downloads += 1
        if isinstance(self.answer, BaseException):
            raise self.answer
        return self.answer.copy()

    def run(self):
        run_stage1.main()

    def files(self) -> dict[str, bytes]:
        """Every saved file except the evidence of a failed run."""
        return {
            str(f.relative_to(self.root)): f.read_bytes()
            for f in self.root.rglob("*") if f.is_file() and "stage1_failed" not in f.parts
        }


@pytest.fixture
def project(tmp_path, monkeypatch):
    settings = {
        "TICKERS": {"A": "Alpha", "B": "Beta"}, "START_DATE": START, "END_DATE": END, "NON_TRADING_DATES": {},
        "RAW_FILE": tmp_path / "data" / "raw" / "adjusted_close.csv",
        "CLEAN_FILE": tmp_path / "data" / "clean" / "adjusted_close_clean.csv",
        "AUTO_VERIFIED_FILE": tmp_path / "data" / "clean" / "auto_verified_closes.csv",
        "VERIFIED_FILE": tmp_path / "reference.csv",
        "REPORT_FILE": tmp_path / "outputs" / "data_quality_report.md",
        "LOG_FILE": tmp_path / "outputs" / "cleaning_log.csv",
        "CHART_FILE": tmp_path / "outputs" / "rebased_prices.html",
        "STAGE1_FAILED_FOLDER": tmp_path / "outputs" / "stage1_failed",
    }
    for name, value in settings.items():
        monkeypatch.setattr(config, name, value)
    # One verified close outside the period: valid, but it changes nothing.
    config.VERIFIED_FILE.write_text(
        "date,ticker,nse_close,nse_prev_close,issue,reason,source\n2020-01-02,A,1,1,x,x,x\n", encoding="utf-8"
    )
    small = Project(tmp_path)
    monkeypatch.setattr(data_loader, "download_prices", small.download)
    monkeypatch.setattr(
        run_stage1, "auto_verify_with_nse",
        lambda *args, **kwargs: (pd.DataFrame(), {}, []),
    )
    monkeypatch.setattr(run_stage1.sys, "argv", ["run_stage1.py"])
    small.run()  # the last successful run
    return small


@pytest.fixture
def refresh(monkeypatch):
    monkeypatch.setattr(run_stage1.sys, "argv", ["run_stage1.py", "--refresh"])


def expect_failure_that_changes_nothing(project, error=SystemExit) -> str:
    before = project.files()
    with pytest.raises(error) as stop:
        project.run()
    assert project.files() == before  # also proves that no temporary file was left behind
    load_clean_prices(config.CLEAN_FILE, stage1_inputs())  # Stage 2 can still use the old data
    return str(stop.value)


# --- Successful runs ---


def test_repeated_run_uses_the_cache_and_leaves_raw_data_alone(project):
    before = project.files()
    modified = config.RAW_FILE.stat().st_mtime_ns
    project.run()
    assert project.downloads == 1
    assert config.RAW_FILE.stat().st_mtime_ns == modified
    raw_files = {k: v for k, v in before.items() if "raw" in k}
    assert {k: v for k, v in project.files().items() if "raw" in k} == raw_files


def test_successful_refresh_replaces_everything_and_keeps_old_raw_file(project, refresh):
    old_raw = config.RAW_FILE.read_bytes()
    project.answer = good_prices(shift=1)
    project.run()
    prices = load_clean_prices(config.CLEAN_FILE, stage1_inputs())
    assert prices["A"].iloc[0] == 101
    backups = list(config.RAW_FILE.parent.glob("*_replaced_*.csv"))
    assert len(backups) == 1 and backups[0].read_bytes() == old_raw
    assert not list(project.root.rglob(".building_*"))


# --- Failures while downloading ---


@pytest.mark.parametrize(
    "answer",
    [ConnectionError("no internet"), ValueError("Download returned no data"), good_prices().iloc[:5]],
    ids=["no internet", "empty answer", "incomplete period"],
)
def test_failed_download_keeps_everything(project, refresh, answer):
    project.answer = answer
    message = expect_failure_that_changes_nothing(project)
    assert "STOPPED" in message and "Nothing was replaced" in message


def test_failed_download_after_a_settings_change_keeps_everything(project, monkeypatch):
    before = project.files()
    monkeypatch.setattr(config, "START_DATE", "2023-12-29")
    project.answer = ConnectionError("no internet")
    with pytest.raises(SystemExit):
        project.run()
    assert project.files() == before
    # Kept, but not silently reused: the old data does not match the new settings.
    with pytest.raises(ValueError, match="outdated"):
        load_clean_prices(config.CLEAN_FILE, stage1_inputs())


def test_edited_raw_file_is_still_rejected(project):
    config.RAW_FILE.write_text(config.RAW_FILE.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    before = project.files()
    with pytest.raises(SystemExit, match="edited after download"):
        project.run()
    assert project.files() == before


# --- Failures while validating and cleaning ---


def test_unresolved_issue_keeps_everything_and_saves_evidence(project, refresh):
    project.answer = good_prices(shift=1)
    project.answer.iloc[4, 0] = np.nan
    message = expect_failure_that_changes_nothing(project)
    assert "1 unresolved" in message
    evidence = {f.name for f in config.STAGE1_FAILED_FOLDER.iterdir()}
    assert evidence == {"data_quality_report.md", "cleaning_log.csv", "adjusted_close.csv"}
    report = (config.STAGE1_FAILED_FOLDER / "data_quality_report.md").read_text(encoding="utf-8")
    assert "FAILED" in report

    project.answer = good_prices(shift=2)  # the next run succeeds
    project.run()
    assert not config.STAGE1_FAILED_FOLDER.exists()


def test_conflicting_duplicates_keep_everything(project, refresh):
    prices = good_prices()
    project.answer = pd.concat([prices, prices.tail(1) + 1])
    assert "Conflicting" in expect_failure_that_changes_nothing(project)


def test_broken_reference_file_keeps_everything(project):
    config.VERIFIED_FILE.write_text(
        "date,ticker,nse_close,nse_prev_close,issue,reason,source\n2020-01-02,A,-1,1,x,x,x\n", encoding="utf-8"
    )
    before = project.files()
    with pytest.raises(SystemExit, match="non-positive"):
        project.run()
    assert project.files() == before


# --- Failures while writing and replacing ---


@pytest.mark.parametrize("step", ["write_report", "save_chart", "save_clean_prices"])
@pytest.mark.parametrize("error", [OSError("disk full"), RuntimeError("unexpected bug")])
def test_crash_while_writing_keeps_everything(project, refresh, monkeypatch, step, error):
    def crash(*args, **kwargs):
        raise error

    project.answer = good_prices(shift=1)
    monkeypatch.setattr(run_stage1, step, crash)
    # Unexpected bugs keep their full traceback; expected problems become a short message.
    expect_failure_that_changes_nothing(project, SystemExit if isinstance(error, OSError) else RuntimeError)


@pytest.mark.parametrize(
    "locked",
    ["adjusted_close.csv", "adjusted_close.json", "adjusted_close_clean.csv", "adjusted_close_clean.json",
     "data_quality_report.md", "cleaning_log.csv", "rebased_prices.html"],
)
@pytest.mark.parametrize("error", [PermissionError("file is open in Excel"), KeyboardInterrupt()])
def test_interrupted_replacement_restores_every_file(project, refresh, monkeypatch, locked, error):
    """Fail at each file in turn: a file locked by Excel, or Ctrl+C."""
    real_replace = os.replace
    final_folders = {config.RAW_FILE.parent, config.CLEAN_FILE.parent, config.REPORT_FILE.parent}

    def replace(source, target):
        if source.name == locked and source.parent in final_folders:
            raise error
        real_replace(source, target)

    project.answer = good_prices(shift=1)
    monkeypatch.setattr(outputs.os, "replace", replace)
    expected = SystemExit if isinstance(error, PermissionError) else KeyboardInterrupt
    message = expect_failure_that_changes_nothing(project, expected)
    if expected is SystemExit:
        assert "Close any result file" in message


def test_failed_first_run_leaves_no_half_finished_data(project):
    for file in [f for f in project.root.rglob("*") if f.is_file() and f != config.VERIFIED_FILE]:
        file.unlink()
    project.answer = good_prices()
    project.answer.iloc[4, 0] = np.nan
    with pytest.raises(SystemExit) as stop:
        project.run()
    assert list(project.files()) == ["reference.csv"]
    assert "Nothing was replaced" not in str(stop.value)  # there was nothing to keep


def test_old_files_are_never_deleted_if_they_cannot_be_put_back(tmp_path, monkeypatch):
    """Worst case: the swap fails and so does putting an old file back."""
    results = tmp_path / "results"
    results.mkdir()
    for name in ("a.txt", "b.txt"):
        (results / name).write_text("old " + name, encoding="utf-8")
    real_replace = os.replace

    def replace(source, target):
        if source.name == "b.txt" or (source.name == "a.txt" and source.parent.name == "old"):
            raise PermissionError("locked")
        real_replace(source, target)

    def build(folder):
        for name in ("a.txt", "b.txt"):
            (folder / name).write_text("new", encoding="utf-8")
        return {name: results / name for name in ("a.txt", "b.txt")}

    monkeypatch.setattr(outputs.os, "replace", replace)
    with pytest.raises(OSError, match="could not be put back: a.txt"):
        replace_files(tmp_path, build)
    saved = list(tmp_path.glob(".building_*/old/a.txt"))
    assert len(saved) == 1 and saved[0].read_text(encoding="utf-8") == "old a.txt"
    assert (results / "b.txt").read_text(encoding="utf-8") == "old b.txt"


def test_raw_record_matches_the_raw_file_after_a_refresh(project, refresh):
    project.answer = good_prices(shift=1)
    project.run()
    record = json.loads(config.RAW_FILE.with_suffix(".json").read_text(encoding="utf-8"))
    assert record["sha256"] == data_loader.file_fingerprint(config.RAW_FILE)

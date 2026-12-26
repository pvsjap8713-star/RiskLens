"""Failed runs must keep the last valid results. Also checks the Stage 3 files."""

import os

import numpy as np
import pandas as pd
import pytest

import run_stage2
import run_stage3
from risklens import config, outputs
from risklens.outputs import publish
from risklens.risk_report import OUTPUT_FILES, analyse_risk, rupees, save_risk_results

NAMES = ["a.txt", "b.txt"]


def writer(text: str, names=NAMES):
    def build(folder):
        for name in names:
            (folder / name).write_text(text, encoding="utf-8")
    return build


def contents(folder) -> dict[str, str]:
    return {f.name: f.read_text(encoding="utf-8") for f in folder.iterdir()}


@pytest.fixture
def results(tmp_path):
    """A results folder with one successful run, plus a file of the user's own."""
    folder = tmp_path / "results"
    publish(folder, NAMES, writer("old"))
    (folder / "my_notes.txt").write_text("mine", encoding="utf-8")
    return folder


OLD = {"a.txt": "old", "b.txt": "old", "my_notes.txt": "mine"}


def test_successful_run_replaces_results(results):
    publish(results, NAMES, writer("new"))
    assert contents(results) == {"a.txt": "new", "b.txt": "new", "my_notes.txt": "mine"}
    assert [f.name for f in results.parent.iterdir()] == ["results"]  # no temporary folder left


def test_crash_while_building_keeps_old_results(results):
    def crash(folder):
        (folder / "a.txt").write_text("half finished", encoding="utf-8")
        raise RuntimeError("crash")

    with pytest.raises(RuntimeError):
        publish(results, NAMES, crash)
    assert contents(results) == OLD
    assert [f.name for f in results.parent.iterdir()] == ["results"]


def test_incomplete_results_are_not_published(results):
    with pytest.raises(OSError, match="b.txt"):
        publish(results, NAMES, writer("new", ["a.txt"]))
    assert contents(results) == OLD


@pytest.mark.parametrize("locked_step", ["moving the old file away", "moving the new file in"])
def test_locked_file_brings_back_every_old_result(results, monkeypatch, locked_step):
    """Imitate Windows refusing to replace b.txt because Excel has it open."""
    real_replace = os.replace
    source_folder = "results" if locked_step == "moving the old file away" else "new"

    def replace(source, target):
        if source.name == "b.txt" and source.parent.name == source_folder:
            raise PermissionError("b.txt is open in another program")
        real_replace(source, target)

    monkeypatch.setattr(outputs.os, "replace", replace)
    with pytest.raises(PermissionError):
        publish(results, NAMES, writer("new"))
    assert contents(results) == OLD


def test_locked_file_on_a_first_run_leaves_nothing_behind(tmp_path, monkeypatch):
    real_replace = os.replace

    def replace(source, target):
        if source.name == "b.txt":
            raise PermissionError("locked")
        real_replace(source, target)

    monkeypatch.setattr(outputs.os, "replace", replace)
    with pytest.raises(PermissionError):
        publish(tmp_path / "results", NAMES, writer("new"))
    assert contents(tmp_path / "results") == {}


@pytest.mark.parametrize("stage, setting", [(run_stage2, "STAGE2_FOLDER"), (run_stage3, "STAGE3_FOLDER")])
def test_failed_stage_keeps_old_results_and_says_so(results, monkeypatch, tmp_path, stage, setting):
    monkeypatch.setattr(config, setting, results)
    monkeypatch.setattr(config, "CLEAN_FILE", tmp_path / "missing.csv")
    with pytest.raises(SystemExit) as stop:
        stage.main()
    assert contents(results) == OLD
    assert "STOPPED" in str(stop.value) and "NOT updated" in str(stop.value)


def test_indian_rupee_format():
    assert [rupees(v) for v in (950, 20831.4, 1_000_000, 12_345_678, -1500)] == [
        "INR 950", "INR 20,831", "INR 10,00,000", "INR 1,23,45,678", "INR -1,500"
    ]


def test_risk_reports_are_saved_with_matching_numbers(tmp_path):
    values = np.random.default_rng(9).standard_t(4, 80) * 0.01
    returns = pd.Series(values, index=pd.bdate_range("2024-01-01", periods=80))
    analysis = analyse_risk(returns, (30, 50), (0.99, 0.95), 0.94, 1_000_000)
    publish(tmp_path / "stage3", OUTPUT_FILES, lambda folder: save_risk_results(analysis, folder))

    saved = pd.read_csv(tmp_path / "stage3" / "latest_risk.csv")
    assert saved["var"].tolist() == pytest.approx(analysis.latest["var"].tolist())
    assert saved["es_inr"].tolist() == pytest.approx((saved["es"] * 1_000_000).tolist())

    page = (tmp_path / "stage3" / "risk_report.html").read_text(encoding="utf-8")
    assert page.count('class="plotly-graph-div"') == 6
    first = analysis.latest.iloc[0]
    assert f"{first['var']:.2%}" in page and rupees(first["var_inr"]) in page
    assert "have not been backtested" in page

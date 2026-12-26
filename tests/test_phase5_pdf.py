"""Phase 5 tests: branded PDF risk report generation, Unicode safety, pagination, and API export."""

import pytest

from risklens import pdf_report
from tests.test_v2_amount_unlimited import mock_v2_db  # noqa: F401


def test_safe_text_sanitises_unicode_for_helvetica():
    raw = "₹10,000 − 2.38% → INR 238 · λ=0.94 · χ² · ≠ worst"
    out = pdf_report._safe(raw)
    assert "INR 10,000" in out
    assert "->" in out
    assert "lambda=0.94" in out
    assert "chi^2" in out
    assert "!=" in out
    out.encode("latin-1")  # must not raise


def test_pdf_export_4_stock_10k_and_single_and_50_stock(mock_v2_db):  # noqa: F811
    client, _, all_tickers = mock_v2_db

    # 1) Exact ₹10,000 4-stock PDF with same-portfolio backtest
    r_pdf = client.post(
        "/api/v1/portfolio/export?format=pdf&includeBacktest=true",
        json={
            "mode": "amount",
            "amounts": {"HDFCBANK.NS": 4000, "RELIANCE.NS": 3000, "TCS.NS": 2000, "INFY.NS": 1000},
            "riskFreeRate": 0.065,
        },
    )
    assert r_pdf.status_code == 200, r_pdf.text
    assert r_pdf.headers["content-type"] == "application/pdf"
    assert r_pdf.content.startswith(b"%PDF-")
    assert len(r_pdf.content) > 2000
    assert len(r_pdf.content) < 4_500_000

    # 2) Single-stock PDF without backtest
    r_1 = client.post(
        "/api/v1/portfolio/export?format=pdf&includeBacktest=false",
        json={"mode": "amount", "amounts": {"HDFCBANK.NS": 4000}},
    )
    assert r_1.status_code == 200 and r_1.content.startswith(b"%PDF-")

    # 3) Large 50-stock PDF (cleanly capped table to top 35 + paginated)
    amounts_50 = {tk: 1000.0 for tk in all_tickers[:50]}
    r_50 = client.post(
        "/api/v1/portfolio/export?format=pdf&includeBacktest=false",
        json={"mode": "amount", "amounts": amounts_50},
    )
    assert r_50.status_code == 200 and r_50.content.startswith(b"%PDF-")
    assert len(r_50.content) < 4_500_000

"""Historical Markowitz Mean-Variance Efficient Frontier (long-only).

Pure quantitative calculations: no files, no UI, no network calls.

CONVENTIONS & DISCLOSURES
- Uses historical daily simple returns over the selected common sample period.
- Annualised arithmetic mean return: mu = mean(r_d) * days_per_year
  (required so portfolio mean w' mu matches portfolio variance w' Sigma w exactly).
- Annualised sample covariance: Sigma = cov(r_d, ddof=1) * days_per_year.
- Long-only (0 <= w_i <= max_weight), fully invested (sum(w_i) = 1).
- In-sample historical optimisation only — NOT a forecast of future optimal weights.
  Mean-variance outputs are notoriously sensitive to sample return estimation error.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from scipy.optimize import minimize

from risklens import analytics, config


def _clean_weights(w: np.ndarray, tol: float = 1e-10) -> np.ndarray:
    out = np.where(np.abs(w) < tol, 0.0, w)
    out = np.maximum(out, 0.0)
    total = float(out.sum())
    if total > 0:
        out = out / total
    return out


def _portfolio_stats(
    w: np.ndarray,
    mu: np.ndarray,
    cov: np.ndarray,
    rf: float,
) -> tuple[float, float, float | None]:
    ret = float(w @ mu)
    var = float(w @ cov @ w)
    vol = float(np.sqrt(max(var, 0.0)))
    sharpe = float((ret - rf) / vol) if vol > 1e-10 else None
    return ret, vol, sharpe


def _serialize_point(
    w: np.ndarray,
    tickers: list[str],
    names: dict[str, str],
    mu: np.ndarray,
    cov: np.ndarray,
    rf: float,
    label: str | None = None,
) -> dict[str, Any]:
    ret, vol, sharpe = _portfolio_stats(w, mu, cov, rf)
    hhi = float(np.sum(w * w))
    eff_n = float(1.0 / hhi) if hhi > 0 else None
    weights_map = {t: round(float(val), 6) for t, val in zip(tickers, w)}
    top_idx = int(np.argmax(w))
    out: dict[str, Any] = {
        "expectedReturn": ret,
        "volatility": vol,
        "sharpe": sharpe,
        "hhi": hhi,
        "effectiveN": eff_n,
        "largestHolding": names.get(tickers[top_idx], tickers[top_idx].removesuffix(".NS")),
        "largestWeight": float(w[top_idx]),
        "weights": weights_map,
    }
    if label is not None:
        out["label"] = label
    return out


def _solve_max_return_capped(mu: np.ndarray, max_weight: float) -> np.ndarray:
    """Exact greedy solution to max w' mu s.t. sum(w)=1, 0<=w<=max_weight."""
    n = len(mu)
    order = np.argsort(-mu)
    w = np.zeros(n, dtype=float)
    remaining = 1.0
    for idx in order:
        if remaining <= 1e-12:
            break
        alloc = min(max_weight, remaining)
        w[idx] = alloc
        remaining -= alloc
    return _clean_weights(w)


def _solve_min_variance(
    cov: np.ndarray,
    mu: np.ndarray,
    max_weight: float,
    target_return: float | None = None,
    x0: np.ndarray | None = None,
    maxiter: int = 400,
) -> np.ndarray | None:
    n = len(mu)
    bounds = [(0.0, max_weight)] * n
    constraints: list[dict[str, Any]] = [
        {"type": "eq", "fun": lambda w: float(np.sum(w) - 1.0), "jac": lambda _: np.ones(n)}
    ]
    if target_return is not None:
        constraints.append(
            {
                "type": "eq",
                "fun": lambda w, tr=target_return: float(w @ mu - tr),
                "jac": lambda _: mu,
            }
        )

    init = x0 if x0 is not None else np.full(n, 1.0 / n, dtype=float)

    def obj(w: np.ndarray) -> float:
        return float(w @ cov @ w)

    def grad(w: np.ndarray) -> np.ndarray:
        return 2.0 * (cov @ w)

    res = minimize(
        obj,
        init,
        jac=grad,
        method="SLSQP",
        bounds=bounds,
        constraints=constraints,
        options={"ftol": 1e-12, "maxiter": maxiter},
    )
    if not res.success:
        # Retry once from feasible equal weight if warm start struggled near a kink.
        res_retry = minimize(
            obj,
            np.full(n, 1.0 / n, dtype=float),
            jac=grad,
            method="SLSQP",
            bounds=bounds,
            constraints=constraints,
            options={"ftol": 1e-10, "maxiter": maxiter},
        )
        if not res_retry.success:
            return None
        res = res_retry

    w = _clean_weights(res.x)
    if float(np.max(w)) > max_weight + 1e-4:
        return None
    if target_return is not None and abs(float(w @ mu) - target_return) > 1e-4:
        return None
    return w


def _solve_max_sharpe(
    mu: np.ndarray,
    cov: np.ndarray,
    rf: float,
    max_weight: float,
    seed_points: list[np.ndarray],
    maxiter: int = 400,
) -> np.ndarray | None:
    n = len(mu)
    bounds = [(0.0, max_weight)] * n
    constraints = [
        {"type": "eq", "fun": lambda w: float(np.sum(w) - 1.0), "jac": lambda _: np.ones(n)}
    ]

    def neg_sharpe(w: np.ndarray) -> float:
        vol = float(np.sqrt(max(float(w @ cov @ w), 0.0)))
        if vol <= 1e-10:
            return 1e9
        return -float((w @ mu - rf) / vol)

    best_w: np.ndarray | None = None
    best_val = float("inf")
    for x0 in seed_points:
        res = minimize(
            neg_sharpe,
            x0,
            method="SLSQP",
            bounds=bounds,
            constraints=constraints,
            options={"ftol": 1e-12, "maxiter": maxiter},
        )
        if res.success:
            w = _clean_weights(res.x)
            if float(np.max(w)) <= max_weight + 1e-4:
                val = neg_sharpe(w)
                if val < best_val:
                    best_val = val
                    best_w = w
    return best_w


def _sample_random_portfolios(
    n: int,
    mu: np.ndarray,
    cov: np.ndarray,
    rf: float,
    max_weight: float,
    n_random: int,
    seed: int,
) -> list[dict[str, float]]:
    """Deterministic feasible cloud obeying 0 <= w_i <= max_weight, sum(w) = 1."""
    rng = np.random.default_rng(seed)
    points: list[dict[str, float]] = []
    # Mix concentrated & balanced Dirichlet alphas so the cloud covers interior & edges cleanly.
    alphas = (0.35, 1.0, 2.5)
    attempts = 0
    max_attempts = n_random * 12

    while len(points) < n_random and attempts < max_attempts:
        attempts += 1
        alpha = alphas[attempts % len(alphas)]
        w = rng.dirichlet(np.full(n, alpha))
        if max_weight < 1.0 - 1e-9:
            if float(w.max()) > max_weight:
                # Project smoothly via water-filling redistribution when feasible.
                if max_weight * n >= 1.0 - 1e-9:
                    excess = 0.0
                    fixed = np.zeros(n, dtype=bool)
                    for _ in range(n):
                        over = (w > max_weight) & (~fixed)
                        if not over.any():
                            break
                        excess += float((w[over] - max_weight).sum())
                        w[over] = max_weight
                        fixed[over] = True
                        free = ~fixed
                        if not free.any() or excess <= 1e-12:
                            break
                        free_sum = float(w[free].sum())
                        if free_sum > 0:
                            w[free] += excess * (w[free] / free_sum)
                        else:
                            w[free] += excess / float(free.sum())
                        excess = 0.0
                    if float(w.max()) > max_weight + 1e-6 or abs(float(w.sum()) - 1.0) > 1e-5:
                        continue
                else:
                    continue
        ret, vol, sharpe = _portfolio_stats(w, mu, cov, rf)
        points.append({
            "expectedReturn": round(ret, 6),
            "volatility": round(vol, 6),
            "sharpe": round(sharpe, 4) if sharpe is not None else 0.0,
        })
    return points


def compute_efficient_frontier(
    prices: pd.DataFrame,
    active_weights: dict[str, float],
    *,
    risk_free_rate: float = config.DEFAULT_RISK_FREE_RATE,
    max_weight: float = 1.0,
    names: dict[str, str] | None = None,
    days_per_year: int = config.TRADING_DAYS_PER_YEAR,
    n_frontier: int = 30,
    n_random: int = 360,
    seed: int = 42,
) -> dict[str, Any]:
    """Compute historical long-only Markowitz Efficient Frontier for >= 2 assets."""
    tickers = list(prices.columns)
    n = len(tickers)
    if n < 2:
        raise ValueError("Efficient Frontier requires at least 2 NSE assets to model diversification.")
    if not (0.0 < max_weight <= 1.0):
        raise ValueError("Max weight per asset must be between 0% and 100%.")
    if max_weight * n < 1.0 - 1e-9:
        min_cap_pct = (1.0 / n) * 100.0
        raise ValueError(
            f"A max weight of {max_weight * 100:.0f}% is infeasible for {n} holdings "
            f"(minimum feasible cap is {min_cap_pct:.1f}%)."
        )

    w_active_series = analytics.check_weights(active_weights, tickers)
    w_active = w_active_series.to_numpy(dtype=float)

    returns = analytics.daily_returns(prices)
    mu = (returns.mean() * days_per_year).to_numpy(dtype=float)
    cov = analytics.annualised_covariance(returns, days_per_year).to_numpy(dtype=float)
    # Enforce exact symmetry to guard floating-point asymmetry from pandas cov.
    cov = 0.5 * (cov + cov.T)

    label_map = names or {t: t.removesuffix(".NS") for t in tickers}

    # Keep large portfolios fast inside serverless limits.
    if n > 40:
        n_frontier = min(n_frontier, 18)
        n_random = min(n_random, 220)
        maxiter = 250
    else:
        maxiter = 400

    # 1. Global Minimum Variance (GMV)
    w_gmv = _solve_min_variance(cov, mu, max_weight, target_return=None, maxiter=maxiter)
    if w_gmv is None:
        w_gmv = np.full(n, 1.0 / n, dtype=float)
    gmv_ret, gmv_vol, _ = _portfolio_stats(w_gmv, mu, cov, risk_free_rate)

    # 2. Maximum feasible arithmetic return under max_weight cap
    w_max_ret = _solve_max_return_capped(mu, max_weight)
    max_ret, _, _ = _portfolio_stats(w_max_ret, mu, cov, risk_free_rate)

    # 3. Efficient frontier curve from GMV return up to max return
    frontier_raw: list[dict[str, Any]] = []
    if max_ret - gmv_ret <= 1e-6:
        frontier_raw.append(_serialize_point(w_gmv, tickers, label_map, mu, cov, risk_free_rate))
    else:
        targets = np.linspace(gmv_ret, max_ret, n_frontier)
        prev_w = w_gmv
        for i, tgt in enumerate(targets):
            if i == 0:
                w_pt = w_gmv
            elif i == len(targets) - 1:
                w_pt = w_max_ret
            else:
                w_pt = _solve_min_variance(
                    cov, mu, max_weight, target_return=float(tgt), x0=prev_w, maxiter=maxiter
                )
            if w_pt is None:
                continue
            prev_w = w_pt
            pt = _serialize_point(w_pt, tickers, label_map, mu, cov, risk_free_rate)
            # Keep strictly non-dominated upper frontier (avoid floating noise dips below GMV vol).
            if frontier_raw and pt["volatility"] < frontier_raw[-1]["volatility"] - 1e-6:
                continue
            frontier_raw.append(pt)

    # 4. Maximum Sharpe (Tangency) portfolio — search from several diverse feasible seeds.
    seeds = [np.full(n, 1.0 / n, dtype=float), w_gmv, w_max_ret]
    if float(np.max(w_active)) <= max_weight + 1e-6:
        seeds.append(w_active)
    w_tan = _solve_max_sharpe(mu, cov, risk_free_rate, max_weight, seeds, maxiter=maxiter)
    # Also check frontier points in case SLSQP missed a sharp corner.
    best_sharpe = -float("inf")
    best_w_tan = w_tan
    for cand in [*(np.array([p["weights"][t] for t in tickers]) for p in frontier_raw), w_gmv, w_max_ret]:
        _, c_vol, c_sr = _portfolio_stats(cand, mu, cov, risk_free_rate)
        if c_sr is not None and c_sr > best_sharpe and c_vol > 1e-10:
            best_sharpe = c_sr
            best_w_tan = cand
    if w_tan is not None:
        _, t_vol, t_sr = _portfolio_stats(w_tan, mu, cov, risk_free_rate)
        if t_sr is not None and t_sr >= best_sharpe - 1e-9 and t_vol > 1e-10:
            best_sharpe = t_sr
            best_w_tan = w_tan

    max_sharpe_note: str | None = None
    max_sharpe_point: dict[str, Any] | None = None
    cal_line: list[dict[str, float]] = []
    if best_w_tan is not None and best_sharpe > 1e-6:
        max_sharpe_point = _serialize_point(
            best_w_tan, tickers, label_map, mu, cov, risk_free_rate, label="Max Sharpe (Tangency)"
        )
        max_vol_axis = max(
            max((p["volatility"] for p in frontier_raw), default=gmv_vol),
            float(np.max(np.sqrt(np.maximum(np.diag(cov), 0.0)))),
        )
        cal_end_vol = max(max_sharpe_point["volatility"] * 1.35, min(max_vol_axis * 1.05, max_sharpe_point["volatility"] * 1.8))
        cal_ret = risk_free_rate + best_sharpe * cal_end_vol
        cal_line = [
            {"volatility": 0.0, "expectedReturn": float(risk_free_rate)},
            {"volatility": float(cal_end_vol), "expectedReturn": float(cal_ret)},
        ]
    else:
        max_sharpe_note = (
            f"All feasible portfolios earned less than the risk-free rate ({risk_free_rate * 100:.2f}% p.a.) "
            "over this historical period, so no positive-slope tangency portfolio exists."
        )

    # 5. Individual assets (arithmetic annualised mean & volatility, consistent with Markowitz)
    asset_points = []
    for i, tk in enumerate(tickers):
        a_ret = float(mu[i])
        a_vol = float(np.sqrt(max(float(cov[i, i]), 0.0)))
        a_sr = float((a_ret - risk_free_rate) / a_vol) if a_vol > 1e-10 else None
        asset_points.append({
            "ticker": tk,
            "symbol": tk.removesuffix(".NS"),
            "name": label_map.get(tk, tk.removesuffix(".NS")),
            "expectedReturn": a_ret,
            "volatility": a_vol,
            "sharpe": a_sr,
            "activeWeight": float(w_active[i]),
        })

    # 6. Random feasible cloud
    cloud = _sample_random_portfolios(n, mu, cov, risk_free_rate, max_weight, n_random, seed)

    active_point = _serialize_point(
        w_active, tickers, label_map, mu, cov, risk_free_rate, label="Active Portfolio"
    )
    gmv_point = _serialize_point(
        w_gmv, tickers, label_map, mu, cov, risk_free_rate, label="Min Variance (GMV)"
    )

    return {
        "startDate": prices.index[0].strftime("%Y-%m-%d"),
        "endDate": prices.index[-1].strftime("%Y-%m-%d"),
        "tradingDays": int(len(returns)),
        "holdingCount": n,
        "riskFreeRate": float(risk_free_rate),
        "maxWeight": float(max_weight),
        "daysPerYear": int(days_per_year),
        "returnConvention": "Annualised arithmetic mean (252 × daily mean) — consistent with Markowitz wᵀμ and wᵀΣw. Differs slightly from geometric CAGR shown on Overview.",
        "disclaimer": "In-sample historical optimisation only — NOT a forecast or recommendation. Historical mean returns carry high estimation error and can produce concentrated weights out of sample.",
        "maxSharpeNote": max_sharpe_note,
        "active": active_point,
        "minVariance": gmv_point,
        "maxSharpe": max_sharpe_point,
        "frontier": frontier_raw,
        "capitalAllocationLine": cal_line,
        "assets": asset_points,
        "randomCloud": cloud,
    }

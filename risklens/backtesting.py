"""Compare VaR forecasts with what happened next.

CONVENTIONS
- Loss = -return, so a loss is positive, like VaR.
- Exception: the loss on day t is GREATER than the VaR forecast for day t.
  That forecast was made from returns up to the previous trading day.
- A small p-value is evidence against a model. A large p-value is NOT proof that
  the model is accurate: the test may simply have too little data to tell.
"""

import numpy as np
import pandas as pd
from scipy.special import xlogy
from scipy.stats import binom, binomtest, chi2, norm

from risklens.risk_models import MODELS, tail_probability


def align_losses(returns: pd.Series, rolling: pd.DataFrame) -> pd.DataFrame:
    """Put each VaR (and ES, when present) forecast beside the loss of the day it was made for."""
    dates = returns.index
    outcomes = pd.DataFrame(
        {"date": dates, "last_data_used": dates.to_series().shift(1).to_numpy(), "loss": -returns.to_numpy()}
    )
    columns = ["date", "model", "window", "confidence", "var"]
    if "es" in rolling.columns:
        columns.append("es")
    aligned = rolling[columns].merge(outcomes, on="date", how="left", validate="many_to_one")
    if aligned[["loss", "last_data_used"]].isna().any().any():
        raise ValueError("A VaR forecast has no matching portfolio return.")
    aligned["exception"] = aligned["loss"] > aligned["var"]
    return aligned.sort_values(["confidence", "window", "model", "date"], ascending=[False, True, True, True],
                               ignore_index=True)


# --- Likelihood-ratio statistics. They accept single numbers or arrays. ---


def kupiec_statistic(exceptions, days, probability):
    """Is the exception RATE equal to the promised one?

    LR = 2 * [log-likelihood with the observed rate - log-likelihood with the promised rate]
    """
    rate = np.asarray(exceptions) / days
    observed = xlogy(exceptions, rate) + xlogy(days - np.asarray(exceptions), 1 - rate)
    promised = xlogy(exceptions, probability) + xlogy(days - np.asarray(exceptions), 1 - probability)
    return np.maximum(2 * (observed - promised), 0.0)


def transition_counts(hits: np.ndarray):
    """Count day-to-day moves. n01 = a day without an exception followed by one with it."""
    today, tomorrow = hits[..., :-1], hits[..., 1:]
    n11 = (today & tomorrow).sum(axis=-1)
    n10 = (today & ~tomorrow).sum(axis=-1)
    n01 = (~today & tomorrow).sum(axis=-1)
    n00 = (~today & ~tomorrow).sum(axis=-1)
    return n00, n01, n10, n11


def independence_statistic(n00, n01, n10, n11):
    """Is an exception equally likely after a quiet day and after an exception?"""
    def share(part, whole):
        return np.divide(part, whole, out=np.zeros(np.shape(part), dtype=float), where=np.asarray(whole) > 0)

    n00, n01, n10, n11 = (np.asarray(n) for n in (n00, n01, n10, n11))
    after_quiet, after_exception = share(n01, n00 + n01), share(n11, n10 + n11)
    overall = share(n01 + n11, n00 + n01 + n10 + n11)
    separate = (xlogy(n00, 1 - after_quiet) + xlogy(n01, after_quiet)
                + xlogy(n10, 1 - after_exception) + xlogy(n11, after_exception))
    together = xlogy(n00 + n10, 1 - overall) + xlogy(n01 + n11, overall)
    return np.maximum(2 * (separate - together), 0.0)


def simulated_p_value(observed: float, simulated: np.ndarray) -> float:
    """Share of simulated statistics at least as large as the observed one."""
    return float((1 + (simulated >= observed - 1e-9).sum()) / (len(simulated) + 1))


def exact_binomial_p_value(exceptions: int, days: int, probability: float) -> float:
    """Exact two-sided binomial test p-value for H0: true exception rate == probability."""
    return float(binomtest(exceptions, days, probability).pvalue)


def basel_zone(exceptions: int) -> tuple[str, float]:
    """Basel 250-day 99% VaR traffic-light zone and capital scaling multiplier (plus factor)."""
    multipliers = {5: 3.40, 6: 3.50, 7: 3.65, 8: 3.75, 9: 3.85}
    if exceptions <= 4:
        return "Green", 3.00
    if exceptions <= 9:
        return "Yellow", multipliers[exceptions]
    return "Red", 4.00


def basel_traffic_light(
    aligned: pd.DataFrame, window: int, confidence: float = 0.99, days: int = 250
) -> pd.DataFrame:
    """Classify each model on the latest `days` (default 250) 99% VaR forecasts."""
    part = aligned.query("window == @window and confidence == @confidence")
    rows = []
    for model in MODELS:
        sub = part[part["model"] == model].sort_values("date").tail(days)
        if sub.empty:
            continue
        hits = int(sub["exception"].sum())
        n = len(sub)
        zone, mult = basel_zone(hits) if n == 250 and round(confidence, 4) == 0.99 else ("N/A", np.nan)
        rows.append({
            "model": model,
            "days": n,
            "first_date": sub["date"].min(),
            "last_date": sub["date"].max(),
            "exceptions": hits,
            "zone": zone,
            "multiplier": mult,
        })
    return pd.DataFrame(rows)


def run_tests(hits: np.ndarray, probability: float, draws: int = 5000, seed: int = 2026) -> dict:
    """Kupiec, Christoffersen independence and conditional coverage tests for one model.

    The textbook p-values use a chi-square approximation that needs many exceptions.
    With few exceptions, the simulated p-values are the safer guide:
      independence : shuffle the same exceptions into random order
      coverage     : draw independent days with exactly the promised exception rate
    """
    hits = np.asarray(hits, dtype=bool)
    days, exceptions = len(hits), int(hits.sum())
    n00, n01, n10, n11 = (int(n) for n in transition_counts(hits))
    kupiec = float(kupiec_statistic(exceptions, days, probability))
    result = {
        "days": days, "expected": days * probability, "exceptions": exceptions, "rate": exceptions / days,
        "kupiec_lr": kupiec, "kupiec_p": float(chi2.sf(kupiec, 1)),
        "binomial_p": exact_binomial_p_value(exceptions, days, probability),
        "pairs": n11, "rate_after_quiet_day": np.nan, "rate_after_exception": np.nan,
        "independence_lr": np.nan, "independence_p": np.nan, "independence_p_simulated": np.nan,
        "conditional_lr": np.nan, "conditional_p": np.nan, "conditional_p_simulated": np.nan,
    }
    # With no exception that has a next day, clustering cannot be measured at all.
    if n10 + n11 == 0 or n00 + n01 == 0:
        return result

    independence = float(independence_statistic(n00, n01, n10, n11))
    conditional = kupiec + independence
    random = np.random.default_rng(seed)
    shuffled = random.permuted(np.broadcast_to(hits, (draws, days)), axis=1)
    model_is_right = random.random((draws, days)) < probability
    simulated_conditional = (
        kupiec_statistic(model_is_right.sum(axis=1), days, probability)
        + independence_statistic(*transition_counts(model_is_right))
    )
    result.update(
        rate_after_quiet_day=n01 / (n00 + n01), rate_after_exception=n11 / (n10 + n11),
        independence_lr=independence, independence_p=float(chi2.sf(independence, 1)),
        independence_p_simulated=simulated_p_value(
            independence, independence_statistic(*transition_counts(shuffled))),
        conditional_lr=conditional, conditional_p=float(chi2.sf(conditional, 2)),
        conditional_p_simulated=simulated_p_value(conditional, simulated_conditional),
    )
    return result


def common_dates(aligned: pd.DataFrame) -> pd.DataFrame:
    """Keep only the dates for which every window has a forecast."""
    return aligned[aligned["date"] >= aligned.groupby("window")["date"].min().max()]


def backtest(aligned: pd.DataFrame) -> pd.DataFrame:
    """Test every model on the dates that all windows share, so the comparison is fair."""
    common = common_dates(aligned)
    rows = []
    for (confidence, window, model), part in common.groupby(["confidence", "window", "model"]):
        hits = part.sort_values("date")["exception"].to_numpy()
        rows.append({"confidence": confidence, "window": window, "model": model,
                     "first_date": part["date"].min(), "last_date": part["date"].max(),
                     **run_tests(hits, tail_probability(confidence))})
    table = pd.DataFrame(rows)
    table["model"] = pd.Categorical(table["model"], MODELS, ordered=True)
    table = table.sort_values(["confidence", "window", "model"], ascending=[False, True, True], ignore_index=True)
    return table.astype({"model": str})


def acerbi_szekely_stats(
    losses: np.ndarray, vars_: np.ndarray, es_values: np.ndarray, probability: float
) -> dict[str, float]:
    """Acerbi-Szekely (2014) Z1 (severity) and Z2 (count + severity) Expected Shortfall tests.

    Positive-loss convention:
      Z1 = 1 - mean(L_t / ES_t | L_t > VaR_t)
      Z2 = 1 - sum(L_t * 1(L_t > VaR_t) / ES_t) / (N * p)
    Under a calibrated model, E[Z1] = E[Z2] = 0. Negative values mean risk is understated.
    """
    losses = np.asarray(losses, dtype=float)
    vars_ = np.asarray(vars_, dtype=float)
    es_values = np.asarray(es_values, dtype=float)
    if (es_values <= 0).any() or not np.isfinite(es_values).all():
        return {"exceptions": int((losses > vars_).sum()), "mean_loss_over_es": np.nan,
                "max_loss_over_es": np.nan, "z1": np.nan, "z2": np.nan}
    hits = losses > vars_
    exc_count = int(hits.sum())
    ratios = losses[hits] / es_values[hits]
    z1 = 1.0 - float(ratios.mean()) if exc_count > 0 else np.nan
    z2 = 1.0 - float(ratios.sum()) / (len(losses) * probability)
    return {
        "exceptions": exc_count,
        "mean_loss_over_es": float(ratios.mean()) if exc_count > 0 else np.nan,
        "max_loss_over_es": float(ratios.max()) if exc_count > 0 else np.nan,
        "z1": z1,
        "z2": z2,
    }


def normal_z2_reference(days: int, probability: float, draws: int = 4000, seed: int = 2026) -> np.ndarray:
    """Simulated Z2 distribution under i.i.d. standard normal returns (benchmark reference only)."""
    rng = np.random.default_rng(seed)
    z_crit = norm.ppf(1 - probability)
    es_mult = norm.pdf(z_crit) / probability
    samples = rng.standard_normal((draws, days))
    return 1.0 - (samples * (samples > z_crit)).sum(axis=1) / (days * probability * es_mult)


def es_backtest(aligned: pd.DataFrame, draws: int = 4000, seed: int = 2026) -> pd.DataFrame:
    """Expected Shortfall backtest table on common comparison dates (requires 'es' column)."""
    if "es" not in aligned.columns:
        return pd.DataFrame()
    common = common_dates(aligned)
    ref_cache: dict[tuple[int, float], np.ndarray] = {}
    rows = []
    for (confidence, window, model), part in common.groupby(["confidence", "window", "model"]):
        p = tail_probability(confidence)
        stats = acerbi_szekely_stats(
            part["loss"].to_numpy(), part["var"].to_numpy(), part["es"].to_numpy(), p
        )
        key = (len(part), p)
        if key not in ref_cache:
            ref_cache[key] = normal_z2_reference(len(part), p, draws=draws, seed=seed)
        ref = ref_cache[key]
        cutoff_5 = float(np.quantile(ref, 0.05))
        ref_p = float((1 + (ref <= stats["z2"]).sum()) / (len(ref) + 1)) if np.isfinite(stats["z2"]) else np.nan
        rows.append({
            "confidence": confidence, "window": window, "model": model, "days": len(part),
            **stats, "normal_ref_5pct": cutoff_5, "normal_ref_p": ref_p,
        })
    table = pd.DataFrame(rows)
    table["model"] = pd.Categorical(table["model"], MODELS, ordered=True)
    table = table.sort_values(["confidence", "window", "model"], ascending=[False, True, True], ignore_index=True)
    return table.astype({"model": str})


def exceptions_by_year(aligned: pd.DataFrame, window: int, confidence: float) -> pd.DataFrame:
    """Exceptions per calendar year. This shows clustering that an average hides."""
    part = aligned.query("window == @window and confidence == @confidence")
    counts = part.pivot_table(index=part["date"].dt.year, columns="model", values="exception", aggfunc="sum")
    available = [m for m in MODELS if m in counts.columns]
    counts = counts[available].astype(int)
    days = part[part["model"] == available[0]].groupby(part["date"].dt.year).size()
    counts.insert(0, "days", days)
    counts.insert(1, "expected", days * tail_probability(confidence))
    return counts.rename_axis("year").rename_axis(None, axis=1).reset_index()


def kupiec_power(days_options: list[int], confidence_levels: tuple[float, ...], significance: float) -> pd.DataFrame:
    """How often would the Kupiec test catch a model whose true exception rate is DOUBLE the promise?

    Calculated exactly from the binomial distribution, without simulation.
    """
    rows = []
    for confidence in confidence_levels:
        probability = tail_probability(confidence)
        for days in days_options:
            counts = np.arange(days + 1)
            rejected = chi2.sf(kupiec_statistic(counts, days, probability), 1) < significance
            accepted = counts[~rejected]
            rows.append({
                "confidence": confidence, "days": days, "expected": days * probability,
                "fewest_not_rejected": int(accepted.min()), "most_not_rejected": int(accepted.max()),
                "chance_of_catching": float(binom.pmf(counts[rejected], days, 2 * probability).sum()),
            })
    return pd.DataFrame(rows)

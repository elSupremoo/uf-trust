"""Prediction intervals: conformalized quantile regression (CQR) and adaptive conformal inference (ACI).

CQR (Romano, Patterson and Candes, 2019) widens or narrows a pair of quantile forecasts [lo, hi] by a
constant learned on calibration data so that, for exchangeable data, the interval covers the truth with
probability at least 1 - alpha.

Plant data drift, so exchangeability fails going forward. ACI (Gibbs and Candes, 2021) adjusts the level
online: after each outcome is revealed, alpha_t <- alpha_t + gamma * (alpha - miss), so the interval
widens after misses and narrows after hits, and long-run coverage stays near 1 - alpha even under drift.
Here an outcome for a forecast made at time t with horizon h is only revealed at t + h, so updates are
applied in order of reveal time, never before.
"""
import numpy as np


def conformal_quantile(scores, alpha, cap=False):
    """The ceil((n+1)(1-alpha))-th smallest score. When that rank exceeds n the exact answer is an
    infinite interval; with cap=True the largest observed score is returned instead (used by ACI, whose
    level can drift below 1/(n+1), so that widths stay finite and comparable)."""
    scores = np.sort(np.asarray(scores, float))
    n = len(scores)
    if n == 0:
        return np.inf
    k = int(np.ceil((n + 1) * (1 - alpha)))
    if k > n:
        return float(scores[-1]) if cap else np.inf
    return float(scores[max(k, 1) - 1])


def cqr_scores(lo, hi, y):
    return np.maximum(np.asarray(lo) - y, np.asarray(y) - hi)


def cqr_interval(lo, hi, q):
    return np.asarray(lo) - q, np.asarray(hi) + q


def coverage(lo, hi, y):
    y = np.asarray(y)
    return float(np.mean((y >= lo) & (y <= hi)))


def aci_intervals(lo, hi, y, t_made, t_revealed, cal_scores, alpha=0.1, gamma=0.005):
    """Online ACI over a test stream.

    lo, hi       base quantile forecasts for each test point
    y            outcomes
    t_made       time each forecast is issued; t_revealed when its outcome becomes known (t_made + h)
    cal_scores   CQR scores from calibration data; revealed test scores are added as they arrive
    Returns (lower, upper, alpha_path) in the original order. When alpha_t falls so low that the exact
    interval would be infinite, the largest score seen so far is used (see conformal_quantile).
    """
    lo, hi, y = map(np.asarray, (lo, hi, y))
    t_made, t_revealed = np.asarray(t_made), np.asarray(t_revealed)
    order = np.argsort(t_made, kind="stable")
    reveal_order = np.argsort(t_revealed, kind="stable")
    scores = list(np.asarray(cal_scores, float))
    lower, upper, alphas = np.empty(len(y)), np.empty(len(y)), np.empty(len(y))
    alpha_t, r = alpha, 0
    issued = np.zeros(len(y), bool)
    for i in order:
        while r < len(reveal_order) and t_revealed[reveal_order[r]] <= t_made[i]:
            j = reveal_order[r]
            r += 1
            if not issued[j]:
                continue  # its forecast was never issued before the reveal; cannot happen with h > 0
            miss = not (lower[j] <= y[j] <= upper[j])
            alpha_t = float(np.clip(alpha_t + gamma * (alpha - miss), 1e-3, 0.999))
            scores.append(max(lo[j] - y[j], y[j] - hi[j]))
        q = conformal_quantile(scores, alpha_t, cap=True)
        lower[i], upper[i], alphas[i] = lo[i] - q, hi[i] + q, alpha_t
        issued[i] = True
    return lower, upper, alphas

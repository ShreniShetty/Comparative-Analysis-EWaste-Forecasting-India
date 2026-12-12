"""
Driver-based model: e-waste as a lifetime-delayed response to past spending.

E(y) = k * sum_{a=1..15} w(a) * D(y - a)

D is a spending measure (proxy for equipment put on the market; no public unit-sales
series by category was found), w(a) a discretised Weibull lifetime distribution, and
k the only fitted parameter. Primary specification, fixed before evaluation:
household consumption, mean lifetime 7 years, shape 2. Other settings are sensitivity
checks and must not be used to pick a winner.

This is NOT the CPCB sales-lifespan method: the driver is total household consumption,
not sales of the notified equipment.
"""
import math
import os
import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROC = os.path.join(ROOT, 'data', 'processed')
OUT = os.path.join(ROOT, 'outputs', 'model_results')
MAX_AGE, SHAPE = 15, 2.0
ALT_2023_24 = 1751236.0  # Rajya Sabha AU 2384, answered 16 Dec 2024

hist = pd.read_csv(os.path.join(PROC, 'national_ewaste_full.csv'))
drivers = pd.read_csv(os.path.join(PROC, 'drivers_worldbank.csv')).set_index('year')


def lifetime_weights(mean_life):
    scale = mean_life / math.gamma(1 + 1 / SHAPE)
    cdf = lambda t: 1 - math.exp(-((t / scale) ** SHAPE))
    w = np.array([cdf(a + 0.5) - cdf(a - 0.5) for a in range(1, MAX_AGE + 1)])
    return w / w.sum()


def extended(column, last_year=2030):
    """Extend the driver at its mean growth rate over the latest ten years."""
    s = drivers[column].copy()
    end = s.index.max()
    growth = (s[end] / s[end - 10]) ** 0.1
    for y in range(end + 1, last_year + 1):
        s.loc[y] = s[y - 1] * growth
    return s


def feature(column, mean_life, years):
    s, w = extended(column), lifetime_weights(mean_life)
    return np.array([sum(w[a - 1] * s[y - a] for a in range(1, MAX_AGE + 1)) for y in years])


def fit_k(x, y):
    return float(np.dot(x, y) / np.dot(x, x))


def rolling_origin(column, mean_life, y):
    x = feature(column, mean_life, hist.fy_start)
    preds = np.array([fit_k(x[:k], y[:k]) * x[k] for k in range(4, len(y))])
    return y[4:] - preds, preds


def main():
    series = {'A': hist.ewaste_generated_tonnes.values.astype(float)}
    series['B'] = series['A'].copy()
    series['B'][list(hist.financial_year).index('2023-24')] = ALT_2023_24
    metrics, forecasts = [], []
    for column in ['household_consumption_const', 'gdp_per_capita_const']:
        for life in [5, 7, 9]:
            primary = column == 'household_consumption_const' and life == 7
            for name, y in series.items():
                err, _ = rolling_origin(column, life, y)
                metrics.append({
                    'series': name, 'driver': column, 'mean_life_years': life, 'primary': primary,
                    'MAE_tonnes': round(float(np.abs(err).mean())),
                    'RMSE_tonnes': round(float(np.sqrt((err ** 2).mean()))),
                    'MAPE_pct': round(float(np.mean(np.abs(err) / y[4:]) * 100), 1),
                })
                x = feature(column, life, hist.fy_start)
                k = fit_k(x, y)
                years = list(range(2025, 2031))
                for start, value in zip(years, k * feature(column, life, years)):
                    forecasts.append({'series': name, 'driver': column, 'mean_life_years': life,
                                      'primary': primary, 'fy_start': start,
                                      'forecast_tonnes': round(float(value))})
    pd.DataFrame(metrics).to_csv(os.path.join(OUT, 'driver_model_metrics.csv'), index=False)
    pd.DataFrame(forecasts).to_csv(os.path.join(OUT, 'driver_model_forecasts.csv'), index=False)
    print(pd.DataFrame(metrics).to_string(index=False))
    f = pd.DataFrame(forecasts)
    print(f[f.fy_start == 2030].to_string(index=False))


if __name__ == '__main__':
    main()

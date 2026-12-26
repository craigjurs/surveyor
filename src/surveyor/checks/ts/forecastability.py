"""ts.forecastability: is there a pattern in time, or only noise?"""

from __future__ import annotations

from typing import Any

import numpy as np

from surveyor.checks.ts._shared import (
    FORECASTING,
    REQUIRES,
    TOO_FEW_TIMES,
    preparation_note,
    prepared,
    score_series,
)
from surveyor.core.check import Check, CheckResult, Explanation
from surveyor.core.context import SurveyContext
from surveyor.core.registry import register_check
from surveyor.core.scoring import ramp
from surveyor.timeseries.panel import MIN_TIMES, build_panel
from surveyor.timeseries.stats import ljung_box, spectral_entropy
from surveyor.timeseries.timing import acf, pacf

MIN_POINTS = 16
SHOWN_LAGS = 60
SLOW = 0.9
"""An autocorrelation at lag 1 from which the series is called slow."""


@register_check
class Forecastability(Check):
    id = "ts.forecastability"
    version = "1.0.0"
    investigate = ("forecast-readiness",)
    category = "temporal"
    title = "Forecastability"
    applies_to = FORECASTING
    requires = REQUIRES
    explanation = Explanation(
        what="Splits the series into waves of different lengths and looks at how its movement "
        "is spread over them. One number, the spectral entropy, says how even the spread is: "
        "1 is pure noise, near 0 is one clean rhythm.",
        why="A model can only forecast what repeats. A series whose movement is spread evenly "
        "over all wave lengths has nothing that repeats.",
        bad_means="The series looks like noise. Even a good model may not beat the simplest "
        "forecast.",
        analogy="A radio tuned to a station gives you a tune you can hum along with. Between "
        "stations there is only hiss, and nobody can hum the next second of hiss.",
        learn_more=["spectral-entropy", "frequency-and-seasonality"],
    )

    def run(self, ctx: SurveyContext) -> CheckResult:
        panel = build_panel(ctx)
        if panel.n_times < MIN_TIMES:
            return self.skip(TOO_FEW_TIMES)
        items = [p for p in prepared(ctx) if len(p.y) >= MIN_POINTS]
        if not items:
            return self.skip(f"needs {MIN_POINTS} observations in a row")
        m = panel.m
        found = []
        for item in items:
            y = item.y
            entropy = spectral_entropy(y)
            r = acf(y, max(m, 1))
            q, p_value = ljung_box(y, max(1, min(2 * m, len(y) // 5)))
            found.append(
                {
                    # A series that never moves is as predictable as a series can be.
                    "spectral_entropy": 0.0 if np.isnan(entropy) else entropy,
                    "acf_lag_1": float(r[1]) if len(r) > 1 else 0.0,
                    "acf_lag_m": float(r[m]) if len(r) > m else 0.0,
                    "ljung_box_q": q,
                    "ljung_box_p": p_value,
                }
            )
        scores = [ramp(f["spectral_entropy"], good=0.60, bad=0.95) for f in found]
        score, spread = score_series(ctx, panel, scores, found)
        if panel.is_panel:
            # The numbers of the series in the middle, so that they belong together.
            typical = found[int(np.argsort(scores, kind="stable")[len(scores) // 2])]
        else:
            typical = found[0]
        entropy = typical["spectral_entropy"]
        if entropy >= 0.95:
            reading = "close to noise; even a good model may not beat a naive forecast"
        elif entropy >= 0.80:
            reading = "mostly noise, with a weak pattern"
        elif entropy >= 0.60:
            reading = "a pattern with a good deal of noise around it"
        else:
            reading = "a clear pattern in time"
        if entropy < 0.60 and typical["acf_lag_1"] >= SLOW:
            # A series that wanders at random has the same spectrum as one with a real trend.
            reading += (
                ". The series moves slowly, and this number can't tell a trend from a series "
                "that wanders at random: `ts.baseline_backtest` says how far ahead it holds"
            )
        of = "of a typical series " if panel.is_panel else ""
        evidence: dict[str, Any] = {
            **typical,
            "ljung_box_lags": max(1, min(2 * m, len(items[0].y) // 5)),
            **spread,
            **preparation_note(panel, items),
            **panel.evidence(),
        }
        if not panel.is_panel:
            lags = min(SHOWN_LAGS, max(2 * m, 20), len(items[0].y) - 1)
            r = acf(items[0].y, lags)
            partial = pacf(items[0].y, lags)
            band = 1.96 / float(np.sqrt(len(items[0].y)))
            evidence["noise_band"] = band

            def bars(title: str, name: str, values: Any) -> dict[str, Any]:
                return {
                    "title": title,
                    "kind": "bar",
                    "data": {
                        "x_label": "Steps earlier (lag)",
                        "y_label": name,
                        "series": [
                            {
                                "name": name,
                                "x": list(range(1, len(values))),
                                "y": [float(v) for v in values[1:]],
                            }
                        ],
                    },
                }

            evidence["_figures"] = [
                bars(
                    "How much the series looks like itself some steps earlier "
                    f"(autocorrelation). Bars within {band:.2f} of zero are noise",
                    "Autocorrelation",
                    r,
                ),
                bars(
                    "What each lag still adds once the shorter lags are accounted for "
                    "(partial autocorrelation)",
                    "Partial autocorrelation",
                    partial,
                ),
            ]
        advice = []
        if score < self._pass_at:
            advice.append(
                "Compare every model with a naive forecast before you trust it. Look for "
                "outside drivers, such as prices, weather or the calendar, and try a coarser "
                "frequency: weekly totals are often steadier than daily values."
            )
            advice.append(
                "Give a range with any forecast of this series, taken from its past spread, "
                "and not one number."
            )
        return self.result(
            score=score,
            summary=f"Spectral entropy {of}{entropy:.2f}: {reading}.",
            evidence=evidence,
            recommendations=advice,
        )

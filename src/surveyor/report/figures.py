"""Draws figure specs from ``evidence["_figures"]`` as inline SVG (SPEC-00 4.9).

A spec is ``{"title", "kind", "data"}`` with ``kind`` one of ``line``, ``bar`` or ``scatter`` and::

    data = {"x_label": str, "y_label": str,
            "series": [{"name": str, "x": [...], "y": [...]}, ...]}

Three optional keys: ``data["markers"] = False`` draws lines without a dot on every point (for
long series), a scatter series may carry ``"size"`` (one marker area for each point), and
``data["annotations"] = [{"x", "y", "text"}, ...]`` writes labels into the plot.

Without matplotlib, or for a spec this module cannot draw, the report shows the data as a table.
"""

from __future__ import annotations

import io
import logging
import re
from collections.abc import Mapping
from importlib.util import find_spec
from typing import Any

logger = logging.getLogger("surveyor.report")

KINDS = ("line", "bar", "scatter")
_COLOURS = (
    "#257de0",
    "#f47230",
    "#00b894",
    "#f2a600",
    "#ee7fac",
    "#008a17",
    "#6a4ce2",
    "#ec4647",
    "#5c6b7a",
    "#8a5a2b",
)
_INK = "#7a7a7a"  # readable on both the light and the dark page
_METADATA = re.compile(r"<metadata>.*?</metadata>", re.DOTALL)


def has_matplotlib() -> bool:
    return find_spec("matplotlib") is not None


def to_svg(spec: Mapping[str, Any]) -> str | None:
    """SVG markup, or None when the figure cannot be drawn here."""
    series = _series(spec)
    if not series or spec.get("kind") not in KINDS or not has_matplotlib():
        return None
    try:
        return _draw(spec, series)
    except Exception as exc:  # a bad figure must not lose the report
        logger.warning("Could not draw a figure: %s", type(exc).__name__)
        return None


def to_table(spec: Mapping[str, Any]) -> tuple[list[str], list[list[Any]]] | None:
    """Headers and rows for the same data, or None when the data has another shape."""
    series = _series(spec)
    if not series:
        return None
    data = spec["data"]
    headers = ["Series", str(data.get("x_label") or "x"), str(data.get("y_label") or "y")]
    rows = [
        [str(s.get("name", "")), x, y] for s in series for x, y in zip(s["x"], s["y"], strict=True)
    ]
    return headers, rows


def _series(spec: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    data = spec.get("data")
    series = data.get("series") if isinstance(data, Mapping) else None
    if not isinstance(series, list) or not 0 < len(series) <= len(_COLOURS):
        return []
    for s in series:
        if not (
            isinstance(s, Mapping)
            and isinstance(s.get("x"), list)
            and isinstance(s.get("y"), list)
            and len(s["x"]) == len(s["y"])
            and ("size" not in s or (isinstance(s["size"], list) and len(s["size"]) == len(s["x"])))
        ):
            return []
    return series


def _draw(spec: Mapping[str, Any], series: list[Mapping[str, Any]]) -> str:
    import matplotlib
    from matplotlib.backends.backend_svg import FigureCanvasSVG
    from matplotlib.figure import Figure

    data = spec["data"]
    style: dict[Any, Any] = {
        "svg.hashsalt": "surveyor",  # stable element IDs
        "svg.fonttype": "none",
        "font.family": "sans-serif",
        "font.size": 9,
        **{k: _INK for k in ("text.color", "axes.labelcolor", "xtick.color", "ytick.color")},
    }
    with matplotlib.rc_context(style):
        figure = Figure(figsize=(6.4, 3.0), layout="constrained")
        FigureCanvasSVG(figure)
        axes = figure.add_subplot()
        kind = spec["kind"]
        width = 0.8 / len(series)
        for i, (s, colour) in enumerate(zip(series, _COLOURS, strict=False)):
            name = str(s.get("name", ""))
            y = [float("nan") if v is None else v for v in s["y"]]
            if kind == "line":
                dots = data.get("markers", True)
                axes.plot(
                    s["x"],
                    y,
                    color=colour,
                    linewidth=2 if dots else 1.4,
                    marker="o" if dots else None,
                    label=name,
                )
            elif kind == "scatter":
                axes.scatter(s["x"], y, color=colour, s=s.get("size", 36), label=name, linewidths=0)
            else:
                offset = (i - (len(series) - 1) / 2) * width
                places = [p + offset for p in range(len(y))]
                axes.bar(places, y, width * 0.92, color=colour, label=name)
        if kind == "bar":
            axes.set_xticks(range(len(series[0]["x"])), [str(x) for x in series[0]["x"]])
        for note in data.get("annotations") or []:
            axes.annotate(
                str(note["text"]),
                (note["x"], note["y"]),
                ha="center",
                va="center",
                fontsize=11,
                fontweight="bold",
                color="#111111",
                bbox={"boxstyle": "circle,pad=0.25", "fc": "#ffffff", "ec": _INK, "alpha": 0.9},
            )
        axes.set_xlabel(str(data.get("x_label") or ""))
        axes.set_ylabel(str(data.get("y_label") or ""))
        axes.spines[["top", "right"]].set_visible(False)
        axes.spines[["left", "bottom"]].set_color(_INK)
        axes.grid(axis="y", color=_INK, alpha=0.2, linewidth=0.6)
        axes.set_axisbelow(True)
        if len(series) > 1:
            axes.legend(frameon=False)
        buffer = io.StringIO()
        figure.savefig(buffer, format="svg", transparent=True, metadata={"Date": None})
    svg = buffer.getvalue()
    return _METADATA.sub("", svg[svg.index("<svg") :])

"""Weather risk rules: the single source of truth for checkpoints and the heatmap."""

from bisect import bisect_right
from enum import IntEnum


class Risk(IntEnum):
    LOW = 0
    MODERATE = 1
    HIGH = 2
    SEVERE = 3
    NO_TRAVEL = 4


# Where Moderate, High, Severe and No Travel begin.
THRESHOLDS = {
    "wind": (25, 35, 45, 55),  # mph
    "rain": (0.10, 0.25, 0.50, 1.00),  # in/hr
    "snow": (0.5, 1.0, 2.0, 3.0),  # in/hr
}


def classify(condition: str, value: float, load_lb: float = 0) -> Risk:
    """Risk level of one condition. A value shared by two bands takes the riskier one,
    except at the top: the rules say wind >= 55, but rain > 1.00 and snow > 3.0."""
    *lower, top = THRESHOLDS[condition]
    if value > top or (condition == "wind" and value == top):
        return Risk.NO_TRAVEL
    level = Risk(bisect_right(lower, value))

    if condition == "wind":
        if level == Risk.SEVERE and load_lb > 30_000:
            return Risk.NO_TRAVEL
        if level == Risk.HIGH and load_lb > 40_000:
            return Risk.SEVERE
    return level


def classify_all(wind: float, rain: float, snow: float, load_lb: float) -> Risk:
    """A checkpoint is as risky as its worst condition."""
    return max(classify("wind", wind, load_lb), classify("rain", rain), classify("snow", snow))


def score(condition: str, value: float, load_lb: float = 0) -> float:
    """Continuous risk for the heatmap: the whole part is the `classify` level and the
    fraction is how far the value sits through its own threshold band."""
    level = classify(condition, value, load_lb)
    if level == Risk.NO_TRAVEL:
        return float(level)
    bounds = (0, *THRESHOLDS[condition])
    band = min(bisect_right(bounds, value) - 1, len(bounds) - 2)
    fraction = (value - bounds[band]) / (bounds[band + 1] - bounds[band])
    return level + min(fraction, 0.99)

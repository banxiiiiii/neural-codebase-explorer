def last_seen(history):
    """Carry the newest value forward."""
    return history[-1]


def linear_step(history):
    """Extend the recent trend."""
    return 2 * history[-1] - history[-2]


def seasonal(history, period):
    """Repeat a previous season."""
    return history[-period]


def mean_estimate(history):
    """Estimate from all previous observations."""
    return sum(history) / len(history)


def blend(left, right, weight):
    """Combine two forecasts by weight."""
    return weight * left + (1 - weight) * right


def horizon(value, slope, days):
    """Produce estimates for several future days."""
    return [value + slope * (i + 1) for i in range(days)]


def predict_series(operation, *args):
    """Dispatch a request to the selected operation."""
    handlers = {
        "last_seen": last_seen,
        "linear_step": linear_step,
        "seasonal": seasonal,
        "mean_estimate": mean_estimate,
        "blend": blend,
        "horizon": horizon,
    }
    return handlers[operation](*args)

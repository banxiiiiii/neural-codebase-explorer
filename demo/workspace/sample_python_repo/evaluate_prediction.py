def errors(predictions, actuals):
    """Compute signed residuals."""
    return [p - a for p, a in zip(predictions, actuals)]


def mean_absolute(residuals):
    """Average absolute forecast errors."""
    return sum(abs(v) for v in residuals) / len(residuals)


def mean_square(residuals):
    """Average squared prediction errors."""
    return sum(v * v for v in residuals) / len(residuals)


def within_bounds(estimate, actual, margin):
    """Check whether a prediction was close enough."""
    return abs(estimate - actual) <= margin


def worst_case(residuals):
    """Locate the largest absolute miss."""
    return max(abs(v) for v in residuals)


def coverage(flags):
    """Measure the fraction of good predictions."""
    return sum(flags) / len(flags)


def evaluate_prediction(operation, *args):
    """Dispatch a request to the selected operation."""
    handlers = {
        "errors": errors,
        "mean_absolute": mean_absolute,
        "mean_square": mean_square,
        "within_bounds": within_bounds,
        "worst_case": worst_case,
        "coverage": coverage,
    }
    return handlers[operation](*args)

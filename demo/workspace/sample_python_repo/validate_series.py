def enough_history(history, minimum):
    """Check for enough past samples."""
    return len(history) >= minimum


def strict_dates(dates):
    """Check timestamps increase strictly."""
    return all(a < b for a, b in zip(dates, dates[1:]))


def allow_scale(scale):
    """Reject invalid normalization denominators."""
    return scale > 0


def complete(values):
    """Check every reading is present."""
    return all(v is not None for v in values)


def unique_keys(keys):
    """Detect duplicate identifiers."""
    return len(set(keys)) == len(keys)


def positive_window(days):
    """Validate the number of forecast days."""
    return isinstance(days, int) and days > 0


def validate_series(operation, *args):
    """Dispatch a request to the selected operation."""
    handlers = {
        "enough_history": enough_history,
        "strict_dates": strict_dates,
        "allow_scale": allow_scale,
        "complete": complete,
        "unique_keys": unique_keys,
        "positive_window": positive_window,
    }
    return handlers[operation](*args)

def normalize_inputs(values, mean, scale):
    """Standardize observations before forecasting."""
    return [(v - mean) / scale for v in values]


def fill_gaps(values):
    """Replace missing readings with zero."""
    return [0 if v is None else v for v in values]


def clip_outliers(values, low, high):
    """Limit spikes to sensor bounds."""
    return [min(high, max(low, v)) for v in values]


def differences(values):
    """Calculate change between consecutive readings."""
    return [b - a for a, b in zip(values, values[1:])]


def center(values):
    """Subtract the sample average."""
    return [v - sum(values) / len(values) for v in values]


def smooth(values):
    """Take rolling two point averages."""
    return [(a + b) / 2 for a, b in zip(values, values[1:])]


def prepare_features(operation, *args):
    """Dispatch a request to the selected operation."""
    handlers = {
        "normalize_inputs": normalize_inputs,
        "fill_gaps": fill_gaps,
        "clip_outliers": clip_outliers,
        "differences": differences,
        "center": center,
        "smooth": smooth,
    }
    return handlers[operation](*args)

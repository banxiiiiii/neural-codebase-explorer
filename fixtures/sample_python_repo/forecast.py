def normalize_inputs(values, mean, scale):
    """Normalize inputs before forecasting using the training mean and scale."""
    if scale == 0:
        raise ValueError("Scale must be nonzero.")
    return [(value - mean) / scale for value in values]


class Forecast:
    def __init__(self, mean, scale):
        self.mean = mean
        self.scale = scale

    def predict(self, observations):
        """Forecast the next value from a short sequence."""
        features = normalize_inputs(observations, self.mean, self.scale)
        return sum(features) / len(features)

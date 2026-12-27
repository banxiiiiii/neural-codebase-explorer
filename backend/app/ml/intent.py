"""Local TF-IDF and multinomial logistic regression for submitted search queries."""

import logging
import math
import re
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, Field, FiniteFloat, model_validator

from app.schemas.search import Intent, IntentPrediction, UncertainIntent

LOGGER = logging.getLogger(__name__)
MODEL = Path(__file__).with_name("intent_model.json")
Coefficient = Annotated[FiniteFloat, Field(ge=-1000, le=1000)]
# These can inform a phrase but cannot establish intent on their own.
FILLER = frozenset(
    "a are do does find for from in is list me of one show that the this to we".split()
)


def features(query: str) -> list[str]:
    """Shared binary features. Keep identifier components out of prose cues."""
    query = query.strip().strip("`")
    words = re.findall(r"\w+(?:[./\\]\w+)*", query)
    terms = []
    for word in words:
        if re.search(r"[_./\\]|[a-z][A-Z]", word):
            terms.append("@identifier")
        else:
            terms.append(word.casefold())
    if len(words) == 1 and " " not in query:
        terms.append("@single")
    if query.endswith("()"):
        terms.append("@call")
    return terms


class IntentModel(BaseModel):
    """Each term stores its IDF followed by coefficients in labels order."""

    version: Literal[1]
    labels: list[Intent]
    intercept: list[Coefficient]
    terms: dict[str, list[Coefficient]] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_dimensions(self):
        size = len(Intent)
        if (
            set(self.labels) != set(Intent)
            or len(self.labels) != size
            or len(self.intercept) != size
            or any(len(row) != size + 1 or row[0] <= 0 for row in self.terms.values())
        ):
            raise ValueError("Invalid intent model dimensions or IDF")
        return self

    def probabilities(self, terms: set[str]) -> dict[Intent, float]:
        rows = [self.terms[t] for t in sorted(terms) if t in self.terms]
        if not rows:
            return {}
        norm = math.hypot(*(row[0] for row in rows))
        logits = [
            bias + sum(row[0] / norm * row[i + 1] for row in rows)
            for i, bias in enumerate(self.intercept)
        ]
        peak = max(logits)
        weights = [math.exp(value - peak) for value in logits]
        total = sum(weights)
        return {label: weight / total for label, weight in zip(self.labels, weights, strict=True)}

    def predict(self, query: str) -> IntentPrediction | UncertainIntent:
        terms = set(features(query))
        if (terms - FILLER).isdisjoint(self.terms):
            return UncertainIntent()
        scores = self.probabilities(terms)
        first, second, *_ = sorted(scores, key=scores.get, reverse=True)
        if scores[first] >= 0.45 and scores[first] - scores[second] >= 0.12:
            return IntentPrediction(label=first, score=scores[first])
        return UncertainIntent()


@lru_cache(maxsize=1)
def load_model() -> IntentModel | None:
    try:
        return IntentModel.model_validate_json(MODEL.read_bytes())
    except (OSError, ValueError):
        LOGGER.warning("Query intent model unavailable. Continuing search without intent.")
        return None


def classify(query: str) -> IntentPrediction | UncertainIntent | None:
    model = load_model()
    return model.predict(query) if model else None

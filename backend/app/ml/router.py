"""Small, local nearest-neighbor policy for explicitly requested automatic searches."""

from collections import Counter

from app.retrieval.tokenization import tokenize
from app.schemas.search import Intent, IntentPrediction, Route, UncertainIntent

# Authored preferences, not benchmark judgments. Each observation encodes intent,
# fraction of query terms present, word count, and desired retrieval mode.
EXAMPLES = (
    (Intent.EXACT, 1.0, 1, "lexical"),
    (Intent.EXACT, 0.85, 2, "lexical"),
    (Intent.EXACT, 0.75, 3, "lexical"),
    (Intent.EXACT, 0.33, 5, "hybrid"),
    (Intent.EXACT, 0.15, 6, "hybrid"),
    (Intent.SEMANTIC, 0.1, 5, "dense"),
    (Intent.SEMANTIC, 0.25, 9, "dense"),
    (Intent.SEMANTIC, 0.4, 7, "dense"),
    (Intent.SEMANTIC, 0.7, 3, "hybrid"),
    (Intent.SEMANTIC, 0.9, 6, "hybrid"),
    (Intent.SIMILAR, 0.2, 4, "dense"),
    (Intent.SIMILAR, 0.35, 7, "dense"),
    (Intent.SIMILAR, 0.7, 5, "hybrid"),
    (Intent.SIMILAR, 0.95, 4, "hybrid"),
    (Intent.TEST, 0.3, 5, "hybrid"),
    (Intent.TEST, 0.6, 8, "hybrid"),
    (Intent.TEST, 0.95, 3, "hybrid"),
    (Intent.CLASS, 0.25, 5, "hybrid"),
    (Intent.CLASS, 0.6, 7, "hybrid"),
    (Intent.CLASS, 0.9, 3, "hybrid"),
)


def route(
    query: str, intent: IntentPrediction | UncertainIntent | None, postings, compatible: bool
) -> Route:
    if not compatible:
        return Route(mode="lexical", reason="The saved index uses a different encoder.")
    terms = set(tokenize(query))
    matches = sum(term in postings for term in terms)
    if not matches:
        return Route(mode="dense", reason="No query terms occur in the lexical index.")
    if not isinstance(intent, IntentPrediction):
        return Route(mode="hybrid", reason="No clear intent. Combining both rankings.")
    coverage = matches / len(terms)
    length = min(len(query.split()), 10)
    distances = sorted(
        ((fraction - coverage) ** 2 + ((length - words) / 10) ** 2, mode)
        for label, fraction, words, mode in EXAMPLES
        if label == intent.label
    )
    votes = Counter(mode for _, mode in distances[:3])
    return Route(
        mode=votes.most_common(1)[0][0],
        reason=f"{matches} of {len(terms)} query terms matched. Selected by intent, length and term coverage.",
    )

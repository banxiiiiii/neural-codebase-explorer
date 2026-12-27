"""Suggest one unjudged result. Suggestions never create feedback."""

from app.schemas.insights import Suggestion


def suggest(session):
    candidates = [key for key in session.order if key not in session.votes]
    if not candidates:
        return None
    estimates = session.confidence.estimates if session.confidence else {}
    if estimates:
        key = min(candidates, key=lambda k: abs(estimates[k] - 0.5))
        return Suggestion(symbol_id=key, reason="uncertainty")

    def disagreement(key):
        lexical, dense = session.features[key][:2]
        return abs(lexical - dense)

    key = max(candidates, key=disagreement)
    if disagreement(key) > 0:
        return Suggestion(symbol_id=key, reason="disagreement")
    if len(session.features) < 2:
        return None

    def margin(key):
        score = session.features[key][2]
        return min(
            abs(score - values[2]) for other, values in session.features.items() if other != key
        )

    return Suggestion(symbol_id=min(candidates, key=margin), reason="margin")

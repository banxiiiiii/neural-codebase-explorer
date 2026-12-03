"""Shared code/query terms: whole identifiers plus snake/camel/acronym/digit parts."""

import re
import unicodedata

LEXICAL_VERSION = "python-bm25-v1"
WORDS = re.compile(r"\w+", re.UNICODE)


def tokenize(text: str) -> list[str]:
    terms = []
    for match in WORDS.finditer(unicodedata.normalize("NFKC", text)):
        word = match.group()
        if not word.strip("_"):
            continue
        separated = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1 \2", word)
        separated = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", separated)
        separated = re.sub(r"([^\W\d_])(\d)", r"\1 \2", separated)
        separated = re.sub(r"(\d)([^\W\d_])", r"\1 \2", separated)
        candidates = [word.casefold(), *(part.casefold() for part in
                                         re.findall(r"[^\W_]+", separated))]
        # Avoid doubling an unsplit occurrence, retaining frequency across occurrences.
        terms.extend(dict.fromkeys(candidates))
    return terms

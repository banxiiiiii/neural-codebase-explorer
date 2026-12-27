"""Fit the local intent model and check the exported scorer against scikit-learn."""

import argparse
import json
from pathlib import Path

import numpy as np
from app.ml.intent import MODEL, IntentModel, features
from app.schemas.search import Intent
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score


def examples(name):
    groups = json.loads(Path(__file__).with_name(name).read_text(encoding="utf-8"))
    if set(groups) != set(Intent) or not all(groups.values()):
        raise ValueError("Expected every intent in each split")
    return [(q, label) for label, queries in groups.items() for q in queries]


def train(train_x, train_y):
    vectorizer = TfidfVectorizer(analyzer=features, binary=True, min_df=2)
    matrix = vectorizer.fit_transform(train_x)
    classifier = LogisticRegression(C=12, max_iter=500, tol=1e-8).fit(matrix, train_y)
    terms = {
        term: [float(vectorizer.idf_[i]), *classifier.coef_[:, i].tolist()]
        for term, i in sorted(vectorizer.vocabulary_.items())
    }
    model = IntentModel(
        version=1,
        labels=classifier.classes_.tolist(),
        intercept=classifier.intercept_.tolist(),
        terms=terms,
    )
    return model, vectorizer, classifier


def evaluate(model, queries, labels):
    predictions = [model.predict(q).label for q in queries]
    categories = [*map(str, Intent), "uncertain"]
    print("Accuracy", accuracy_score(labels, predictions))
    print(
        "Macro F1",
        f1_score(labels, predictions, labels=categories[:-1], average="macro"),
    )
    print("Coverage", 1 - predictions.count("uncertain") / len(labels))
    print("Rows = expected, columns = predicted", categories)
    print(confusion_matrix(labels, predictions, labels=categories)[:-1])
    for query, expected, actual in zip(queries, labels, predictions, strict=True):
        if actual != expected:
            print(expected, "->", actual, query)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--export", action="store_true", help="Replace packaged coefficients"
    )
    args = parser.parse_args()
    training, holdout = examples("train.json"), examples("holdout.json")
    unique = {" ".join(q.casefold().split()) for q, _ in training + holdout}
    if "" in unique or len(unique) != len(training) + len(holdout):
        raise ValueError("Empty or duplicate query")
    train_x, train_y = zip(*training, strict=True)
    test_x, test_y = zip(*holdout, strict=True)
    model, vectorizer, classifier = train(train_x, train_y)
    artifact = model.model_dump_json(indent=2) + "\n"
    exported = IntentModel.model_validate_json(artifact)
    matrix = vectorizer.transform(train_x + test_x)
    for q, row, reference in zip(
        train_x + test_x, matrix, classifier.predict_proba(matrix), strict=True
    ):
        probabilities = exported.probabilities(set(features(q)))
        if row.nnz:
            np.testing.assert_allclose(
                list(probabilities.values()), reference, atol=1e-10, rtol=0
            )
        elif probabilities:
            raise ValueError("Unknown terms should have no scores")
    evaluate(exported, test_x, test_y)
    if args.export:
        MODEL.write_text(artifact, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()

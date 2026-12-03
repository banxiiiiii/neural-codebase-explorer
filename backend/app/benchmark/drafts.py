"""Resolve authored query seeds against exact captured symbol IDs; never approve labels."""

import argparse
import json
from collections import Counter
from pathlib import Path

from app.benchmark.models import QueryRecord


def resolve_drafts(definitions: dict, catalog: dict):
    result = []
    for repo_id, definition in definitions.items():
        symbols = catalog["repositories"][repo_id]["symbols"]
        categories = Counter()
        for ordinal, seed in enumerate(definition["queries"], 1):
            category, text, targets = seed
            categories[category] += 1
            split = "dev" if categories[category] == 1 or (category == "behavioral" and categories[category] == 2) else "test"
            resolved = []
            for target in targets:
                alias, name, grade, rationale, *start = target
                matches = [symbol for symbol in symbols if symbol["file_path"] == definition["paths"][alias]
                           and symbol["symbol_name"] == name and (not start or symbol["start_line"] == start[0])]
                if len(matches) != 1:
                    raise ValueError(f"Ambiguous/missing target {repo_id}: {name}; provide the implementation start line")
                symbol = matches[0]
                resolved.append({key: symbol[key] for key in (
                    "symbol_id", "symbol_name", "file_path", "start_line", "end_line",
                )} | {"grade": grade, "rationale": rationale})
            result.append(QueryRecord(query_id=f"{repo_id}-{ordinal:02}", repo_id=repo_id,
                                      category=category, query=text, split=split, relevant_symbols=resolved))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--definitions", type=Path, required=True)
    parser.add_argument("--index-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    definitions = json.loads(args.definitions.read_text(encoding="utf-8"))
    catalog = json.loads((args.index_dir / "benchmark-index.json").read_text(encoding="utf-8"))["catalog"]
    queries = resolve_drafts(definitions, catalog)
    with args.output.open("x", encoding="utf-8") as stream:
        stream.write("".join(query.model_dump_json() + "\n" for query in queries))
    print(f"Resolved {len(queries)} draft queries; no human approval recorded.")


if __name__ == "__main__":
    main()

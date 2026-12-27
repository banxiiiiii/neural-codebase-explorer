"""Local static relationship graph and two-step neighborhood retrieval."""

from collections import defaultdict

from app.exploration.structure import Structure, cosine, module_name, source

REVERSE = {
    "calls": "called by",
    "inherits": "base of",
    "imports": "imported by",
    "references": "referenced by",
    "calls via import": "called via import by",
}


def adjacency(data: Structure):
    names = defaultdict(list)
    for key, facts in data.facts.items():
        chunk = facts.symbol.first
        if facts.kind != "unresolved":
            names[module_name(chunk.file_path) + "." + chunk.symbol_name].append(key)
    neighbors = defaultdict(lambda: defaultdict(set))

    def link(origin, qualified, relation):
        matches = names.get(qualified, ())
        if len(matches) == 1 and matches[0] != origin:
            target = matches[0]
            neighbors[origin][target].add(relation)
            neighbors[target][origin].add(REVERSE[relation])

    for key, facts in data.facts.items():
        chunk = facts.symbol.first
        module = module_name(chunk.file_path)
        parent = chunk.symbol_name.rpartition(".")[0]
        if parent and facts.kind != "unresolved":
            owners = names.get(module + "." + parent, ())
            if len(owners) == 1:
                neighbors[owners[0]][key].add("contains")
                neighbors[key][owners[0]].add("member of")
        aliases = data.imports[chunk.file_path]
        for relation, ref in facts.references:
            if relation == "imports":
                link(key,ref,relation)
                continue
            head, dot, tail = ref.partition(".")
            if parent and head in {"self", "cls"} and dot:
                link(key, f"{module}.{parent}.{tail}", relation)
            elif head in aliases:
                if aliases[head]:
                    link(
                        key,
                        aliases[head] + dot + tail,
                        "calls via import" if relation == "calls" else relation,
                    )
            else:
                link(key, module + "." + ref, relation)
    return neighbors


def related(data: Structure, symbol_id: str, limit: int):
    seed = data.facts[symbol_id]
    graph = adjacency(data)
    adjacent = graph[symbol_id]
    # Send one unit of mass per direct neighbor, divided among its neighbors.
    mass = defaultdict(float)
    via = {}
    for neighbor in sorted(adjacent):
        for target in graph[neighbor]:
            if target != symbol_id and target not in adjacent:
                mass[target] += 1 / len(graph[neighbor])
                via.setdefault(target, neighbor)
    rows = []
    for key in sorted(set(adjacent) | set(mass)):
        item = data.facts[key]
        direct = key in adjacent
        proximity = 1 if direct else mass[key] / (1 + mass[key])
        score = 0.75 * proximity + 0.25 * max(0, cosine(seed, item))
        rows.append(
            dict(
                source=source(item),
                score=score,
                relations=sorted(adjacent.get(key, ())),
                via=None if direct else source(data.facts[via[key]]),
            )
        )
    rows.sort(key=lambda row: (bool(row["via"]), -row["score"]))
    return rows[:limit]

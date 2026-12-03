from app.ingestion.chunker import chunk_python
from app.ingestion.context import MAX_CONTEXT_BYTES, build_context
from app.ingestion.splitting import MAX_CHUNK_BYTES, MAX_CHUNK_LINES, source_text


def extract(code):
    return list(chunk_python(code, file_path="src/model.py", repo_id="r",
                             index_version="v1", commit_sha="snapshot:test"))


def prefix(item):
    assert item.embedding_text.endswith("\n\n" + item.code)
    return item.embedding_text[:-(len(item.code) + 2)]


def test_method_fragments_keep_signature_parent_and_imports_without_changing_source():
    code = (
        "import math\nfrom .helpers import scale as standardize\n"
        "class Forecaster(Base):\n    @trace\n    async def predict(\n"
        "        self, observations,\n    ):\n"
    ) + "".join(f"        value_{i} = {i}\n" for i in range(MAX_CHUNK_LINES + 3))
    methods = [item for item in extract(code) if item.symbol_name == "Forecaster.predict"]
    assert len(methods) > 1
    assert len({prefix(item) for item in methods}) == 1
    context = prefix(methods[0])
    assert "Class: Forecaster\nSymbol: Forecaster.predict" in context
    assert "Signature: async def predict( self, observations, ):" in context
    assert "Parent: class Forecaster(Base):" in context
    assert "Imports: import math; from .helpers import scale as standardize" in context
    assert "async def predict" not in methods[-1].code
    for item in methods:
        assert item.code == source_text(code.split("\n"), item.start_line, item.end_line)
        assert len(prefix(item).encode("utf-8")) <= MAX_CONTEXT_BYTES
        assert len(item.embedding_text.encode("utf-8")) <= MAX_CONTEXT_BYTES + 2 + MAX_CHUNK_BYTES


def test_nested_class_context_uses_its_immediate_parent_header():
    items = extract("class Outer(Base):\n    class Inner(Mixin):\n        def run(self): pass\n")
    method = next(item for item in items if item.symbol_name == "Outer.Inner.run")
    assert "Class: Outer.Inner" in prefix(method)
    assert "Parent: class Inner(Mixin):" in prefix(method)
    inner = next(item for item in items if item.symbol_name == "Outer.Inner")
    assert "Signature: class Inner(Mixin):" in prefix(inner)
    assert "Parent: class Outer(Base):" in prefix(inner)


def test_imports_are_unique_bounded_and_only_from_valid_module_scope():
    code = (
        "from __future__ import annotations\nimport first\nimport first\n"
        "from .helpers import helper as alias\nimport fourth\nimport fifth\n"
        "if TYPE_CHECKING:\n    import conditional\n"
        "class C:\n    import local\n    def run(self): pass\n"
    )
    method = next(item for item in extract(code) if item.symbol_name == "C.run")
    context = prefix(method)
    assert "from __future__ import annotations" in context
    assert context.count("import first") == 1
    assert "from .helpers import helper as alias" in context
    assert "import fourth" in context
    assert all(text not in context for text in ("import fifth", "import conditional", "import local"))


def test_context_budget_clips_unicode_safely_and_normalizes_multiline_metadata():
    context = build_context(
        file_path="😀" * 500, symbol_name="Café" * 500, parent="親" * 500,
        signature="async def café(\n" + "value, " * 1000 + "): ",
        parent_signature="class Parent(" + "Base, " * 1000 + "):",
        imports=("import " + "module" * 1000,) * 8,
    )
    assert len(context.encode("utf-8")) <= MAX_CONTEXT_BYTES
    assert "�" not in context
    assert "…" in context
    assert "Language: python" in context
    assert "Signature: async def café(" in context
    assert "\nvalue" not in context


def test_import_context_changes_embedding_but_preserves_callable_identity_and_content():
    code = "def normalize_inputs(values):\n    return values\n"
    [original] = extract(code)
    enriched = next(item for item in extract("import statistics\n" + code)
                    if item.symbol_name == "normalize_inputs")
    assert original.code == enriched.code
    assert original.content_hash == enriched.content_hash
    assert original.symbol_id == enriched.symbol_id
    assert original.embedding_text != enriched.embedding_text
    assert "Imports: import statistics" in prefix(enriched)
    assert "import statistics" not in enriched.code


def test_module_context_has_imports_without_an_invented_signature():
    [item] = extract("import math\nSCALE = 2\n")
    assert "Imports: import math" in prefix(item)
    assert "Signature:" not in prefix(item)
    assert "Parent:" not in prefix(item)

import assert from "node:assert/strict";
import { test } from "node:test";
import { renderToStaticMarkup } from "react-dom/server";
import { RepositoryImportForm } from "../src/imports.js";
import type { Repository, SearchResult } from "../src/api.js";
import { githubSourceUrl } from "../src/source-links.js";
import { ResultCard } from "../src/results.js";

const repository: Repository = {
  repo_id: "repo", source_type: "public_git", display_name: "fixture",
  source: "https://github.com/team/fixture", active_index_version: "v2", commit_sha: "b".repeat(40),
};
const hit: SearchResult = {
  chunk_id: "c", symbol_id: "s", symbol_name: "predict", commit_sha: "a".repeat(40),
  file_path: "src/forecast #1.py", start_line: 2, end_line: 4, code: "def predict(): pass", score: 1,
};

test("folder and file pickers are separate from indexing and public GitHub imports", () => {
  const callbacks = { onType: () => {}, onSource: () => {}, onSubmit: () => {} };
  const local = renderToStaticMarkup(<RepositoryImportForm {...callbacks}
    sourceType="local" source="sample_python_repo" disabled={false} />);
  assert.match(local, /aria-label="Import from"/);
  assert.match(local, /type="button" aria-pressed="true"[^>]*>.*Folder<\/button>/);
  assert.match(local, /type="button">Choose folder…/);
  assert.match(local, /value="sample_python_repo"/);
  assert.match(local, /Index folder/);
  const file = renderToStaticMarkup(<RepositoryImportForm {...callbacks}
    sourceType="local_file" source="" disabled={false} />);
  assert.match(file, /type="button">Choose Python file…/);
  assert.match(file, /<button disabled="">Index file/);
  assert.doesNotMatch(file, /Choose folder/);
  const remote = renderToStaticMarkup(<RepositoryImportForm {...callbacks}
    sourceType="public_git" source="https://github.com/team/fixture" disabled={true} />);
  assert.match(remote, /Public GitHub HTTPS URL/);
  assert.match(remote, /type="url"/);
  assert.match(remote, /default branch/);
  assert.doesNotMatch(remote, /Choose folder|Choose Python file/);
  assert.match(remote, /<button disabled="">Import repository/);
});

test("source links use the hit commit and encode paths with inclusive line anchors", () => {
  const url = githubSourceUrl(repository, hit);
  assert.equal(url, `https://github.com/team/fixture/blob/${hit.commit_sha}/src/forecast%20%231.py#L2-L4`);
  assert.doesNotMatch(url!, new RegExp(repository.commit_sha!));
  const html = renderToStaticMarkup(<ResultCard result={hit} repository={repository} onOpen={() => {}} />);
  assert.match(html, /View at commit on GitHub/);
  assert.match(html, /rel="noopener noreferrer"/);
  assert.match(html, /Open source/);
});

test("local examples and unsafe metadata never create external source links", () => {
  assert.equal(githubSourceUrl(undefined, hit), undefined);
  assert.equal(githubSourceUrl({ ...repository, source_type: "local" }, hit), undefined);
  assert.equal(githubSourceUrl({ ...repository, source: "javascript:alert(1)" }, hit), undefined);
  assert.equal(githubSourceUrl(repository, { ...hit, commit_sha: "snapshot:local" }), undefined);
  assert.equal(githubSourceUrl(repository, { ...hit, file_path: "../escape.py" }), undefined);
  assert.equal(githubSourceUrl(repository, { ...hit, start_line: 0 }), undefined);
});

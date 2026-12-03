import type { Repository, SearchResult } from "./api.js";

export function githubSourceUrl(repository: Repository | undefined, hit: SearchResult): string | undefined {
  if (repository?.source_type !== "public_git" || !/^[a-f0-9]{40}$/.test(hit.commit_sha)) return;
  if (!/^https:\/\/github\.com\/[a-z0-9][a-z0-9-]*\/[a-z0-9_.-]+$/.test(repository.source)) return;
  const parts = hit.file_path.split("/");
  if (parts.some((part) => !part || part === "." || part === ".." || /[\\\x00-\x1f]/.test(part))) return;
  if (!Number.isInteger(hit.start_line) || !Number.isInteger(hit.end_line)
    || hit.start_line < 1 || hit.end_line < hit.start_line) return;
  return `${repository.source}/blob/${hit.commit_sha}/${parts.map(encodeURIComponent).join("/")}` +
    `#L${hit.start_line}-L${hit.end_line}`;
}

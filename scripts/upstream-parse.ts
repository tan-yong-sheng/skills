/**
 * Frontmatter parsing for the upstream-sync check. Pure, no network.
 *
 * A skill records where it came from in `metadata`:
 *
 *   credits: { skill, author, url, sha, synced, role }  # the upstream we adapted
 *   sources: [ "url", { url, sha, synced, role } ]     # reading material
 *
 * `sha` is the upstream commit the local file was last reconciled against.
 * `role: source` means upstream drift is actionable (we carry upstream
 * content); `role: reference` means we only read it (drift is informational).
 * `credits.role` defaults to `source`; set it to `reference` when the skill
 * is inspired by the upstream rather than a copy of it.
 */

export type SourceRole = "source" | "reference";

export type SourceEntry = {
  url: string;
  sha?: string;
  synced?: string;
  role: SourceRole;
  /** Which frontmatter key it came from. */
  origin: "credits" | "sources";
};

export type SourceRef = {
  owner: string;
  repo: string;
  /** "blob" for a file, "tree" for a directory. */
  kind: "blob" | "tree";
  /** Branch name, tag, or commit sha as written in the URL. */
  ref: string;
  /** Path inside the repository. */
  path: string;
};

const SHA = /^[0-9a-f]{7,40}$/;

/** Parse a SKILL.md and return its name plus every upstream source entry. */
export function parseSkill(text: string): { name?: string; sources: SourceEntry[] } {
  const match = text.match(/^---\r?\n([\s\S]*?)\r?\n---/);
  if (!match) return { sources: [] };

  let doc: any;
  try {
    doc = Bun.YAML.parse(match[1]);
  } catch {
    return { sources: [] };
  }

  const meta = doc?.metadata ?? {};
  const out: SourceEntry[] = [];

  const credits = meta.credits;
  if (credits && typeof credits === "object" && typeof credits.url === "string") {
    out.push({
      url: credits.url,
      sha: typeof credits.sha === "string" ? credits.sha : undefined,
      synced: typeof credits.synced === "string" ? credits.synced : undefined,
      role: credits.role === "reference" ? "reference" : "source",
      origin: "credits",
    });
  }

  const list = meta.sources;
  if (Array.isArray(list)) {
    for (const item of list) {
      if (typeof item === "string") {
        out.push({ url: item, role: "reference", origin: "sources" });
      } else if (item && typeof item === "object" && typeof item.url === "string") {
        out.push({
          url: item.url,
          sha: typeof item.sha === "string" ? item.sha : undefined,
          synced: typeof item.synced === "string" ? item.synced : undefined,
          role: item.role === "source" ? "source" : "reference",
          origin: "sources",
        });
      }
    }
  }

  return { name: typeof doc?.name === "string" ? doc.name : undefined, sources: out };
}

/** Parse a github.com blob/tree URL into a comparable source reference. */
export function parseGithubUrl(url: string): SourceRef | null {
  const match = url.match(
    /github\.com\/([^/]+)\/([^/]+)\/(blob|tree)\/([^/]+)\/(.+)$/,
  );
  if (!match) return null;
  const [, owner, repo, kind, ref, path] = match;
  return {
    owner,
    repo,
    kind: kind as "blob" | "tree",
    ref,
    path: path.replace(/\/$/, ""),
  };
}

/** True when the URL ref itself is a commit sha (the legacy pin style). */
export function urlPinsCommit(ref: SourceRef): boolean {
  return SHA.test(ref.ref);
}

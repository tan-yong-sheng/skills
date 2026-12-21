/**
 * The artifact contract each Feynman workflow must satisfy, and the check
 * that verifies it on disk.
 *
 * Two facts drive the design:
 *
 * 1. Feynman derives its own slug from the topic (or the source filename).
 *    The CLI has no flag to set it, so the slug the caller asked for and the
 *    slug in the file names are usually different. The contract is therefore
 *    checked against whatever slug the run actually used.
 * 2. The CLI exits 0 even when the model writes nothing - it reports the
 *    artifacts it intended to write. The filesystem is the fact.
 */

import { readdirSync } from "node:fs";

export type Artifact = {
  /** Path relative to the workspace root. `{slug}` marks the run's slug. */
  path: string;
  /** Missing is acceptable. */
  optional?: boolean;
  /** Other locations the same artifact may land in. */
  alternatives?: string[];
};

/**
 * The files each workflow must leave behind, from its prompt template.
 *
 * `scripts/contract.test.ts` checks every path here against the installed
 * prompt templates, so a typo in this map fails the test rather than a
 * production run.
 */
export const CONTRACTS: Record<string, Artifact[]> = {
  deepresearch: [
    { path: "outputs/.plans/{slug}.md" },
    { path: "outputs/.drafts/{slug}-draft.md" },
    { path: "outputs/.drafts/{slug}-cited.md" },
    { path: "outputs/{slug}.md", alternatives: ["papers/{slug}.md"] },
    { path: "outputs/{slug}.provenance.md", alternatives: ["papers/{slug}.provenance.md"] },
  ],
  lit: [
    { path: "outputs/.plans/{slug}.md" },
    { path: "outputs/{slug}.md" },
    { path: "outputs/{slug}.provenance.md" },
  ],
  review: [
    { path: "outputs/.plans/{slug}-review-plan.md" },
    { path: "outputs/.drafts/{slug}-review-evidence.md" },
    { path: "outputs/{slug}-review.md" },
  ],
  audit: [
    { path: "outputs/.plans/{slug}.md" },
    { path: "outputs/{slug}-audit.md" },
  ],
  compare: [
    { path: "outputs/.plans/{slug}.md" },
    { path: "outputs/{slug}-comparison.md" },
  ],
  draft: [
    { path: "outputs/.plans/{slug}.md" },
    { path: "papers/{slug}.md" },
  ],
  summarize: [
    { path: "outputs/{slug}-summary.md" },
    { path: "outputs/.notes/{slug}-raw.txt" },
  ],
  recipe: [
    { path: "outputs/.plans/{slug}-recipe.md" },
    { path: "outputs/.drafts/{slug}-recipe-research.md" },
    { path: "outputs/{slug}-recipe.md" },
    { path: "outputs/{slug}-recipe.provenance.md" },
  ],
  replicate: [{ path: "outputs/.plans/{slug}.md", optional: true }],
  autoresearch: [{ path: "autoresearch.md", optional: true }],
};

/** Workflows that stop for a human choice and cannot run unattended. */
export const INTERACTIVE = new Set(["replicate", "autoresearch"]);

const SLUG_PATTERN = /^[a-z0-9]+(-[a-z0-9]+)*$/;

/** Every file under `root`, as paths relative to it. */
export function listFiles(root: string): string[] {
  const found: string[] = [];
  const walk = (dir: string, prefix: string): void => {
    let entries;
    try {
      entries = readdirSync(dir, { withFileTypes: true });
    } catch {
      return;
    }
    for (const entry of entries) {
      const rel = prefix ? `${prefix}/${entry.name}` : entry.name;
      if (entry.isDirectory()) walk(`${dir}/${entry.name}`, rel);
      else found.push(rel);
    }
  };
  walk(root, "");
  return found;
}

type Template = { dir: string; prefix: string; suffix: string };

/** Split "a/b/{slug}c" into the directory, the text before, and after {slug}. */
export function splitTemplate(path: string): Template {
  const marker = "{slug}";
  const at = path.indexOf(marker);
  if (at === -1) {
    const slash = path.lastIndexOf("/");
    return {
      dir: slash === -1 ? "" : path.slice(0, slash),
      prefix: slash === -1 ? path : path.slice(slash + 1),
      suffix: "",
    };
  }
  const before = path.slice(0, at);
  const after = path.slice(at + marker.length);
  const slash = before.lastIndexOf("/");
  return {
    dir: slash === -1 ? "" : before.slice(0, slash),
    prefix: slash === -1 ? before : before.slice(slash + 1),
    suffix: after,
  };
}

/**
 * The slugs a run could have used, read off the files it wrote.
 *
 * A candidate comes from a file whose name matches an artifact's shape:
 * `outputs/.plans/<slug>.md` yields `<slug>`. Only lowercase-hyphenated
 * names qualify, which keeps near-misses such as
 * `topic.provenance` out of the set.
 */
export function candidateSlugs(workflow: string, files: string[]): string[] {
  const templates = CONTRACTS[workflow].flatMap((artifact) => [
    artifact.path,
    ...(artifact.alternatives ?? []),
  ]);
  const candidates = new Set<string>();
  for (const template of templates) {
    const { dir, prefix, suffix } = splitTemplate(template);
    for (const file of files) {
      const slash = file.lastIndexOf("/");
      const fileDir = slash === -1 ? "" : file.slice(0, slash);
      const name = slash === -1 ? file : file.slice(slash + 1);
      if (fileDir !== dir) continue;
      if (!name.startsWith(prefix) || !name.endsWith(suffix)) continue;
      const stem = name.slice(prefix.length, name.length - suffix.length);
      if (SLUG_PATTERN.test(stem)) candidates.add(stem);
    }
  }
  return [...candidates].sort();
}

export type ContractResult = {
  /** True when one slug satisfies every required artifact. */
  met: boolean;
  /** The slug that satisfied (or came closest to satisfying) the contract. */
  slug: string | undefined;
  /** Artifact paths found for that slug. */
  present: string[];
  /** Artifact paths still missing for that slug. */
  missing: string[];
  /** Every slug seen on disk, for diagnostics. */
  candidates: string[];
};

/** Check the contract for one specific slug. */
export function checkSlug(
  workflow: string,
  slug: string,
  files: Set<string>,
): { present: string[]; missing: string[] } {
  const present: string[] = [];
  const missing: string[] = [];
  for (const artifact of CONTRACTS[workflow]) {
    const candidates = [artifact.path, ...(artifact.alternatives ?? [])].map((p) =>
      p.replaceAll("{slug}", slug),
    );
    const found = candidates.find((p) => files.has(p));
    if (found) present.push(found);
    else if (!artifact.optional) missing.push(candidates[0]);
  }
  return { present, missing };
}

/**
 * Check the contract against the workspace, allowing for the slug the run
 * actually used.
 *
 * The caller's slug is tried first (a run that honoured it should pass
 * directly), then every slug found on disk. A run passes only when one slug
 * satisfies every required artifact, so a stray plan file cannot make a
 * half-finished run look complete.
 */
export function checkContract(workflow: string, requestedSlug: string, root: string): ContractResult {
  const files = new Set(listFiles(root));
  const seen = candidateSlugs(workflow, [...files]);
  const order = seen.includes(requestedSlug) ? seen : [requestedSlug, ...seen];

  let best: ContractResult | undefined;

  for (const slug of order) {
    const { present, missing } = checkSlug(workflow, slug, files);
    if (missing.length === 0) {
      return { met: true, slug, present, missing, candidates: seen };
    }
    // Rank by artifacts found, then by artifacts still missing, so the
    // reported slug is the closest to a complete run.
    const better =
      !best ||
      present.length > best.present.length ||
      (present.length === best.present.length && missing.length < best.missing.length);
    if (better) {
      best = { met: false, slug, present, missing, candidates: seen };
    }
  }

  // Nothing on disk at all: report the requested slug with everything missing.
  if (!best) {
    const { present, missing } = checkSlug(workflow, requestedSlug, files);
    return { met: false, slug: requestedSlug, present, missing, candidates: seen };
  }

  return best;
}

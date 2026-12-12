#!/usr/bin/env bun
/**
 * Check whether the upstream skill a local SKILL.md was taken from has moved on.
 *
 * Every source recorded in a SKILL.md's frontmatter carries the upstream commit
 * (`sha`) the local file was last reconciled against. This script asks GitHub
 * for the newest commit touching that path and compares.
 *
 *   role: source     -> drift fails the check (exit 1)
 *   role: reference  -> drift is reported, exit stays 0
 *
 *   bun run check:upstream
 *   bun run check:upstream -- write-pr agent-run-forensics
 */
import { readdirSync, readFileSync, existsSync } from "node:fs";
import { join, relative, resolve } from "node:path";
import {
  parseGithubUrl,
  parseSkill,
  urlPinsCommit,
  type SourceEntry,
  type SourceRef,
} from "./upstream-parse.ts";

const ROOT = resolve(import.meta.dir, "..");
const SKILL_DIRS = ["skills", "skills-draft", "skills-reference"];

type Status = "up-to-date" | "outdated" | "reference-moved" | "unpinned" | "skipped" | "unknown";

type Report = {
  skill: string;
  file: string;
  entry: SourceEntry;
  ref: SourceRef | null;
  status: Status;
  pinnedSha?: string;
  latestSha?: string;
  latestMessage?: string;
  latestDate?: string;
  detail?: string;
};

async function ghJson(path: string): Promise<any> {
  const proc = Bun.spawn(["gh", "api", path], { stdout: "pipe", stderr: "pipe" });
  const [out, err, code] = await Promise.all([
    proc.stdout.text(),
    proc.stderr.text(),
    proc.exited,
  ]);
  if (code !== 0) throw new Error(err.trim() || `gh api failed: ${path}`);
  return JSON.parse(out);
}

async function latestCommitForPath(
  ref: SourceRef,
): Promise<{ sha: string; message: string; date: string } | null> {
  const query = `repos/${ref.owner}/${ref.repo}/commits?path=${encodeURIComponent(
    ref.path,
  )}&per_page=1`;
  const commits = await ghJson(query);
  if (!Array.isArray(commits) || commits.length === 0) return null;
  const head = commits[0];
  return {
    sha: head.sha,
    message: String(head.commit?.message ?? "").split("\n")[0],
    date: String(head.commit?.committer?.date ?? "").slice(0, 10),
  };
}

function sameSha(a: string, b: string): boolean {
  return a === b || b.startsWith(a) || a.startsWith(b);
}

async function checkEntry(
  entry: SourceEntry,
): Promise<Omit<Report, "skill" | "file" | "entry">> {
  const ref = parseGithubUrl(entry.url);
  if (!ref) {
    return { ref: null, status: "skipped", detail: "not a github.com blob/tree url" };
  }

  // The pin: explicit `sha` field wins; otherwise a commit ref in the URL.
  const pinned = entry.sha ?? (urlPinsCommit(ref) ? ref.ref : undefined);
  if (!pinned) {
    return { ref, status: "unpinned", detail: "no sha recorded; add metadata sha" };
  }

  try {
    const latest = await latestCommitForPath(ref);
    if (!latest) {
      return { ref, status: "unknown", pinnedSha: pinned, detail: "no commits found for that path" };
    }
    const moved = !sameSha(pinned, latest.sha);
    const base = {
      ref,
      pinnedSha: pinned,
      latestSha: latest.sha,
      latestMessage: latest.message,
      latestDate: latest.date,
    };
    if (!moved) return { ...base, status: "up-to-date" };
    return {
      ...base,
      status: entry.role === "source" ? "outdated" : "reference-moved",
      detail: `${pinned.slice(0, 7)} -> ${latest.sha.slice(0, 7)}`,
    };
  } catch (err) {
    return { ref, status: "unknown", pinnedSha: pinned, detail: (err as Error).message };
  }
}

function skillFiles(filter?: string[]): string[] {
  const files: string[] = [];
  for (const dir of SKILL_DIRS) {
    const base = join(ROOT, dir);
    if (!existsSync(base)) continue;
    for (const entry of readdirSync(base, { withFileTypes: true })) {
      if (!entry.isDirectory()) continue;
      if (filter && !filter.includes(entry.name)) continue;
      const file = join(base, entry.name, "SKILL.md");
      if (existsSync(file)) files.push(file);
    }
  }
  return files;
}

const args = process.argv.slice(2).filter((a) => !a.startsWith("-"));
const reports: Report[] = [];

for (const file of skillFiles(args.length ? args : undefined)) {
  const { name, sources } = parseSkill(readFileSync(file, "utf8"));
  const skill = name ?? file.split("/").slice(-2, -1)[0];
  for (const entry of sources) {
    const result = await checkEntry(entry);
    reports.push({ skill, file: relative(ROOT, file), entry, ...result });
  }
}

const MARK: Record<Status, string> = {
  "up-to-date": "ok",
  outdated: "OUTDATED",
  "reference-moved": "ref-moved",
  unpinned: "unpinned",
  skipped: "skipped",
  unknown: "unknown",
};

let failures = 0;
for (const r of reports) {
  const where = r.ref ? `${r.ref.owner}/${r.ref.repo}/${r.ref.path}` : r.entry.url;
  if (r.status === "outdated") failures++;
  console.log(
    `${MARK[r.status].padEnd(9)} [${r.entry.role}] ${r.skill}  ${where}\n` +
      `          pinned=${r.pinnedSha?.slice(0, 12) ?? "-"} latest=${
        r.latestSha?.slice(0, 12) ?? "-"
      }${r.latestDate ? ` (${r.latestDate})` : ""}${r.entry.synced ? ` synced=${r.entry.synced}` : ""}` +
      `${r.detail ? ` - ${r.detail}` : ""}${r.latestMessage && r.status !== "up-to-date" ? ` | ${r.latestMessage}` : ""}`,
  );
}

const count = (s: Status) => reports.filter((r) => r.status === s).length;
console.log(
  `\n${reports.length} source(s): ${count("up-to-date")} ok, ${count("outdated")} outdated, ` +
    `${count("reference-moved")} reference moved, ${count("unpinned")} unpinned, ` +
    `${count("skipped")} skipped, ${count("unknown")} unknown.`,
);
process.exit(failures > 0 ? 1 : 0);

import { describe, expect, test } from "bun:test";
import { parseGithubUrl, parseSkill, urlPinsCommit } from "./upstream-parse.ts";

const FM = (body: string) => `---\n${body}\n---\n\n# Skill\n`;

describe("parseSkill", () => {
  test("reads a credits entry with sha and synced", () => {
    const { name, sources } = parseSkill(
      FM(`name: write-pr
metadata:
  credits:
    skill: pr
    author: mattpocock
    url: "https://github.com/mattpocock/skills/blob/main/skills/engineering/pr/SKILL.md"
    sha: "e484a8095543718ced436b9b49a8160ed4554000"
    synced: "2026-12-01"`),
    );
    expect(name).toBe("write-pr");
    expect(sources).toEqual([
      {
        url: "https://github.com/mattpocock/skills/blob/main/skills/engineering/pr/SKILL.md",
        sha: "e484a8095543718ced436b9b49a8160ed4554000",
        synced: "2026-12-01",
        role: "source",
        origin: "credits",
      },
    ]);
  });

  test("credits role can be reference (inspired by, not a copy of)", () => {
    const { sources } = parseSkill(
      FM(`name: review-pr-feedback
metadata:
  credits:
    skill: babysit-pr
    author: t3
    url: "https://github.com/t3dotgg/tstack/blob/main/skills/babysit-pr/SKILL.md"
    sha: "6efae364201abc9d9f07443e9caa461f42e51090"
    synced: "2026-11-30"
    role: reference`),
    );
    expect(sources).toHaveLength(1);
    expect(sources[0]?.role).toBe("reference");
  });

  test("reads sources as bare strings (legacy) as references", () => {
    const { sources } = parseSkill(
      FM(`name: x
metadata:
  sources:
    - "https://github.com/a/b/blob/main/x.md"`),
    );
    expect(sources[0]).toMatchObject({
      url: "https://github.com/a/b/blob/main/x.md",
      role: "reference",
      origin: "sources",
    });
    expect(sources[0].sha).toBeUndefined();
  });

  test("reads sources as maps with sha, synced and role", () => {
    const { sources } = parseSkill(
      FM(`name: x
metadata:
  sources:
    - url: "https://github.com/a/b/blob/main/x.md"
      sha: "0063581e47cbe8c98628b0162a40101f852eddd2"
      synced: "2026-12-11"
      role: reference`),
    );
    expect(sources[0]).toEqual({
      url: "https://github.com/a/b/blob/main/x.md",
      sha: "0063581e47cbe8c98628b0162a40101f852eddd2",
      synced: "2026-12-11",
      role: "reference",
      origin: "sources",
    });
  });

  test("treats role: source in a sources entry as source", () => {
    const { sources } = parseSkill(
      FM(`name: x
metadata:
  sources:
    - url: "https://github.com/a/b/blob/main/x.md"
      role: source`),
    );
    expect(sources[0].role).toBe("source");
  });

  test("returns no sources without frontmatter", () => {
    expect(parseSkill("# no frontmatter").sources).toEqual([]);
  });
});

describe("parseGithubUrl", () => {
  test("parses a commit-pinned blob url", () => {
    const ref = parseGithubUrl(
      "https://github.com/alirezarezvani/claude-skills/blob/d0b479c/engineering/agent-run-forensics/skills/agent-run-forensics/SKILL.md",
    );
    expect(ref).toEqual({
      owner: "alirezarezvani",
      repo: "claude-skills",
      kind: "blob",
      ref: "d0b479c",
      path: "engineering/agent-run-forensics/skills/agent-run-forensics/SKILL.md",
    });
  });

  test("parses a branch blob url and a tree url", () => {
    expect(
      parseGithubUrl("https://github.com/google-gemini/gemini-cli/blob/main/.gemini/skills/x/SKILL.md")?.ref,
    ).toBe("main");
    const tree = parseGithubUrl("https://github.com/NVIDIA/skills/tree/main/skills/mcore-create-issue");
    expect(tree?.kind).toBe("tree");
    expect(tree?.path).toBe("skills/mcore-create-issue");
  });

  test("returns null for a non-path github url", () => {
    expect(parseGithubUrl("https://github.com/o/r")).toBeNull();
  });
});

describe("urlPinsCommit", () => {
  test("true for a sha ref, false for a branch", () => {
    const sha = parseGithubUrl("https://github.com/o/r/blob/d0b479c2a3e65dd470453bff6dc90a2e6463ddd6/x.md")!;
    const branch = parseGithubUrl("https://github.com/o/r/blob/main/x.md")!;
    expect(urlPinsCommit(sha)).toBe(true);
    expect(urlPinsCommit(branch)).toBe(false);
  });
});

/**
 * Regression tests for the artifact contract map and the check that applies it.
 *
 * The contract map is transcribed from Feynman's prompt templates. A
 * transcription slip in that map silently turns a complete run into a
 * reported failure (or the reverse), so the map is checked against the
 * installed templates whenever they are available.
 *
 *   bun test skills-draft/feynman-research/scripts/contract.test.ts
 */

import { describe, expect, test } from "bun:test";
import { existsSync, mkdirSync, mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { candidateSlugs, checkContract, checkSlug, CONTRACTS, splitTemplate } from "./contract.ts";

/** The installed Feynman bundle, when it is on this machine. */
const APP_ROOT = join(
  process.env.HOME ?? "",
  ".local/share/feynman",
  (() => {
    const base = join(process.env.HOME ?? "", ".local/share/feynman");
    if (!existsSync(base)) return "";
    const { readdirSync } = require("node:fs") as typeof import("node:fs");
    const versions = readdirSync(base).filter((name) => name.startsWith("feynman-"));
    versions.sort();
    return versions.at(-1) ?? "";
  })(),
  "app/prompts",
);

const promptsAvailable = existsSync(join(APP_ROOT, "deepresearch.md"));

/** The artifact paths a prompt template states, in the template's own words. */
function statedPaths(promptFile: string): string[] {
  const text = require("node:fs").readFileSync(join(APP_ROOT, promptFile), "utf8") as string;
  const found: string[] = [];
  for (const match of text.matchAll(/`(outputs\/[^`]+|papers\/[^`]+|notes\/[^`]+|autoresearch\.md)`/g)) {
    found.push(match[1]);
  }
  return [...new Set(found)];
}

describe("contract map", () => {
  test("covers every workflow the CLI exposes", () => {
    for (const workflow of ["deepresearch", "lit", "review", "audit", "compare", "draft", "summarize", "recipe"]) {
      expect(CONTRACTS[workflow]).toBeDefined();
    }
  });

  test.skipIf(!promptsAvailable)("matches the installed prompt templates", () => {
    const templateFor: Record<string, string> = {
      deepresearch: "deepresearch.md",
      lit: "lit.md",
      review: "review.md",
      audit: "audit.md",
      compare: "compare.md",
      draft: "draft.md",
      summarize: "summarize.md",
      recipe: "recipe.md",
    };

    for (const [workflow, file] of Object.entries(templateFor)) {
      const stated = statedPaths(file);
      for (const artifact of CONTRACTS[workflow]) {
        const paths = [artifact.path, ...(artifact.alternatives ?? [])];
        const matched = paths.some((p) => {
          const shape = p.replaceAll("{slug}", "<slug>");
          return stated.includes(shape);
        });
        expect(
          matched,
          `${workflow}: ${paths.join(" or ")} is not stated in ${file}`,
        ).toBe(true);
      }
    }
  });

  test.skipIf(!promptsAvailable)("recipe uses the recipe-suffixed provenance file", () => {
    // The template says outputs/<slug>-recipe.provenance.md, not the plain one.
    const stated = statedPaths("recipe.md");
    expect(stated).toContain("outputs/<slug>-recipe.provenance.md");
    expect(stated).not.toContain("outputs/<slug>.provenance.md");
  });
});

describe("splitTemplate", () => {
  test("splits a directory, prefix and suffix", () => {
    expect(splitTemplate("outputs/.drafts/{slug}-draft.md")).toEqual({
      dir: "outputs/.drafts",
      prefix: "",
      suffix: "-draft.md",
    });
    expect(splitTemplate("outputs/{slug}.md")).toEqual({
      dir: "outputs",
      prefix: "",
      suffix: ".md",
    });
    expect(splitTemplate("papers/{slug}.md")).toEqual({
      dir: "papers",
      prefix: "",
      suffix: ".md",
    });
  });

  test("handles a path with no slug marker", () => {
    expect(splitTemplate("autoresearch.md")).toEqual({
      dir: "",
      prefix: "autoresearch.md",
      suffix: "",
    });
  });
});

describe("candidateSlugs", () => {
  test("reads the slug off the plan file", () => {
    const files = ["outputs/.plans/postgres-mysql-index-structures.md"];
    expect(candidateSlugs("compare", files)).toEqual(["postgres-mysql-index-structures"]);
  });

  test("ignores files from other directories", () => {
    const files = ["notes/nvidia-r50.md", "outputs/.plans/resnet50-imagenet-recipe.md"];
    expect(candidateSlugs("recipe", files)).toContain("resnet50-imagenet");
    expect(candidateSlugs("recipe", files)).not.toContain("nvidia-r50");
  });

  test("does not treat a dotted name as a slug", () => {
    // "topic.provenance" is not a slug; the dotted stem must be rejected.
    const files = ["outputs/topic.v2.md"];
    expect(candidateSlugs("deepresearch", files)).toEqual([]);
  });

  test("reads the slug off the provenance file", () => {
    expect(candidateSlugs("deepresearch", ["outputs/topic.provenance.md"])).toEqual(["topic"]);
  });
});

describe("checkSlug", () => {
  test("accepts an alternative location", () => {
    const files = new Set(["papers/my-topic.md", "papers/my-topic.provenance.md"]);
    const { missing } = checkSlug("deepresearch", "my-topic", files);
    // The drafts are still missing; the final artifact and provenance are not.
    expect(missing).not.toContain("papers/my-topic.md");
    expect(missing).not.toContain("papers/my-topic.provenance.md");
  });
});

describe("checkContract", () => {
  function workspace(files: Record<string, string>): string {
    const root = mkdtempSync(join(tmpdir(), "feynman-contract-"));
    for (const [path, content] of Object.entries(files)) {
      const full = join(root, path);
      mkdirSync(join(full, ".."), { recursive: true });
      writeFileSync(full, content);
    }
    return root;
  }

  test("passes when one slug satisfies every artifact", () => {
    const root = workspace({
      "outputs/.plans/topic.md": "plan",
      "outputs/.drafts/topic-draft.md": "draft",
      "outputs/.drafts/topic-cited.md": "cited",
      "outputs/topic.md": "final",
      "outputs/topic.provenance.md": "provenance",
    });
    const result = checkContract("deepresearch", "topic", root);
    expect(result.met).toBe(true);
    expect(result.slug).toBe("topic");
    expect(result.missing).toEqual([]);
  });

  test("fails when the model wrote only the plan", () => {
    const root = workspace({
      "outputs/.plans/topic.md": "plan",
    });
    const result = checkContract("deepresearch", "topic", root);
    expect(result.met).toBe(false);
    expect(result.missing.length).toBeGreaterThan(0);
  });

  test("accepts the slug the run actually used, not the one requested", () => {
    const root = workspace({
      "outputs/.plans/example-com.md": "plan",
      "outputs/.drafts/example-com-draft.md": "draft",
      "outputs/.drafts/example-com-cited.md": "cited",
      "outputs/example-com.md": "final",
      "outputs/example-com.provenance.md": "provenance",
    });
    const result = checkContract("deepresearch", "retrieval-augmented-generation", root);
    expect(result.met).toBe(true);
    expect(result.slug).toBe("example-com");
  });

  test("does not let a stray plan file satisfy the contract", () => {
    const root = workspace({
      "outputs/.plans/topic.md": "plan",
      "outputs/.plans/other.md": "plan",
    });
    const result = checkContract("deepresearch", "topic", root);
    expect(result.met).toBe(false);
  });

  test("reports the slug it judged", () => {
    const root = workspace({
      "outputs/.plans/topic.md": "plan",
      "outputs/topic.md": "final",
    });
    const result = checkContract("deepresearch", "topic", root);
    expect(result.met).toBe(false);
    expect(result.slug).toBe("topic");
    expect(result.candidates).toContain("topic");
  });

  test("reports every artifact missing when the workspace is empty", () => {
    const root = workspace({});
    const result = checkContract("deepresearch", "topic", root);
    expect(result.met).toBe(false);
    expect(result.slug).toBe("topic");
    expect(result.missing.length).toBe(CONTRACTS.deepresearch.length);
  });

  test("prefers the slug with the most artifacts found", () => {
    const root = workspace({
      "outputs/.plans/partial.md": "plan",
      "outputs/.plans/complete.md": "plan",
      "outputs/.drafts/complete-draft.md": "draft",
      "outputs/.drafts/complete-cited.md": "cited",
      "outputs/complete.md": "final",
      "outputs/complete.provenance.md": "provenance",
    });
    const result = checkContract("deepresearch", "partial", root);
    expect(result.slug).toBe("complete");
  });
});

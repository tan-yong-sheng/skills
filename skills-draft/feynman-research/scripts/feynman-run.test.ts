/**
 * Behaviour tests for the driver script.
 *
 * These drive `feynman-run.ts` as a process, with a fake `feynman` on PATH,
 * so they check what a caller actually observes: the exit code, the printed
 * artifact paths, and the stderr messages.
 *
 *   bun test skills-draft/feynman-research/scripts/feynman-run.test.ts
 */

import { describe, expect, test } from "bun:test";
import { chmodSync, mkdirSync, mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const ENTRY = join(import.meta.dir, "feynman-run.ts");

/**
 * A fake feynman.
 *
 * It reads the slug out of the prompt (the driver states it there), works out
 * which workflow it was asked for, and writes that workflow's artifacts.
 * `skip` names artifacts it must not write, and `fail` makes it exit non-zero.
 * `fail_review` makes only the review pass exit non-zero, after it wrote its
 * files.
 */
const FAKE = `
slug=$(printf '%s' "$*" | tr '\\n' ' ' | sed -n 's/.*Use the slug "\\([^"]*\\)".*/\\1/p')
workflow=""
prev=""
for a in "$@"; do
  if [ "$prev" = "workflow" ]; then workflow="$a"; fi
  case "$a" in
    deepresearch|lit|review|audit|compare|draft|summarize|recipe) workflow="$a" ;;
  esac
  prev="$a"
done
cwd=""
prev=""
for a in "$@"; do
  if [ "$prev" = "--cwd" ]; then cwd="$a"; fi
  prev="$a"
done
mkdir -p "$cwd/outputs/.plans" "$cwd/outputs/.drafts"
case "$workflow" in
  deepresearch)
    [ "$SKIP" = "all" ] || touch "$cwd/outputs/.plans/$slug.md"
    [ "$SKIP" = "all" ] || touch "$cwd/outputs/.drafts/$slug-draft.md"
    [ "$SKIP" = "all" ] || touch "$cwd/outputs/.drafts/$slug-cited.md"
    [ "$SKIP" = "final" ] || [ "$SKIP" = "all" ] || touch "$cwd/outputs/$slug.md"
    [ "$SKIP" = "final" ] || [ "$SKIP" = "all" ] || touch "$cwd/outputs/$slug.provenance.md"
    ;;
  review)
    [ "$SKIP" = "review" ] || touch "$cwd/outputs/.plans/$slug-review-plan.md"
    [ "$SKIP" = "review" ] || touch "$cwd/outputs/.drafts/$slug-review-evidence.md"
    [ "$SKIP" = "review" ] || printf '# Review\\n\\n## Critical Issues\\n\\n### C-1 - a fabricated example\\n\\n## Major Issues\\n\\nM1. an unsupported claim\\n\\nm1. a minor slip\\n' > "$cwd/outputs/$slug-review.md"
    [ "$FAIL_REVIEW" = "1" ] && exit 2
    ;;
  lit)
    touch "$cwd/outputs/.plans/$slug.md"
    touch "$cwd/outputs/$slug.md"
    touch "$cwd/outputs/$slug.provenance.md"
    ;;
esac
[ "$FAIL" = "1" ] && exit 2
exit 0
`;

function fakeFeynman(env: { skip?: string; fail?: boolean } = {}): { bin: string } {
  const root = mkdtempSync(join(tmpdir(), "feynman-fake-"));
  const bin = join(root, "bin");
  mkdirSync(bin);
  const file = join(bin, "feynman");
  writeFileSync(file, `#!/bin/sh\n${FAKE}\n`);
  chmodSync(file, 0o755);
  return { bin, work: root, env };
}

type Run = { code: number; stdout: string; stderr: string };

async function run(
  args: string[],
  bin: string,
  env: Record<string, string> = {},
): Promise<Run> {
  const proc = Bun.spawn(["bun", ENTRY, ...args], {
    env: { ...process.env, PATH: `${bin}:${process.env.PATH}`, ...env },
    stdout: "pipe",
    stderr: "pipe",
  });
  const [stdout, stderr] = await Promise.all([
    new Response(proc.stdout).text(),
    new Response(proc.stderr).text(),
  ]);
  await proc.exited;
  return { code: proc.exitCode, stdout, stderr };
}

describe("feynman-run", () => {
  test("exits 0 and prints the artifact paths when the contract is met", async () => {
    const { bin } = fakeFeynman();
    const work = mkdtempSync(join(tmpdir(), "feynman-ws-"));
    const result = await run(
      ["deepresearch", "--slug", "topic", "the topic", "--workspace", work, "--no-review"],
      bin,
    );
    expect(result.code).toBe(0);
    expect(result.stdout).toContain("outputs/topic.md");
    expect(result.stderr).toContain("artifact contract met");
  });

  test("runs a review pass after deepresearch and reports its findings", async () => {
    const { bin } = fakeFeynman();
    const work = mkdtempSync(join(tmpdir(), "feynman-ws-"));
    const result = await run(
      ["deepresearch", "--slug", "topic", "the topic", "--workspace", work],
      bin,
    );
    expect(result.code).toBe(0);
    expect(result.stdout).toContain("outputs/topic-review.md");
    expect(result.stderr).toContain("review finding");
    expect(result.stderr).toContain("CRITICAL");
    expect(result.stderr).toContain("a fabricated example");
    expect(result.stderr).toContain("MINOR");
    expect(result.stderr).toContain("MAJOR");
  });

  test("skips the review pass with --no-review", async () => {
    const { bin } = fakeFeynman();
    const work = mkdtempSync(join(tmpdir(), "feynman-ws-"));
    const result = await run(
      ["deepresearch", "--slug", "topic", "the topic", "--workspace", work, "--no-review"],
      bin,
    );
    expect(result.code).toBe(0);
    expect(result.stdout).not.toContain("topic-review.md");
  });

  test("exits 5 (partial) when some required artifacts exist", async () => {
    const { bin } = fakeFeynman();
    const work = mkdtempSync(join(tmpdir(), "feynman-ws-"));
    const result = await run(
      ["deepresearch", "--slug", "topic", "the topic", "--workspace", work, "--no-review"],
      bin,
      { SKIP: "final" },
    );
    expect(result.code).toBe(5);
    expect(result.stderr).toContain("PARTIAL");
    expect(result.stdout).toContain("outputs/.plans/topic.md");
  });

  test("exits 1 when nothing was written at all", async () => {
    const { bin } = fakeFeynman();
    const work = mkdtempSync(join(tmpdir(), "feynman-ws-"));
    const result = await run(
      ["deepresearch", "--slug", "topic", "the topic", "--workspace", work, "--no-review"],
      bin,
      { SKIP: "all" },
    );
    expect(result.code).toBe(1);
  });

  test("exits 5 when the review pass does not complete", async () => {
    const { bin } = fakeFeynman();
    const work = mkdtempSync(join(tmpdir(), "feynman-ws-"));
    const result = await run(
      ["deepresearch", "--slug", "topic", "the topic", "--workspace", work],
      bin,
      { SKIP: "review" },
    );
    expect(result.code).toBe(5);
    expect(result.stderr).toContain("the review pass did not meet its contract");
  });

  test("exits 5 when the review pass wrote its artifacts but exited non-zero", async () => {
    const { bin } = fakeFeynman();
    const work = mkdtempSync(join(tmpdir(), "feynman-ws-"));
    const result = await run(
      ["deepresearch", "--slug", "topic", "the topic", "--workspace", work],
      bin,
      { FAIL_REVIEW: "1" },
    );
    expect(result.code).toBe(5);
    expect(result.stderr).toContain("the review pass wrote its artifacts but exited non-zero");
  });

  test("refuses to resume a session", async () => {
    const { bin } = fakeFeynman();
    const result = await run(["deepresearch", "--slug", "topic", "the topic", "--continue"], bin);
    expect(result.code).toBe(2);
    expect(result.stderr).toContain("resuming a session is refused");
  });

  test("passes a per-topic session directory to feynman", async () => {
    const root = mkdtempSync(join(tmpdir(), "feynman-fake-"));
    const bin = join(root, "bin");
    mkdirSync(bin);
    const file = join(bin, "feynman");
    writeFileSync(
      file,
      '#!/bin/sh\nprev=""\nfor a in "$@"; do if [ "$prev" = "--session-dir" ]; then echo "$a" > "$SENTINEL"; fi; prev="$a"; done\nexit 0\n',
    );
    chmodSync(file, 0o755);
    const work = mkdtempSync(join(tmpdir(), "feynman-ws-"));
    const sentinel = join(work, "session-dir.txt");
    await run(
      ["deepresearch", "--slug", "topic", "the topic", "--workspace", work],
      bin,
      { SENTINEL: sentinel },
    );
    const written = await Bun.file(sentinel).text();
    expect(written).toContain(join(work, "topic"));
    expect(written).toContain(".sessions");
  });
});

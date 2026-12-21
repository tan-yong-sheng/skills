/**
 * Run one Feynman research workflow and check that it left its artifacts on disk.
 *
 * The Feynman CLI exits 0 even when the model writes nothing: it reports the
 * artifacts it *intended* to write in its closing message. This script treats
 * the closing message as a claim and the filesystem as the fact. It exits
 * non-zero when the workflow's artifact contract is not met.
 *
 *   feynman-run <workflow> --slug <slug> "<prompt>" [options]
 *
 * Options:
 *   --slug <slug>        Required. Workspace folder name and file slug.
 *   --workspace <dir>    Workspace root. Default $FEYNMAN_WORKSPACE,
 *                        else $HOME/feynman-workspace.
 *   --model <spec>       Passed through to feynman --model.
 *   --thinking <level>   Passed through to feynman --thinking.
 *   --timeout <seconds>  Kill the run after this long. Defaults per workflow.
 *   --session-dir <dir>  Session storage. Default <workspace>/<slug>/.sessions.
 *   --keep-session       Persist the session (default: --no-session).
 *   --no-review          Skip the automatic review pass after deepresearch/lit.
 *
 * Exit codes:
 *   0  artifact contract met
 *   1  artifact contract not met
 *   2  usage error
 *   3  feynman exited non-zero
 *   4  timed out with nothing on disk
 *   5  partial: some required artifacts exist, the contract is not met
 */

import { spawn } from "node:child_process";
import { mkdirSync, readFileSync } from "node:fs";
import { homedir } from "node:os";
import { join, resolve } from "node:path";
import { checkContract, CONTRACTS, INTERACTIVE } from "./contract.ts";

/** The files each workflow must leave behind, from its prompt template. */
export type { Artifact } from "./contract.ts";
export { CONTRACTS, INTERACTIVE };


type Options = {
  workflow: string;
  slug: string;
  prompt: string;
  workspace: string;
  model?: string;
  thinking?: string;
  timeout: number;
  sessionDir?: string;
  keepSession: boolean;
  noReview: boolean;
};

/**
 * Default timeouts, in seconds, per workflow.
 *
 * A single global timeout was wrong for both ends: `summarize` rarely needs
 * more than ten minutes, and `lit` regularly needs more than the old 1400
 * seconds it was given. A timeout that fires is a failed run, so the limit
 * should fit the workflow's normal cost.
 */
export const WORKFLOW_TIMEOUTS: Record<string, number> = {
  summarize: 600,
  review: 1200,
  audit: 1200,
  compare: 1200,
  draft: 1200,
  deepresearch: 1800,
  lit: 2700,
  recipe: 1800,
};

/**
 * The timeout for the automatic review pass.
 *
 * It is longer than a standalone `review`: the pass verifies a finished
 * report against its sources, and on a big artifact it runs real checks
 * (it executed SQLite to confirm a WAL claim). Observed on this machine: a
 * review of a 10-page report was still working at 1200s.
 */
export const REVIEW_PASS_TIMEOUT = 2700;

const DEFAULT_TIMEOUT = 1800;

/** Workflows whose output is worth an adversarial second pass. */
const REVIEW_AFTER = new Set(["deepresearch", "lit"]);

function usage(message: string): never {
  console.error(`feynman-run: ${message}`);
  console.error(
    "usage: feynman-run <workflow> --slug <slug> \"<prompt>\" [--workspace DIR] [--model SPEC] [--thinking LEVEL] [--timeout SECONDS] [--session-dir DIR] [--keep-session]",
  );
  process.exit(2);
}

function parseArgs(argv: string[]): Options {
  const positional: string[] = [];
  let slug: string | undefined;
  let workspace = process.env.FEYNMAN_WORKSPACE ?? join(homedir(), "feynman-workspace");
  let model: string | undefined;
  let thinking: string | undefined;
  let timeout: number | undefined;
  let sessionDir: string | undefined;
  let keepSession = false;
  let noReview = false;

  if (argv.includes("--help") || argv.includes("-h")) {
    console.log(
      "feynman-run <workflow> --slug <slug> \"<prompt>\" [--workspace DIR] [--model SPEC] [--thinking LEVEL] [--timeout SECONDS] [--session-dir DIR] [--keep-session] [--no-review]",
    );
    console.log("");
    console.log("Runs one Feynman workflow in $FEYNMAN_WORKSPACE/<slug> and checks the");
    console.log("artifact contract on disk. Exit 0 = contract met, 1 = not met,");
    console.log("2 = usage error, 3 = feynman failed, 4 = timed out with nothing on");
    console.log("disk, 5 = partial (some required artifacts exist).");
    process.exit(0);
  }

  for (let i = 0; i < argv.length; i++) {
    const arg = argv[i];
    const next = () => {
      const value = argv[++i];
      if (value === undefined) usage(`${arg} needs a value`);
      return value;
    };
    switch (arg) {
      case "--slug": slug = next(); break;
      case "--workspace": workspace = next(); break;
      case "--model": model = next(); break;
      case "--thinking": thinking = next(); break;
      case "--timeout": timeout = Number.parseInt(next(), 10); break;
      case "--session-dir": sessionDir = next(); break;
      case "--keep-session": keepSession = true; break;
      case "--no-review": noReview = true; break;
      case "--continue":
      case "-c":
      case "--resume":
      case "-r":
        usage(
          "resuming a session is refused: each topic starts fresh, because a shared session store let one topic's run continue another topic's work",
        );
      default:
        if (arg.startsWith("--")) usage(`unknown option ${arg}`);
        positional.push(arg);
    }
  }

  if (positional.length < 2) usage("need a workflow and a prompt");
  const workflow = positional[0];
  if (!CONTRACTS[workflow]) {
    usage(`unknown workflow "${workflow}". Known: ${Object.keys(CONTRACTS).join(", ")}`);
  }
  if (!slug) usage("--slug is required");
  if (!/^[a-z0-9]+(-[a-z0-9]+)*$/.test(slug)) {
    usage(`--slug must be lowercase hyphenated words, got "${slug}"`);
  }
  const defaultTimeout = WORKFLOW_TIMEOUTS[workflow] ?? DEFAULT_TIMEOUT;
  const effectiveTimeout = timeout ?? defaultTimeout;
  if (!Number.isFinite(effectiveTimeout) || effectiveTimeout <= 0) {
    usage("--timeout must be a positive number of seconds");
  }
  return {
    workflow,
    slug,
    prompt: positional.slice(1).join(" "),
    workspace: resolve(workspace),
    model,
    thinking,
    timeout: effectiveTimeout,
    sessionDir,
    keepSession,
    noReview,
  };
}

type RunResult = { code: number | null; signal: NodeJS.Signals | null; timedOut: boolean; text: string };

function runFeynman(args: string[], timeoutSeconds: number): Promise<RunResult> {
  return new Promise((resolveRun) => {
    const child = spawn("feynman", args, {
      stdio: ["ignore", "pipe", "pipe"],
      // Feynman must not record ai-memory sessions; this env var is the
      // extension's documented off-switch for lifecycle capture.
      env: { ...process.env, AI_MEMORY_CAPTURE_OWNER: process.env.AI_MEMORY_CAPTURE_OWNER || "feynman-research-disabled" },
    });
    let buffer = "";
    let text = "";
    let timedOut = false;

    const timer = setTimeout(() => {
      timedOut = true;
      child.kill("SIGTERM");
      setTimeout(() => child.kill("SIGKILL"), 5000).unref();
    }, timeoutSeconds * 1000);

    child.stdout.on("data", (chunk) => {
      buffer += chunk.toString();
      let newline = buffer.indexOf("\n");
      while (newline !== -1) {
        const line = buffer.slice(0, newline).trim();
        buffer = buffer.slice(newline + 1);
        if (line.startsWith("{")) {
          try {
            const event = JSON.parse(line);
            // turn_end carries the assistant's final text for the turn.
            if (event.type === "turn_end") {
              const content = event.message?.content;
              if (Array.isArray(content)) {
                for (const part of content) {
                  if (part?.type === "text" && typeof part.text === "string") text = part.text;
                }
              }
            }
          } catch {
            // A non-JSON line is not fatal; the disk check is the real gate.
          }
        }
        newline = buffer.indexOf("\n");
      }
    });
    child.stderr.on("data", (chunk) => process.stderr.write(chunk));

    child.on("close", (code, signal) => {
      clearTimeout(timer);
      resolveRun({ code, signal, timedOut, text });
    });
  });
}

function verificationLine(text: string): string | undefined {
  return text.split("\n").find((line) => /Verification:/.test(line))?.trim();
}

/**
 * Pull the severity-tagged findings out of a review report.
 *
 * The reviewer writes findings under headings like "Critical Issues", and
 * numbers them "C1", "M1", "m1" or tags them "[high]". Both shapes are
 * common, so both are read. The point of the review is that the findings
 * reach the caller, not that a file appeared.
 */
function readFindings(path: string): string[] {
  let body: string;
  try {
    body = readFileSync(path, "utf8");
  } catch {
    return [];
  }
  const findings: string[] = [];
  for (const line of body.split("\n")) {
    // A coded finding is often a heading ("### C1. ..."), so it is checked
    // before the heading branch swallows it.
    // The reviewer codes its findings "C1", "C-1", "M1", "m1", sometimes as a
    // heading. The separator varies, so it is loose here.
    const coded = /^\s*(?:#{1,6}\s*)?([CMcm])-?(\d{1,2})\s*[.:-]\s+(.+)$/.exec(line);
    if (coded) {
      const code = `${coded[1]}${coded[2]}`;
      const letter = coded[1].toUpperCase();
      // "M" is major when upper case, minor when lower case.
      const level = letter === "C" ? "CRITICAL" : coded[1] === coded[1].toUpperCase() ? "MAJOR" : "MINOR";
      findings.push(`${level} (${code}): ${coded[3].trim()}`);
      continue;
    }
    const heading = /^#{1,6}\s+(.+)$/.exec(line);
    if (heading) {
      continue;
    }
    const tagged = /^\s*(?:\*\*)?\[?(critical|high|medium|low|info)\]?(?:\*\*)?[:\s-]+(.+)$/i.exec(line);
    if (tagged) {
      findings.push(`${tagged[1].toUpperCase()}: ${tagged[2].trim()}`);
    }
  }
  return findings.slice(0, 20);
}

/**
 * Pin the slug for this run.
 *
 * Every workflow prompt starts with "derive a short slug from the topic", and
 * the CLI has no flag to set it - so the model picks its own, which rarely
 * matches the slug the caller asked for. Stating the slug in the prompt makes
 * the requested one authoritative.
 */
function withSlugInstruction(prompt: string, slug: string): string {
  return `${prompt}\n\nUse the slug "${slug}" for every file in this run.`;
}

const options = parseArgs(process.argv.slice(2));

if (INTERACTIVE.has(options.workflow)) {
  console.error(
    `feynman-run: "${options.workflow}" stops for an execution-environment choice and needs a human. Run it in the REPL, or drive the CLI directly.`,
  );
  process.exit(2);
}

const dir = join(options.workspace, options.slug);
mkdirSync(dir, { recursive: true });

type RunOutcome = {
  timedOut: boolean;
  failed: boolean;
  contract: ReturnType<typeof checkContract>;
  verdict?: string;
};

async function runWorkflow(
  workflow: string,
  slug: string,
  prompt: string,
  workDir: string,
  timeoutSeconds: number,
): Promise<RunOutcome> {
  mkdirSync(workDir, { recursive: true });
  const args = ["--cwd", workDir, "--mode", "json"];
  if (options.model) args.push("--model", options.model);
  if (options.thinking) args.push("--thinking", options.thinking);
  args.push("--session-dir", options.sessionDir ?? join(workDir, ".sessions"));
  if (!options.keepSession) args.push("--no-session");
  args.push(workflow, withSlugInstruction(prompt, slug));

  console.error(`[feynman-run] ${workflow} in ${workDir} (timeout ${timeoutSeconds}s)`);
  const result = await runFeynman(args, timeoutSeconds);
  const contract = checkContract(workflow, slug, workDir);
  return {
    timedOut: result.timedOut,
    failed: result.code !== 0,
    contract,
    verdict: verificationLine(result.text),
  };
}

/** True when at least one required artifact landed on disk. */
function hasPartialArtifacts(outcome: RunOutcome): boolean {
  return outcome.contract.present.length > 0;
}

function reportMissing(outcome: RunOutcome): void {
  const missing = outcome.contract.missing.join(", ");
  console.error(
    `[feynman-run] artifact contract not met for "${options.workflow}"${outcome.contract.slug ? ` (slug "${outcome.contract.slug}")` : ""}: missing ${missing}`,
  );
  if (outcome.contract.candidates.length > 1) {
    console.error(`[feynman-run] slugs seen on disk: ${outcome.contract.candidates.join(", ")}`);
  }
  if (outcome.verdict) console.error(`[feynman-run] the run reported: ${outcome.verdict}`);
}

const outcome = await runWorkflow(
  options.workflow,
  options.slug,
  options.prompt,
  dir,
  options.timeout,
);

for (const path of outcome.contract.present) console.log(path);

if (outcome.timedOut) {
  console.error(`[feynman-run] timed out after ${options.timeout}s`);
  // A run that wrote every artifact before the clock ran out did its job,
  // even if the model kept talking afterwards.
  if (outcome.contract.met) {
    console.error(`[feynman-run] artifact contract met for "${options.workflow}"`);
    if (outcome.verdict) console.error(`[feynman-run] ${outcome.verdict}`);
    process.exit(0);
  }
  if (hasPartialArtifacts(outcome)) {
    reportMissing(outcome);
    console.error("[feynman-run] PARTIAL: some required artifacts exist. Re-run to finish the missing ones.");
    process.exit(5);
  }
  process.exit(4);
}
if (outcome.failed) {
  console.error(`[feynman-run] feynman exited non-zero`);
  if (hasPartialArtifacts(outcome)) {
    reportMissing(outcome);
    console.error("[feynman-run] PARTIAL: some required artifacts exist.");
    process.exit(5);
  }
  process.exit(3);
}
if (!outcome.contract.met) {
  reportMissing(outcome);
  if (hasPartialArtifacts(outcome)) {
    console.error("[feynman-run] PARTIAL: some required artifacts exist, the contract is not met.");
    process.exit(5);
  }
  console.error("[feynman-run] the model completed the work without writing the files. Re-run with --model <a model that has been seen to write the artifacts>.");
  process.exit(1);
}

console.error(`[feynman-run] artifact contract met for "${options.workflow}"`);
if (outcome.verdict) console.error(`[feynman-run] ${outcome.verdict}`);

// A standalone review run prints its own findings; the automatic review
// pass below prints them from the review report it just read.
if (options.workflow === "review") {
  const reportSlug = outcome.contract.slug ?? options.slug;
  for (const finding of readFindings(join(dir, "outputs", `${reportSlug}-review.md`))) {
    console.error(`[feynman-run] review finding: ${finding}`);
  }
}

/**
 * The adversarial second pass.
 *
 * The in-run verifier reported "PASS WITH NOTES" on a report that carried a
 * fabricated example, so the workflow's own self-check is not enough. The
 * reviewer runs as a separate workflow, in its own workspace, over the
 * finished report.
 */
if (REVIEW_AFTER.has(options.workflow) && !options.noReview) {
  const reviewDir = join(options.workspace, `${options.slug}-review`);
  const reportPath = join(dir, "outputs", `${options.slug}.md`);
  const reviewPrompt =
    `Review this AI research artifact: ${reportPath}\n\n` +
    `It was produced by the "${options.workflow}" workflow on this topic: ${options.prompt}\n\n` +
    `Verify its claims against the cited sources by reading them. Do not re-run the subject's code or ` +
    `experiments.\n\n` +
    `Write these three files, using the slug "${options.slug}":\n` +
    `- outputs/.plans/${options.slug}-review-plan.md\n` +
    `- outputs/.drafts/${options.slug}-review-evidence.md\n` +
    `- outputs/${options.slug}-review.md\n\n` +
    `Write the final review as soon as you have the findings. List each finding with a severity ` +
    `(critical, major, minor).`;

  // The review runs in its own folder but keeps the topic's slug: the review
  // workflow names its own files "<slug>-review.md", so a slug of
  // "<slug>-review" would ask for "<slug>-review-review.md".
  const review = await runWorkflow(
    "review",
    options.slug,
    reviewPrompt,
    reviewDir,
    REVIEW_PASS_TIMEOUT,
  );
  for (const path of review.contract.present) console.log(path);
  if (review.contract.met) {
    // The review wrote its files but the process itself failed. The main run
    // treats that as partial (exit 5), so the review pass does too. A review
    // that timed out after writing its files keeps the main run's policy of
    // accepting a met contract.
    if (review.failed && !review.timedOut) {
      console.error("[feynman-run] the review pass wrote its artifacts but exited non-zero");
      console.error("[feynman-run] PARTIAL: the main contract was met, the review pass did not complete.");
      process.exit(5);
    }
    const reportSlug = review.contract.slug ?? options.slug;
    const reportPath = join(reviewDir, "outputs", `${reportSlug}-review.md`);
    console.error(`[feynman-run] review contract met: ${reportPath}`);
    const findings = readFindings(reportPath);
    for (const finding of findings) console.error(`[feynman-run] review finding: ${finding}`);
  } else {
    console.error(`[feynman-run] the review pass did not meet its contract: missing ${review.contract.missing.join(", ")}`);
    if (review.timedOut) console.error(`[feynman-run] the review pass timed out after ${REVIEW_PASS_TIMEOUT}s`);
    else if (review.failed) console.error("[feynman-run] the review pass itself failed");
    console.error("[feynman-run] PARTIAL: the main contract was met, the review pass did not complete.");
    process.exit(5);
  }
}

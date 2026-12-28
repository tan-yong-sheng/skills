import { describe, expect, test } from "bun:test";
import { mkdtempSync, rmSync, writeFileSync, mkdirSync, chmodSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

// A checkout path can contain a space, and URL.pathname keeps the escape.
const GUARD = fileURLToPath(new URL("./file-size-guard.sh", import.meta.url));

// chmod cannot stop root from reading a file, so that case is untestable here.
const isRoot = typeof process.getuid === "function" && process.getuid() === 0;

type Options = {
  /** Stage the files in a fresh git repo instead of passing them as arguments. */
  stage?: boolean;
  /** Files written to the work tree after staging, so they stay unstaged. */
  unstaged?: Record<string, string | Buffer>;
  /** Run the guard from this directory inside the temp repo. */
  cwd?: string;
  /** Pass the file names as given instead of absolute paths. */
  relative?: boolean;
  /** Called with the temp directory after the files are written. */
  prepare?: (dir: string) => void;
};

async function runGuard(
  args: string[],
  files: Record<string, string | Buffer>,
  options: Options = {},
): Promise<{ code: number; out: string }> {
  const dir = mkdtempSync(join(tmpdir(), "file-size-guard-"));
  try {
    const names = Object.keys(files);
    for (const [name, content] of Object.entries(files)) {
      const path = join(dir, name);
      mkdirSync(join(path, ".."), { recursive: true });
      writeFileSync(path, content);
    }

    let fullArgs = [...args];
    if (options.stage) {
      const init = Bun.spawn(["git", "init", "-q", "."], { cwd: dir });
      await init.exited;
      const config = Bun.spawn(
        ["git", "config", "user.email", "test@example.com"],
        { cwd: dir },
      );
      await config.exited;
      if (names.length > 0) {
        const add = Bun.spawn(["git", "add", "--", ...names], { cwd: dir });
        await add.exited;
      }
      for (const [name, content] of Object.entries(options.unstaged ?? {})) {
        const path = join(dir, name);
        mkdirSync(join(path, ".."), { recursive: true });
        writeFileSync(path, content);
      }
    } else {
      const paths = options.relative
        ? ["--", ...names]
        : names.map((n) => join(dir, n));
      fullArgs = [...args, ...paths];
    }

    options.prepare?.(dir);

    const proc = Bun.spawn(["bash", GUARD, ...fullArgs], {
      cwd: options.cwd ? join(dir, options.cwd) : dir,
      stdout: "pipe",
      stderr: "pipe",
    });
    const [stdout, stderr, code] = await Promise.all([
      proc.stdout.text(),
      proc.stderr.text(),
      proc.exited,
    ]);
    return { code, out: stdout + stderr };
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
}

describe("file-size-guard", () => {
  test("passes a small file", async () => {
    const { code, out } = await runGuard(["--mode", "block"], {
      "small.md": "hello\n",
    });
    expect(code).toBe(0);
    expect(out).not.toContain("over the");
  });

  test("blocks a file over the limit", async () => {
    const { code, out } = await runGuard(["--mode", "block"], {
      "big.md": "x".repeat(25_000),
    });
    expect(code).toBe(1);
    expect(out).toContain("big.md");
    expect(out).toContain("6250 tokens");
  });

  test("counts characters, not bytes, for multi-byte text", async () => {
    // 20,000 CJK characters are 60,000 bytes. A byte count would read this as
    // 15,000 tokens; the character count reads it as 5,000, which is the
    // number cookout's max-file-tokens rule would report.
    const cjk = "\u4e2d".repeat(20_000);
    const atLimit = await runGuard(
      ["--mode", "block", "--limit", "5000"],
      { "cjk.md": cjk },
    );
    expect(atLimit.code).toBe(0);
    expect(atLimit.out).not.toContain("over the");

    const overLimit = await runGuard(
      ["--mode", "block", "--limit", "4999"],
      { "cjk.md": cjk },
    );
    expect(overLimit.code).toBe(1);
    expect(overLimit.out).toContain("5000 tokens");
  });

  test("warns without blocking by default", async () => {
    const { code, out } = await runGuard([], { "big.md": "x".repeat(25_000) });
    expect(code).toBe(0);
    expect(out).toContain("warning only");
  });

  test("stays silent in off mode", async () => {
    const { code, out } = await runGuard(["--mode", "off", "--verbose"], {
      "big.md": "x".repeat(25_000),
    });
    expect(code).toBe(0);
    expect(out).toBe("");
  });

  test("honours a custom limit", async () => {
    const { code } = await runGuard(["--mode", "block", "--limit", "1"], {
      "small.md": "hello\n",
    });
    expect(code).toBe(1);
  });

  test("skips lock files", async () => {
    const { code, out } = await runGuard(["--mode", "block"], {
      "package-lock.json": "x".repeat(30_000),
    });
    expect(code).toBe(0);
    expect(out).not.toContain("package-lock.json");
  });

  test("skips binary files", async () => {
    const { code, out } = await runGuard(["--mode", "block"], {
      "blob.bin": Buffer.from([0, 1, 2, 3, 0, 5]),
    });
    expect(code).toBe(0);
    expect(out).not.toContain("blob.bin");
  });

  test("skips a path matched by --exclude", async () => {
    const { code } = await runGuard(
      ["--mode", "block", "--exclude", "big.md"],
      { "big.md": "x".repeat(25_000) },
    );
    expect(code).toBe(0);
  });

  test("reports the number of files it checked", async () => {
    const { code, out } = await runGuard(["--verbose"], {
      "a.md": "one\n",
      "b.md": "two\n",
    });
    expect(code).toBe(0);
    expect(out).toContain("checked 2 file(s)");
  });

  test("checks the staged set when given no files", async () => {
    const { code, out } = await runGuard(
      ["--mode", "block", "--verbose"],
      { "small.md": "hello\n", "big.md": "x".repeat(25_000) },
      { stage: true },
    );
    expect(code).toBe(1);
    expect(out).toContain("checked 2 file(s)");
    expect(out).toContain("big.md");
  });

  test("ignores files that are not staged", async () => {
    const { code, out } = await runGuard(
      ["--mode", "block", "--verbose"],
      { "small.md": "hello\n" },
      { stage: true, unstaged: { "big.md": "x".repeat(25_000) } },
    );
    expect(code).toBe(0);
    expect(out).toContain("checked 1 file(s)");
    expect(out).not.toContain("big.md");
  });

  test("checks nothing when nothing is staged", async () => {
    const { code, out } = await runGuard(
      ["--mode", "block", "--verbose"],
      {},
      { stage: true },
    );
    expect(code).toBe(0);
    expect(out).toContain("checked 0 file(s)");
  });

  test("measures the staged content, not the working tree copy", async () => {
    // The index holds the big file and the working tree copy is small. The
    // commit would carry the big one, so the guard has to block.
    const { code, out } = await runGuard(
      ["--mode", "block", "--verbose"],
      { "big.md": "x".repeat(25_000) },
      { stage: true, unstaged: { "big.md": "small\n" } },
    );
    expect(code).toBe(1);
    expect(out).toContain("checked 1 file(s)");
    expect(out).toContain("big.md");
  });

  test("resolves staged paths from the repository root", async () => {
    const { code, out } = await runGuard(
      ["--mode", "block", "--verbose"],
      { "src/big.md": "x".repeat(25_000) },
      { stage: true, cwd: "src" },
    );
    expect(code).toBe(1);
    expect(out).toContain("src/big.md");
  });

  test("checks every tracked file with --all-tracked", async () => {
    const { code, out } = await runGuard(
      ["--mode", "block", "--all-tracked", "--verbose"],
      { "big.md": "x".repeat(25_000) },
      { stage: true },
    );
    expect(code).toBe(1);
    expect(out).toContain("checked 1 file(s)");
  });

  test("checks a file whose name starts with a dash", async () => {
    const { code, out } = await runGuard(
      ["--mode", "block"],
      { "-big.md": "x".repeat(25_000) },
      { relative: true },
    );
    expect(code).toBe(1);
    expect(out).toContain("-big.md");
  });

  test("rejects an unknown mode", async () => {
    const { code, out } = await runGuard(["--mode", "nope"], { "a.md": "x" });
    expect(code).toBe(2);
    expect(out).toContain("--mode must be off, warn or block");
  });

  test("rejects a non-numeric limit", async () => {
    const { code, out } = await runGuard(["--limit", "many"], { "a.md": "x" });
    expect(code).toBe(2);
    expect(out).toContain("--limit must be a positive integer");
  });

  test("rejects a missing option value", async () => {
    const { code, out } = await runGuard(["--limit"], {});
    expect(code).toBe(2);
    expect(out).toContain("--limit needs a value");
  });

  test("does not read the next flag as an option value", async () => {
    const { code, out } = await runGuard(["--limit", "--mode", "warn"], {});
    expect(code).toBe(2);
    expect(out).toContain("--limit must be a positive integer");
  });

  test("rejects a chars-per-token of zero", async () => {
    const { code, out } = await runGuard(["--chars-per-token", "0"], {
      "small.md": "hello\n",
    });
    expect(code).toBe(2);
    expect(out).toContain("--chars-per-token");
  });

  test("reads a limit with a leading zero as decimal", async () => {
    // 05000 is 5000, not the octal 2560.
    const { code, out } = await runGuard(
      ["--mode", "block", "--limit", "05000"],
      { "big.md": "x".repeat(20_000) },
    );
    expect(code).toBe(0);
    expect(out).not.toContain("over the");
  });

  test.skipIf(isRoot)("fails when a file cannot be read", async () => {
    const { code, out } = await runGuard(
      ["--mode", "block"],
      { "locked.md": "x".repeat(25_000) },
      { prepare: (dir) => chmodSync(join(dir, "locked.md"), 0o000) },
    );
    expect(code).toBe(2);
    expect(out).toContain("cannot read");
    expect(out).toContain("locked.md");
  });
});

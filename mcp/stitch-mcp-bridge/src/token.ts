#!/usr/bin/env bun

/**
 * Google Stitch OAuth token helper.
 *
 * Mints a fresh access token via gcloud Application Default Credentials.
 *
 * Usage:
 *   bun run src/token.ts
 *   bun run src/token.ts --header
 */

const TOKEN_COMMAND = [
  "gcloud",
  "auth",
  "application-default",
  "print-access-token",
];

function log(message: string): void {
  console.error(`[stitch-token] ${message}`);
}

function fail(message: string): never {
  log(message);
  process.exit(1);
}

async function accessToken(): Promise<string> {
  const child = Bun.spawn(TOKEN_COMMAND, {
    stdout: "pipe",
    stderr: "pipe",
  });

  const [stdout, stderr, exitCode] = await Promise.all([
    new Response(child.stdout).text(),
    new Response(child.stderr).text(),
    child.exited,
  ]);

  if (exitCode !== 0) {
    throw new Error(
      `gcloud application-default print-access-token failed: ${
        stderr.trim() || `exit code ${exitCode}`
      }`,
    );
  }

  const token = stdout.trim();

  if (!token) {
    throw new Error("gcloud returned an empty access token.");
  }

  return token;
}

function quotaProject(): string {
  return (
    process.env.GOOGLE_CLOUD_PROJECT ??
    process.env.STITCH_QUOTA_PROJECT ??
    ""
  ).trim();
}

async function main(): Promise<void> {
  const token = await accessToken();

  if (process.argv.includes("--header")) {
    const headers: Record<string, string> = {
      Authorization: `Bearer ${token}`,
    };

    const project = quotaProject();

    if (project) {
      headers["x-goog-user-project"] = project;
    }

    console.log(JSON.stringify(headers));
    return;
  }

  console.log(token);
}

main().catch((error) => {
  fail(error instanceof Error ? error.message : String(error));
});

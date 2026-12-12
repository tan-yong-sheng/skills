#!/usr/bin/env bun

/**
 * Google Colab OAuth token helper.
 *
 * Replaces the Python colab_token.py helper.
 *
 * Usage:
 *   bun run src/token.ts
 *   bun run src/token.ts --header
 *
 * Credential source:
 *   Linux Secret Service
 *   service=google-colab-cli
 *   username=oauth_token
 */

const KEYRING_SERVICE = "google-colab-cli";
const KEYRING_USERNAME = "oauth_token";

const REQUIRED_SCOPE =
  "https://www.googleapis.com/auth/colaboratory";

const TOKEN_ENDPOINT = "https://oauth2.googleapis.com/token";

interface OAuthCredentials {
  token?: string;
  access_token?: string;
  refresh_token?: string;
  token_uri?: string;
  client_id?: string;
  client_secret?: string;
  scopes?: string[];
  expiry?: string;
}

function log(message: string): void {
  console.error(`[colab-token] ${message}`);
}

function fail(message: string): never {
  log(message);
  process.exit(1);
}

async function readKeyring(): Promise<OAuthCredentials> {
  const child = Bun.spawn(
    [
      "secret-tool",
      "lookup",
      "service",
      KEYRING_SERVICE,
      "username",
      KEYRING_USERNAME,
    ],
    {
      stdout: "pipe",
      stderr: "pipe",
    },
  );

  const [stdout, stderr, exitCode] = await Promise.all([
    new Response(child.stdout).text(),
    new Response(child.stderr).text(),
    child.exited,
  ]);

  if (exitCode !== 0 || !stdout.trim()) {
    throw new Error(
      `Cannot retrieve Colab credentials from Linux Secret Service. ${
        stderr.trim()
      }`,
    );
  }

  let credentials: OAuthCredentials;

  try {
    credentials = JSON.parse(stdout.trim());
  } catch {
    throw new Error(
      "Keyring entry is not a valid JSON OAuth credential object.",
    );
  }

  if (!credentials || typeof credentials !== "object") {
    throw new Error("Invalid OAuth credential structure.");
  }

  return credentials;
}

function hasRequiredScope(credentials: OAuthCredentials): boolean {
  return (
    Array.isArray(credentials.scopes) &&
    credentials.scopes.includes(REQUIRED_SCOPE)
  );
}

function isTokenExpired(credentials: OAuthCredentials): boolean {
  if (!credentials.token && !credentials.access_token) {
    return true;
  }

  if (!credentials.expiry) {
    return false;
  }

  const expiry = Date.parse(credentials.expiry);

  if (Number.isNaN(expiry)) {
    throw new Error("OAuth credential expiry has an invalid format.");
  }

  // Refresh 60 seconds before expiration.
  return expiry <= Date.now() + 60_000;
}

async function refreshToken(
  credentials: OAuthCredentials,
): Promise<string> {
  if (!credentials.refresh_token || !credentials.client_id) {
    throw new Error(
      "Expired credentials lack a refresh token or client ID. " +
      "Reauthenticate using: colab --auth oauth2 sessions",
    );
  }

  const body = new URLSearchParams({
    grant_type: "refresh_token",
    refresh_token: credentials.refresh_token,
    client_id: credentials.client_id,
  });

  if (credentials.client_secret) {
    body.set("client_secret", credentials.client_secret);
  }

  const response = await fetch(
    credentials.token_uri || TOKEN_ENDPOINT,
    {
      method: "POST",
      headers: {
        "Content-Type": "application/x-www-form-urlencoded",
      },
      body,
      signal: AbortSignal.timeout(20_000),
    },
  );

  if (!response.ok) {
    // Do not print the response body; it may contain sensitive details.
    throw new Error(
      `OAuth refresh failed with HTTP ${response.status}.`,
    );
  }

  const result = await response.json() as {
    access_token?: string;
    expires_in?: number;
  };

  if (!result.access_token) {
    throw new Error("OAuth refresh returned no access token.");
  }

  // Intentionally do not persist the refreshed token.
  return result.access_token;
}

async function accessToken(): Promise<string> {
  const credentials = await readKeyring();

  if (!hasRequiredScope(credentials)) {
    throw new Error(
      `Missing required OAuth scope: ${REQUIRED_SCOPE}`,
    );
  }

  if (isTokenExpired(credentials)) {
    return refreshToken(credentials);
  }

  const token = credentials.token || credentials.access_token;

  if (!token) {
    throw new Error("No usable OAuth access token found.");
  }

  return token;
}

async function quotaProject(): Promise<string> {
  const configured = process.env.GOOGLE_CLOUD_PROJECT?.trim();

  if (configured) {
    return configured;
  }

  try {
    const child = Bun.spawn(
      ["gcloud", "config", "get-value", "project"],
      {
        stdout: "pipe",
        stderr: "ignore",
      },
    );

    const [stdout, exitCode] = await Promise.all([
      new Response(child.stdout).text(),
      child.exited,
    ]);

    if (exitCode === 0) {
      const project = stdout.trim();

      if (project && project !== "(unset)") {
        return project;
      }
    }
  } catch {
    // Quota project is optional at this stage.
  }

  return "";
}

async function main(): Promise<void> {
  const token = await accessToken();

  if (process.argv.includes("--header")) {
    const headers: Record<string, string> = {
      Authorization: `Bearer ${token}`,
    };

    const project = await quotaProject();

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

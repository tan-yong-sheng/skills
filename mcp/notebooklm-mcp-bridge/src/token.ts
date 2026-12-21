#!/usr/bin/env bun

/**
 * Gemini Notebook API OAuth token helper.
 *
 * Uses the project's own "Desktop app" OAuth client so that the
 * `https://www.googleapis.com/auth/notebook` scope is granted to this
 * project (gcloud's built-in client is what Google blocks).
 *
 * Usage:
 *   bun run src/token.ts --login    open the browser to grant consent
 *   bun run src/token.ts --header   print the Authorization header as JSON
 *
 * Credential source:
 *   Linux Secret Service
 *   service=google-notebooklm-cli
 *   username=oauth_token
 */

const KEYRING_SERVICE = "google-notebooklm-cli";
const KEYRING_USERNAME = "oauth_token";

const REQUIRED_SCOPE = "https://www.googleapis.com/auth/notebook";
const SCOPES = [
  REQUIRED_SCOPE,
  "https://www.googleapis.com/auth/cloud-platform",
  "openid",
  "email",
];

const TOKEN_ENDPOINT = "https://oauth2.googleapis.com/token";
const AUTH_ENDPOINT = "https://accounts.google.com/o/oauth2/auth";

interface OAuthCredentials {
  access_token?: string;
  refresh_token?: string;
  token_uri?: string;
  client_id?: string;
  client_secret?: string;
  scopes?: string[];
  expiry?: string;
}

function log(message: string): void {
  console.error(`[notebooklm-token] ${message}`);
}

function fail(message: string): never {
  log(message);
  process.exit(1);
}

async function readClientConfig(): Promise<OAuthCredentials> {
  const child = Bun.spawn(
    ["secret-tool", "lookup", "service", KEYRING_SERVICE, "username", "client_json"],
    { stdout: "pipe", stderr: "pipe" },
  );
  const [stdout, stderr, exitCode] = await Promise.all([
    new Response(child.stdout).text(),
    new Response(child.stderr).text(),
    child.exited,
  ]);

  if (exitCode !== 0 || !stdout.trim()) {
    throw new Error(
      `Cannot retrieve the OAuth client from the keyring. ${stderr.trim()}`,
    );
  }

  const parsed = JSON.parse(stdout.trim()) as {
    installed?: OAuthCredentials;
  };
  const config = parsed.installed;

  if (!config?.client_id || !config.client_secret) {
    throw new Error("Stored OAuth client is missing client_id or client_secret.");
  }

  return config;
}

async function readKeyring(): Promise<OAuthCredentials> {
  const child = Bun.spawn(
    ["secret-tool", "lookup", "service", KEYRING_SERVICE, "username", KEYRING_USERNAME],
    { stdout: "pipe", stderr: "pipe" },
  );
  const [stdout, stderr, exitCode] = await Promise.all([
    new Response(child.stdout).text(),
    new Response(child.stderr).text(),
    child.exited,
  ]);

  if (exitCode !== 0 || !stdout.trim()) {
    throw new Error(
      `Cannot retrieve NotebookLM credentials from the keyring. ${stderr.trim()}`,
    );
  }

  return JSON.parse(stdout.trim()) as OAuthCredentials;
}

async function writeKeyring(credentials: OAuthCredentials): Promise<void> {
  const child = Bun.spawn(
    [
      "secret-tool",
      "store",
      "--label=NotebookLM MCP OAuth token",
      "service",
      KEYRING_SERVICE,
      "username",
      KEYRING_USERNAME,
    ],
    { stdin: "pipe", stdout: "pipe", stderr: "pipe" },
  );
  child.stdin.write(JSON.stringify(credentials));
  child.stdin.end();
  const exitCode = await child.exited;
  if (exitCode !== 0) {
    throw new Error("Failed to store the token in the keyring.");
  }
}

function base64url(input: Uint8Array): string {
  return Buffer.from(input).toString("base64url");
}

function randomString(length = 64): string {
  const bytes = new Uint8Array(length);
  crypto.getRandomValues(bytes);
  return base64url(bytes);
}

async function sha256(input: string): Promise<Uint8Array> {
  return new Uint8Array(
    await crypto.subtle.digest("SHA-256", new TextEncoder().encode(input)),
  );
}

async function login(): Promise<void> {
  const client = await readClientConfig();
  const verifier = randomString(64);
  const challenge = base64url(await sha256(verifier));
  const state = randomString(24);

  const redirectUri = "http://127.0.0.1:52789/oauth2callback";
  const url = new URL(AUTH_ENDPOINT);
  url.searchParams.set("client_id", client.client_id ?? "");
  url.searchParams.set("redirect_uri", redirectUri);
  url.searchParams.set("response_type", "code");
  url.searchParams.set("scope", SCOPES.join(" "));
  url.searchParams.set("code_challenge", challenge);
  url.searchParams.set("code_challenge_method", "S256");
  url.searchParams.set("state", state);
  url.searchParams.set("access_type", "offline");
  url.searchParams.set("prompt", "consent");

  console.error(
    `Opening the consent screen. If it does not open, visit:\n${url.href}`,
  );

  const server = Bun.serve({
    port: 52789,
    hostname: "127.0.0.1",
    fetch(request) {
      const requestUrl = new URL(request.url);
      const code = requestUrl.searchParams.get("code");
      const error = requestUrl.searchParams.get("error");

      if (error) {
        return new Response(`Authorization failed: ${error}`, { status: 400 });
      }

      if (!code || requestUrl.searchParams.get("state") !== state) {
        return new Response("Invalid callback.", { status: 400 });
      }

      void completeLogin(code, verifier, redirectUri, client).then(
        () => server.stop(),
        (loginError: unknown) => {
          console.error(String(loginError));
          server.stop();
        },
      );

      return new Response(
        "<html><body><h2>NotebookLM MCP authorized.</h2><p>You can close this tab.</p></body></html>",
        { headers: { "Content-Type": "text/html" } },
      );
    },
  });

  const opener = Bun.spawn(["xdg-open", url.href], {
    stdout: "ignore",
    stderr: "ignore",
  });
  opener.unref();
}

async function completeLogin(
  code: string,
  verifier: string,
  redirectUri: string,
  client: OAuthCredentials,
): Promise<void> {
  const body = new URLSearchParams({
    grant_type: "authorization_code",
    code,
    client_id: client.client_id as string,
    client_secret: client.client_secret as string,
    redirect_uri: redirectUri,
    code_verifier: verifier,
  });

  const response = await fetch(TOKEN_ENDPOINT, {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body,
    signal: AbortSignal.timeout(20_000),
  });

  if (!response.ok) {
    throw new Error(`Token exchange failed with HTTP ${response.status}.`);
  }

  const result = (await response.json()) as {
    access_token?: string;
    refresh_token?: string;
    expires_in?: number;
    scope?: string;
  };

  if (!result.access_token) {
    throw new Error("Token exchange returned no access token.");
  }

  const expiresIn = result.expires_in ?? 3600;
  const credentials: OAuthCredentials = {
    access_token: result.access_token,
    refresh_token: result.refresh_token,
    token_uri: TOKEN_ENDPOINT,
    client_id: client.client_id,
    client_secret: client.client_secret,
    scopes: (result.scope ?? SCOPES.join(" ")).split(" "),
    expiry: new Date(Date.now() + expiresIn * 1000).toISOString(),
  };

  await writeKeyring(credentials);
  console.error("Token stored. Scope granted: " + (result.scope ?? "unknown"));
}

function isExpired(credentials: OAuthCredentials): boolean {
  if (!credentials.expiry) return true;
  const expiry = Date.parse(credentials.expiry);
  if (Number.isNaN(expiry)) return true;
  return expiry <= Date.now() + 60_000;
}

let refreshInFlight: Promise<OAuthCredentials> | undefined;

async function refresh(
  credentials: OAuthCredentials,
): Promise<OAuthCredentials> {
  refreshInFlight ??= requestRefresh(credentials).finally(() => {
    refreshInFlight = undefined;
  });

  return await refreshInFlight;
}

async function requestRefresh(
  credentials: OAuthCredentials,
): Promise<OAuthCredentials> {
  if (!credentials.refresh_token || !credentials.client_id) {
    throw new Error(
      "No refresh token stored. Run: bun run src/token.ts --login",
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

  const response = await fetch(credentials.token_uri || TOKEN_ENDPOINT, {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body,
    signal: AbortSignal.timeout(20_000),
  });

  if (!response.ok) {
    const detail = await response.text().catch(() => "");
    let errorCode = "";
    let errorDescription = "";

    try {
      const parsed = JSON.parse(detail) as {
        error?: string;
        error_description?: string;
      };
      errorCode = parsed.error ?? "";
      errorDescription = parsed.error_description ?? "";
    } catch {
      // Non-JSON error body; fall back to the status code only.
    }

    const parts = [`OAuth refresh failed with HTTP ${response.status}`];
    const reason = errorDescription || errorCode;

    if (reason) {
      parts.push(`- ${reason}`);
    }

    if (errorCode === "invalid_grant") {
      parts.push("Run: bun run src/token.ts --login");
    }

    throw new Error(parts.join(" "));
  }

  const result = (await response.json()) as {
    access_token?: string;
    expires_in?: number;
    scope?: string;
  };

  if (!result.access_token) {
    throw new Error("OAuth refresh returned no access token.");
  }

  const refreshed: OAuthCredentials = {
    ...credentials,
    access_token: result.access_token,
    scopes: result.scope ? result.scope.split(" ") : credentials.scopes,
    expiry: new Date(
      Date.now() + (result.expires_in ?? 3600) * 1000,
    ).toISOString(),
  };

  await writeKeyring(refreshed);
  return refreshed;
}

export async function accessToken(): Promise<string> {
  let credentials = await readKeyring();

  if (!credentials.scopes?.includes(REQUIRED_SCOPE)) {
    throw new Error(
      `Missing required OAuth scope: ${REQUIRED_SCOPE}. Run: bun run src/token.ts --login`,
    );
  }

  if (isExpired(credentials)) {
    credentials = await refresh(credentials);
  }

  if (!credentials.access_token) {
    throw new Error("No usable OAuth access token found.");
  }

  return credentials.access_token;
}

export async function quotaProject(): Promise<string> {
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
  const mode = process.argv[2];

  if (mode === "--login") {
    await login();
    return;
  }

  const token = await accessToken();
  const headers: Record<string, string> = {
    Authorization: `Bearer ${token}`,
  };

  const project = await quotaProject();

  if (project) {
    headers["x-goog-user-project"] = project;
  }

  process.stdout.write(JSON.stringify(headers));
}

if (import.meta.main) {
  main().catch((error: unknown) => {
    fail(error instanceof Error ? error.message : String(error));
  });
}

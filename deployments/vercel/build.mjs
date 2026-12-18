// Copyright (c) 2023-present Plane Software, Inc. and contributors
// SPDX-License-Identifier: AGPL-3.0-only
// See the LICENSE file for details.

/**
 * Vercel build for Plane's frontends (Build Output API v3), run from the repository root.
 *
 * One Vercel project serves, on one domain:
 *   /            web app (static SPA)
 *   /god-mode/   admin app (static SPA)
 *   /spaces/     public boards (React Router SSR, Node.js function)
 *   /api/ /auth/ /static/   proxied to the API project (PLANE_API_ORIGIN)
 *
 * Serving everything from one origin keeps Plane's session cookie first-party, exactly like
 * the Caddy proxy of the Docker deployment, so no cookie or CORS changes are needed.
 *
 * Environment:
 *   PLANE_API_ORIGIN   required, https origin of the API project (e.g. https://plane-api.vercel.app)
 *   PLANE_PUBLIC_URL   public origin of this project; defaults to the project's production domain
 *                      (production) or the deployment's own URL (previews)
 *   VITE_LIVE_BASE_URL optional origin of a live collaboration server; without it, pages are
 *                      edited without real-time co-editing (VITE_LIVE_ENABLED=0)
 *   Any other VITE_* variable is passed to the builds unchanged.
 */

import { execSync } from "node:child_process";
import { cpSync, existsSync, mkdirSync, rmSync, writeFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..", "..");
const OUTPUT = path.join(ROOT, ".vercel", "output");

function fail(message) {
  console.error(`\n[plane vercel build] ${message}\n`);
  process.exit(1);
}

function origin(name, value) {
  let url;
  try {
    url = new URL(value);
  } catch {
    fail(`${name} must be an absolute URL, got ${JSON.stringify(value)}`);
  }
  if (url.protocol !== "https:" && url.hostname !== "localhost") fail(`${name} must use https`);
  return url.origin;
}

function run(command, env) {
  console.log(`\n$ ${command}`);
  execSync(command, { cwd: ROOT, stdio: "inherit", env: { ...process.env, ...env } });
}

const apiOrigin = origin("PLANE_API_ORIGIN", process.env.PLANE_API_ORIGIN || fail("PLANE_API_ORIGIN is not set"));
// A production deployment's own URL is behind Vercel's login, so Spaces could not reach the API through it.
const vercelHost =
  (process.env.VERCEL_ENV === "production" && process.env.VERCEL_PROJECT_PRODUCTION_URL) || process.env.VERCEL_URL;
const publicUrl = origin(
  "PLANE_PUBLIC_URL",
  process.env.PLANE_PUBLIC_URL || (vercelHost ? `https://${vercelHost}` : "http://localhost")
);
const liveConfigured = Boolean((process.env.VITE_LIVE_BASE_URL || "").trim());

// Same defaults as the Docker images: every app on one origin under its own path.
const sharedEnv = {
  VITE_API_BASE_URL: "",
  VITE_API_BASE_PATH: "/api",
  VITE_WEB_BASE_URL: process.env.VITE_WEB_BASE_URL ?? "",
  VITE_WEB_BASE_PATH: process.env.VITE_WEB_BASE_PATH ?? "",
  VITE_ADMIN_BASE_URL: process.env.VITE_ADMIN_BASE_URL ?? "",
  VITE_ADMIN_BASE_PATH: "/god-mode",
  VITE_SPACE_BASE_URL: process.env.VITE_SPACE_BASE_URL ?? "",
  VITE_SPACE_BASE_PATH: "/spaces",
  VITE_LIVE_BASE_URL: process.env.VITE_LIVE_BASE_URL ?? "",
  VITE_LIVE_BASE_PATH: process.env.VITE_LIVE_BASE_PATH ?? "/live",
  VITE_LIVE_ENABLED: process.env.VITE_LIVE_ENABLED ?? (liveConfigured ? "1" : "0"),
};

// Web and admin call the API with relative URLs (same origin).
run("pnpm turbo run build --filter=web --filter=admin", sharedEnv);
// Space renders on the server too, where a relative URL cannot be fetched: give it the public origin.
run("pnpm turbo run build --filter=space", { ...sharedEnv, VITE_API_BASE_URL: publicUrl });

// Bundle the Space server build and its dependencies into one Node.js function file.
run(
  `pnpm --filter=space exec vite build --config ${JSON.stringify(path.join(ROOT, "apps/space/vercel/vite.config.mjs"))}`,
  sharedEnv
);

// Assemble the Build Output API directory.
rmSync(OUTPUT, { recursive: true, force: true });
const staticDir = path.join(OUTPUT, "static");
mkdirSync(staticDir, { recursive: true });
cpSync(path.join(ROOT, "apps/web/build/client"), staticDir, { recursive: true });
cpSync(path.join(ROOT, "apps/admin/build/client"), path.join(staticDir, "god-mode"), { recursive: true });
// Space's client assets are requested under /spaces/ (Vite base); its HTML is rendered by the function.
cpSync(path.join(ROOT, "apps/space/build/client"), path.join(staticDir, "spaces"), { recursive: true });
for (const html of ["index.html", "__spa-fallback.html"]) {
  rmSync(path.join(staticDir, "spaces", html), { force: true });
}

const functionDir = path.join(OUTPUT, "functions", "spaces-ssr.func");
mkdirSync(functionDir, { recursive: true });
const bundled = path.join(ROOT, "apps/space/build/vercel-server/index.mjs");
if (!existsSync(bundled)) fail(`missing Space server bundle at ${bundled}`);
cpSync(bundled, path.join(functionDir, "index.mjs"));
writeFileSync(path.join(functionDir, "package.json"), JSON.stringify({ type: "module" }));
writeFileSync(
  path.join(functionDir, ".vc-config.json"),
  JSON.stringify(
    {
      runtime: "nodejs22.x",
      handler: "index.mjs",
      launcherType: "Nodejs",
      shouldAddHelpers: false,
      supportsResponseStreaming: true,
      maxDuration: 30,
    },
    null,
    2
  )
);

const immutable = { "Cache-Control": "public, max-age=31536000, immutable" };
const securityHeaders = {
  "X-Frame-Options": "DENY",
  "X-Content-Type-Options": "nosniff",
  "X-XSS-Protection": "1; mode=block",
};

const config = {
  version: 3,
  routes: [
    // API, authentication and Django static files: the API project.
    { src: "^/((?:api|auth|static)/.*)$", dest: `${apiOrigin}/$1` },
    { src: "^/god-mode$", status: 308, headers: { Location: "/god-mode/" } },
    { src: "^/spaces$", status: 308, headers: { Location: "/spaces/" } },
    { src: "^/(?:god-mode/|spaces/)?assets/.*$", headers: immutable, continue: true },
    // Same headers as the web and admin images' Caddyfiles. Public boards (/spaces) set their
    // own (X-Frame-Options SAMEORIGIN on the home page), as they do behind the Docker proxy.
    { src: "^/(?!spaces(?:/|$)).*$", headers: securityHeaders, continue: true },
    { handle: "filesystem" },
    // A missing hashed asset (tab open across a deploy) is a 404, never an HTML page.
    { src: "^/(?:god-mode/|spaces/)?assets/.*$", status: 404, headers: { "Cache-Control": "no-store" } },
    { src: "^/spaces/.*$", dest: "/spaces-ssr" },
    { src: "^/god-mode/.*$", dest: "/god-mode/index.html", headers: { "Cache-Control": "no-cache" } },
    { src: "^/.*$", dest: "/index.html", headers: { "Cache-Control": "no-cache" } },
  ],
};
writeFileSync(path.join(OUTPUT, "config.json"), JSON.stringify(config, null, 2));

console.log(
  `\n[plane vercel build] output ready: API ${apiOrigin}, public URL ${publicUrl}, live ${sharedEnv.VITE_LIVE_ENABLED}`
);

// Copyright (c) 2023-present Plane Software, Inc. and contributors
// SPDX-License-Identifier: AGPL-3.0-only
// See the LICENSE file for details.

// Bundles apps/space's server build (react-router build) with all its dependencies into a
// single ESM file that runs as a Vercel Node.js function. Run from apps/space after
// `react-router build`; see deployments/vercel/build.mjs.

import { builtinModules } from "node:module";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { defineConfig } from "vite";

const here = path.dirname(fileURLToPath(import.meta.url));
const builtins = new Set(builtinModules);

/**
 * react-router's server build keeps some CommonJS dependencies (use-sync-external-store)
 * calling `require("react")` at runtime, which works only with node_modules next to it.
 * Turn those calls into static imports so the package is bundled into the function too.
 */
function bundleRuntimeRequires() {
  return {
    name: "plane-bundle-runtime-requires",
    transform(code) {
      if (!code.includes("__require(")) return null;
      const names = new Map();
      const out = code.replace(/\b__require\((["'])([^"']+)\1\)/g, (call, _quote, specifier) => {
        if (specifier.startsWith("node:") || builtins.has(specifier) || specifier.startsWith(".")) return call;
        if (!names.has(specifier)) names.set(specifier, `__plane_require_${names.size}`);
        return names.get(specifier);
      });
      if (names.size === 0) return null;
      const imports = [...names].map(([specifier, name]) => `import ${name} from ${JSON.stringify(specifier)};`);
      return { code: `${imports.join("\n")}\n${out}`, map: null };
    },
  };
}

export default defineConfig({
  configFile: false,
  logLevel: "warn",
  plugins: [bundleRuntimeRequires()],
  define: { "process.env.NODE_ENV": JSON.stringify("production") },
  ssr: {
    noExternal: true,
    target: "node",
  },
  build: {
    ssr: path.join(here, "server.mjs"),
    outDir: path.join(here, "..", "build", "vercel-server"),
    emptyOutDir: true,
    target: "node22",
    minify: false,
    rollupOptions: {
      output: { format: "esm", entryFileNames: "index.mjs", inlineDynamicImports: true },
    },
  },
});

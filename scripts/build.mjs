import { appendFile, copyFile } from "node:fs/promises";
import { createRequire } from "node:module";
import { build } from "esbuild";

const require = createRequire(import.meta.url);

await build({
  entryPoints: ["src/worker.js"],
  outfile: "worker.js",
  bundle: true,
  format: "iife",
  globalName: "TimePulseBundle",
  platform: "browser",
  target: "es2022",
  conditions: ["browser", "worker", "import", "default"],
  legalComments: "none",
  minify: true,
  sourcemap: false,
  treeShaking: true,
  logLevel: "info"
});

// Cloudflare's dashboard WebAssembly Resource binding is exposed as a global
// to classic Service Worker syntax. Adapt the bundled module handlers here.
await appendFile("worker.js", `

const __timePulseHandler = TimePulseBundle.default;

function __timePulseEnvironment() {
  return {
    API_ID: typeof API_ID === "undefined" ? undefined : API_ID,
    API_HASH: typeof API_HASH === "undefined" ? undefined : API_HASH,
    TELEGRAM_SESSION: typeof TELEGRAM_SESSION === "undefined" ? undefined : TELEGRAM_SESSION,
    CONTROL_TOKEN: typeof CONTROL_TOKEN === "undefined" ? undefined : CONTROL_TOKEN,
    MTCUTE_WASM: typeof MTCUTE_WASM === "undefined" ? undefined : MTCUTE_WASM
  };
}

addEventListener("fetch", (event) => {
  event.respondWith(__timePulseHandler.fetch(event.request, __timePulseEnvironment()));
});

addEventListener("scheduled", (event) => {
  event.waitUntil(__timePulseHandler.scheduled(event, __timePulseEnvironment()));
});
`);

const wasmPath = require.resolve("@mtcute/wasm/mtcute-simd.wasm");
await copyFile(wasmPath, "mtcute-simd.wasm");

console.log("Built worker.js and mtcute-simd.wasm for Cloudflare Workers.");

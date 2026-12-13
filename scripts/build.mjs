import { appendFile, readFile } from "node:fs/promises";
import { createRequire } from "node:module";
import { build } from "esbuild";

const require = createRequire(import.meta.url);
const wasmPath = require.resolve("@mtcute/wasm/mtcute-simd.wasm");
const wasmBytes = await readFile(wasmPath);
await WebAssembly.compile(wasmBytes);
const wasmBase64 = wasmBytes.toString("base64");

await build({
  entryPoints: ["src/worker.js"],
  outfile: "worker.js",
  bundle: true,
  format: "esm",
  platform: "browser",
  target: "es2022",
  conditions: ["browser", "worker", "import", "default"],
  define: {
    __MTCUTE_WASM_MODULE_PROMISE__: "__timePulseWasmModulePromise"
  },
  legalComments: "none",
  minify: true,
  sourcemap: false,
  treeShaking: true,
  logLevel: "info"
});

await appendFile("worker.js", `

const __timePulseWasmModulePromise = WebAssembly.compile(
  Uint8Array.from(atob("${wasmBase64}"), (char) => char.charCodeAt(0))
);
`);

const output = await readFile("worker.js", "utf8");
if (!output.includes("__timePulseWasmModulePromise") || !output.includes("WebAssembly.compile")) {
  throw new Error("Generated Worker is missing its embedded WASM loader.");
}
if (output.includes("env.MTCUTE_WASM") || output.includes("file:///bundle/mtcute-simd.wasm")) {
  throw new Error("Generated Worker still depends on an external WASM resource.");
}
if (output.includes("from\"@mtcute/")) {
  throw new Error("Generated Worker still contains an external JavaScript import.");
}

console.log(`Built self-contained worker.js (${Buffer.byteLength(output)} bytes; embedded WASM ${wasmBytes.length} bytes).`);

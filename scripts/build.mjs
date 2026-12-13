import { readFile } from "node:fs/promises";
import { createRequire } from "node:module";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";
import { build } from "esbuild";

const require = createRequire(import.meta.url);
const wasmPath = require.resolve("@mtcute/wasm/mtcute-simd.wasm");
const wasmBytes = await readFile(wasmPath);
await WebAssembly.compile(wasmBytes);

const wasmBase64 = wasmBytes.toString("base64");
const inlineWasmPlugin = {
  name: "timepulse-inline-mtcute-wasm",
  setup(buildApi) {
    buildApi.onResolve({ filter: /^timepulse:mtcute-wasm$/ }, () => ({
      path: "mtcute-wasm",
      namespace: "timepulse-inline"
    }));

    buildApi.onLoad({ filter: /.*/, namespace: "timepulse-inline" }, () => ({
      contents: [
        `const wasmBytes = Uint8Array.from(atob("${wasmBase64}"), (char) => char.charCodeAt(0));`,
        "export const mtcuteWasmModulePromise = WebAssembly.compile(wasmBytes);"
      ].join("\n"),
      loader: "js"
    }));
  }
};

const result = await build({
  entryPoints: ["src/worker.js"],
  outfile: "worker.js",
  bundle: true,
  format: "esm",
  platform: "browser",
  target: "es2022",
  conditions: ["browser", "worker", "import", "default"],
  legalComments: "none",
  minify: true,
  sourcemap: false,
  treeShaking: true,
  metafile: true,
  plugins: [inlineWasmPlugin],
  logLevel: "info"
});

const outputPath = resolve("worker.js");
const output = await readFile(outputPath, "utf8");
const workerOutput = Object.entries(result.metafile.outputs)
  .find(([path]) => resolve(path) === outputPath)?.[1];

if (!workerOutput) {
  throw new Error("esbuild did not report the generated worker.js output.");
}
if (!output.includes(wasmBase64)) {
  throw new Error("Generated Worker does not contain the exact mtcute WASM payload.");
}
if (workerOutput.imports.some((item) => item.external)) {
  throw new Error("Generated Worker still contains external imports.");
}
if (output.includes("timepulse:mtcute-wasm") ||
    output.includes("__MTCUTE_WASM_MODULE_PROMISE__")) {
  throw new Error("Generated Worker contains an unresolved WASM injection marker.");
}

await verifyEmbeddedWasmRuntime(outputPath);

console.log(
  `Built and runtime-verified self-contained worker.js (${Buffer.byteLength(output)} bytes; embedded WASM ${wasmBytes.length} bytes).`
);

async function verifyEmbeddedWasmRuntime(workerPath) {
  const originalFetch = globalThis.fetch;
  globalThis.fetch = async (input) => {
    const target = input instanceof Request
      ? input.url
      : input instanceof URL
        ? input.href
        : String(input);
    throw new Error(`Unexpected fetch during WASM self-test: ${target}`);
  };

  try {
    const { default: worker } = await import(
      `${pathToFileURL(workerPath).href}?timepulse-wasm-self-test`
    );

    let observedError;
    try {
      await worker.scheduled({}, {
        API_ID: "123456",
        API_HASH: "0123456789abcdef0123456789abcdef",
        TELEGRAM_SESSION: "AAAA"
      });
    } catch (error) {
      observedError = error;
    }

    const message = String(observedError?.message ?? "");
    if (!message.includes("Invalid session string (version = 0)")) {
      throw new Error(
        "Embedded WASM runtime self-test failed. Expected mtcute to initialize " +
        "the injected module and then reject the deliberately invalid session. " +
        `Observed: ${message || "no error"}`,
        { cause: observedError }
      );
    }
  } finally {
    globalThis.fetch = originalFetch;
  }
}

import { build } from "esbuild";

await build({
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
  logLevel: "info"
});

console.log("Built worker.js (single-file ES module).");

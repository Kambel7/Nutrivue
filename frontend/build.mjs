// Build script: bundles the React + TypeScript app with esbuild.
//   npm run build  -> production files in dist/
//   npm run dev    -> local server on http://localhost:5173 with live rebuild
import * as esbuild from "esbuild";
import { cp, mkdir, readFile, rm, writeFile } from "node:fs/promises";
import path from "node:path";

const dev = process.argv.includes("--dev");
const apiUrl = (process.env.API_URL ?? (dev ? "http://localhost:8000" : "")).replace(/\/$/, "");
const appName = process.env.APP_NAME || "Journal alimentaire IA";
const shortName = process.env.APP_SHORT_NAME || "Journal IA";

const options = {
  entryPoints: ["src/main.tsx"],
  bundle: true,
  outdir: "dist/assets",
  entryNames: dev ? "[name]" : "[name]-[hash]",
  minify: !dev,
  sourcemap: dev,
  target: ["es2020"],
  jsx: "automatic",
  metafile: true,
  logLevel: "info",
  define: {
    "process.env.API_URL": JSON.stringify(apiUrl),
    "process.env.APP_NAME": JSON.stringify(appName),
    "process.env.NODE_ENV": JSON.stringify(dev ? "development" : "production"),
  },
};

// Web app manifest: lets phones install the app on the home screen (Android and iOS).
async function writeManifest() {
  const manifest = {
    name: appName,
    short_name: shortName,
    description: "Photographiez un repas, estimez ses calories et tenez votre journal alimentaire.",
    lang: "fr-CA",
    start_url: "/",
    scope: "/",
    display: "standalone",
    orientation: "portrait",
    background_color: "#f3f5f1",
    theme_color: "#1f7a4d",
    icons: [
      { src: "/icons/icon-192.png", sizes: "192x192", type: "image/png", purpose: "any" },
      { src: "/icons/icon-512.png", sizes: "512x512", type: "image/png", purpose: "any" },
      { src: "/icons/icon-maskable-512.png", sizes: "512x512", type: "image/png", purpose: "maskable" },
    ],
  };
  await writeFile("dist/manifest.json", JSON.stringify(manifest, null, 2));
}

async function writeHtml(metafile) {
  const outputs = Object.keys(metafile?.outputs ?? {});
  const js = outputs.find((file) => file.endsWith(".js")) ?? "dist/assets/main.js";
  const css = outputs.find((file) => file.endsWith(".css")) ?? "dist/assets/main.css";
  const template = await readFile("index.html", "utf8");
  const html = template
    .replaceAll("%APP_NAME%", appName)
    .replaceAll("%APP_SHORT_NAME%", shortName)
    .replace("%SCRIPT%", "/" + path.relative("dist", js).split(path.sep).join("/"))
    .replace("%STYLE%", "/" + path.relative("dist", css).split(path.sep).join("/"));
  await writeFile("dist/index.html", html);
}

await rm("dist", { recursive: true, force: true });
await mkdir("dist/assets", { recursive: true });
await cp("public", "dist", { recursive: true }); // icons and service worker
await writeManifest();

if (dev) {
  const context = await esbuild.context(options);
  await context.watch();
  await writeHtml(null);
  const { port } = await context.serve({ servedir: "dist", port: 5173 });
  console.log(`\n  App: http://localhost:${port}\n  API: ${apiUrl}\n`);
} else {
  const result = await esbuild.build(options);
  await writeHtml(result.metafile);
  console.log(`Built for API ${apiUrl || "(same origin)"}`);
}

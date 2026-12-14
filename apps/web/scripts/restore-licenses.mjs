// Next.js's standalone output keeps only the files the server traces, which drops the
// license files of every package it copies. This copies them back from the full install,
// so each package in the image carries its own license text.
//
// Usage: node restore-licenses.mjs <install root> <standalone root>
// Both roots share one layout (the standalone root mirrors outputFileTracingRoot).
import { copyFileSync, existsSync, readdirSync } from "node:fs";
import path from "node:path";

const LICENSE_FILE = /^(licen[cs]e|notice|copying)(\.[a-z]+)?$/i;

function* packagesIn(nodeModules) {
  for (const entry of readdirSync(nodeModules, { withFileTypes: true })) {
    if (!entry.isDirectory() || entry.name.startsWith(".")) continue;
    const directory = path.join(nodeModules, entry.name);
    if (entry.name.startsWith("@")) {
      yield* packagesIn(directory);
    } else if (existsSync(path.join(directory, "package.json"))) {
      yield directory;
      const nested = path.join(directory, "node_modules");
      if (existsSync(nested)) yield* packagesIn(nested);
    }
  }
}

const [installRoot, standaloneRoot] = process.argv.slice(2);
if (!installRoot || !standaloneRoot) {
  console.error("usage: node restore-licenses.mjs <install root> <standalone root>");
  process.exit(2);
}

const roots = ["node_modules", "apps/web/node_modules"]
  .map((relative) => path.join(standaloneRoot, relative))
  .filter((directory) => existsSync(directory));
let restored = 0;
const withoutLicense = [];
for (const root of roots) {
  for (const target of packagesIn(root)) {
    const source = path.join(installRoot, path.relative(standaloneRoot, target));
    if (!existsSync(source)) {
      console.error(`${target} has no counterpart in ${installRoot}`);
      process.exit(1);
    }
    const files = readdirSync(source).filter((name) => LICENSE_FILE.test(name));
    for (const name of files) {
      if (!existsSync(path.join(target, name))) {
        copyFileSync(path.join(source, name), path.join(target, name));
        restored += 1;
      }
    }
    if (files.length === 0) withoutLicense.push(path.relative(standaloneRoot, target));
  }
}
console.log(`restored ${restored} license file(s)`);
if (withoutLicense.length > 0) {
  console.log(`published without a license file: ${withoutLicense.join(", ")}`);
}

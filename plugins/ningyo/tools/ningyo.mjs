// Called from the entry point of the tools (bin/ningyo). Checks the version of Node.js, then runs the commands (cli.ts).
// An old Node.js cannot read TypeScript, and its error does not explain why in plain words. So only this file is written in JavaScript.
// 22.18 is the first 22.x version that runs TypeScript directly. vitest does not support 23.x.
const [major, minor] = process.versions.node.split(".").map(Number);
if (major < 22 || (major === 22 && minor < 18) || major === 23) {
  console.error(`✗ Node.js ${process.versions.node} does not work. Install 22.18 or a later 22.x version, or 24 or later: https://nodejs.org/
In Claude Code, /ningyo:project-setup guides you from checking to installing.`);
  process.exit(1);
}
import("./cli.ts");

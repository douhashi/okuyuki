// Checks the types of the project's TypeScript (the character tests and the custom motions). When the tools are outside the project, their location differs on each machine, so this writes a config with the location of the tools to .tmp/ and passes it to tsc.
// Usage: ningyo run tools/typecheck.ts (called by `ningyo typecheck` in a project)
import { spawnSync } from "node:child_process";
import { mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { PROJECT, ROOT } from "./places.ts";

const modules = join(PROJECT, "node_modules");
const config = join(PROJECT, ".tmp/tsconfig.json");
mkdirSync(join(PROJECT, ".tmp"), { recursive: true });
writeFileSync(
  config,
  JSON.stringify({
    extends: "../tsconfig.json",
    compilerOptions: {
      paths: {
        "@ningyo/*": [join(ROOT, "tools/*")],
        // Types of libraries that cannot be seen from the tools folder. Look in the types-only packages first
        "three/addons/*": [join(modules, "@types/three/examples/jsm/*")],
        "*": [join(modules, "@types/*"), join(modules, "*")],
      },
    },
  }),
);
const { status, error } = spawnSync(
  process.execPath,
  [join(modules, "typescript/bin/tsc"), "-p", config],
  { cwd: PROJECT, stdio: "inherit" },
);
if (error) throw error;
process.exitCode = status ?? 1;

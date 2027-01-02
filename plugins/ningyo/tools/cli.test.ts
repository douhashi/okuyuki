// Checks that the commands (bin/ningyo) stop in an environment where something is missing, and show what is missing and how to get it. init.test.ts and template.test.ts check that they work in a complete environment.
import {
  mkdirSync,
  mkdtempSync,
  readFileSync,
  rmSync,
  symlinkSync,
  writeFileSync,
} from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { pathToFileURL } from "node:url";
import { afterAll, describe, expect, test } from "vitest";
import { outside, path, TOOLS } from "./outside.ts";
import { PROJECT } from "./places.ts";

const tools = outside();
const at = mkdtempSync(join(tmpdir(), "ningyo cli-"));
afterAll(() => {
  tools.remove();
  rmSync(at, { recursive: true });
});
const write = (to: string, text: string) => {
  mkdirSync(dirname(join(at, to)), { recursive: true });
  writeFileSync(join(at, to), text);
  return join(at, to);
};
const only = (name: string, names: readonly string[]) =>
  path(join(at, name), names);
const without = (name: string) =>
  only(
    `no-${name}`,
    TOOLS.filter((k) => k !== name),
  );

/** A project after the initialization and npm ci. It uses the libraries of this repository. */
const ready = join(at, "ready");
write("ready/characters/.gitkeep", "");
write(
  "ready/package.json",
  readFileSync(join(tools.at, "tools/sculpt/project/package.json"), "utf8"),
);
symlinkSync(join(PROJECT, "node_modules"), join(ready, "node_modules"));
/** The same, before the libraries are installed. */
const bare = join(at, "bare");
write("bare/characters/.gitkeep", "");
write("bare/package.json", readFileSync(join(ready, "package.json"), "utf8"));

/** Code to run before node starts. */
const before = (name: string, code: string) =>
  `--import=${pathToFileURL(write(`${name}.mjs`, code)).href}`;
const node = (version: string) =>
  before(
    `node-${version}`,
    `const versions = { ...process.versions, node: "${version}" };
Object.defineProperty(process, "versions", { value: versions });`,
  );
const chromeless = before(
  "chromeless",
  `import fs from "node:fs";
import { syncBuiltinESMExports } from "node:module";
const real = fs.existsSync;
fs.existsSync = (path) => !/chrome/i.test(path) && real(path);
syncBuiltinESMExports();`,
);

/** Check that it stopped, and return the output. Wherever it stops, it points to the skill that guides you through the fix. */
async function stopped(args: string[], options: NodeJS.ProcessEnv) {
  const { code, out } = await tools.run(args, options);
  expect(code, out).toBe(1);
  expect(out).toContain("/ningyo:project-setup");
  expect(out).not.toMatch(/^\s+at /m);
  return out;
}

describe("stops and shows what is missing and how to install it", () => {
  test("Node.js is missing", async () => {
    const out = await stopped(["model:status", "mina"], {
      PATH: only("sh-only", ["sh"]),
    });
    expect(out).toContain("Node.js was not found");
    expect(out).toContain("https://nodejs.org/");
    for (const name of ["git", "uv"])
      expect(out).toContain(`${name} was not found either`);
  });

  test.each(["18.20.8", "22.17.1", "23.11.1"])(
    "Node.js %s is too old",
    async (version) => {
      const out = await stopped(["doctor"], { NODE_OPTIONS: node(version) });
      expect(out).toContain(`Node.js ${version} does not work`);
      expect(out).toContain("https://nodejs.org/");
    },
  );

  test.each(["22.18.0", "24.0.0", "26.0.0"])(
    "Node.js %s is accepted",
    async (version) => {
      const { code, out } = await tools.run(["root"], {
        NODE_OPTIONS: node(version),
      });
      expect(code, out).toBe(0);
      expect(out).toBe(`${tools.at}\n`);
    },
  );

  test("uv is missing", async () => {
    const PATH = without("uv");
    for (const args of [["init"], ["model:build", "mina"]]) {
      const out = await stopped(args, { cwd: ready, PATH });
      expect(out).toContain("✗ uv: not found");
      expect(out).toContain("https://docs.astral.sh/uv/");
    }
  });

  test("the folder is not a project", async () => {
    const out = await stopped(["model:status", "mina"], { cwd: at });
    expect(out).toContain("ningyo init");
  });

  test("the libraries are not installed, or have a different version", async () => {
    const out = await stopped(["motions:build"], { cwd: bare });
    expect(out).toContain("npm ci");
    expect(out).toContain("three");
    const old = join(at, "old");
    write(
      "old/package.json",
      readFileSync(join(ready, "package.json"), "utf8").replace(
        /("three": ")[^"]+/,
        "$10.1.0",
      ),
    );
    write("old/characters/.gitkeep", "");
    symlinkSync(join(PROJECT, "node_modules"), join(old, "node_modules"));
    expect(await stopped(["check"], { cwd: old })).toMatch(
      /a different version: three\n/,
    );
  });

  test("package.json does not have a library that the tools import", async () => {
    write("empty/package.json", "{}");
    write("empty/characters/.gitkeep", "");
    const out = await stopped(["check"], { cwd: join(at, "empty") });
    expect(out).toContain("package.json does not have @pixiv/three-vrm");
  });

  test("without Chrome, only capturing stops", async () => {
    const env = { cwd: ready, NODE_OPTIONS: chromeless };
    for (const args of [
      ["model:look", "mina"],
      ["run", "tools/shoot.ts", ".tmp/a", "motion="],
    ]) {
      const out = await stopped(args, env);
      expect(out).toContain("✗ Google Chrome: not found");
      expect(out).toContain("https://www.google.com/chrome/");
    }
    const { code, out } = await tools.run(["doctor"], env);
    expect(code, out).toBe(0);
    expect(out).toContain(
      "△ Google Chrome: not found (needed only for capturing",
    );
  });
});

describe("doctor", () => {
  test("shows everything that is missing at once", async () => {
    const { code, out } = await tools.run(["doctor"], {
      cwd: bare,
      PATH: only("few", ["sh", "node"]),
    });
    expect(code).toBe(1);
    for (const name of ["git", "npm", "uv", "libraries"])
      expect(out).toMatch(
        new RegExp(`^✗ ${name}: .+\\n  How to fix: .+$`, "m"),
      );
  });

  test("does not count a command that does not run as present", async () => {
    const PATH = only("broken", ["sh", "node", "npm", "git", "env"]);
    writeFileSync(
      join(PATH, "uv"),
      "#!/bin/sh\necho no version >&2\nexit 1\n",
      {
        mode: 0o755,
      },
    );
    const { code, out } = await tools.run(["doctor"], { cwd: ready, PATH });
    expect(code).toBe(1);
    expect(out).toContain("✗ uv: does not run (no version)");
  });

  test("passes when everything is there", async () => {
    const { code, out } = await tools.run(["doctor"], { cwd: ready });
    expect(code, out).toBe(0);
    expect(out).not.toContain("✗");
  });
});

describe("how commands are received", () => {
  test("also runs from a symbolic link", async () => {
    symlinkSync(join(tools.at, "bin/ningyo"), join(at, "link"));
    const { code, out } = await tools.exec(join(at, "link"), ["root"]);
    expect(code, out).toBe(0);
    expect(out).toBe(`${tools.at}\n`);
  });

  test.each([
    [["none"], "there is no command none"],
    [["constructor"], "there is no command constructor"],
    [["model:build"], "Usage: ningyo model:build <name>"],
    [["model:build", "a", "b"], "Usage: ningyo model:build <name>"],
    [["model:build", "nobody"], "characters/nobody/ does not exist"],
    [["model:build", "a", "--fresh", "b"], "Usage: ningyo model:build <name>"],
    [
      ["run", "tools/none.py"],
      "the script to run does not exist: tools/none.py",
    ],
  ])("%j stops and shows how to fix it", async (args, said) => {
    const { code, out } = await tools.run(args, { cwd: ready });
    expect(code).toBe(1);
    expect(out).toContain(said);
  });

  test("model:build --fresh gives each build its own number, and without it there is none", async () => {
    write("ready/characters/mina/build/build.py", "");
    const PATH = without("uv-real");
    rmSync(join(PATH, "uv"));
    writeFileSync(
      join(PATH, "uv"),
      '#!/bin/sh\necho "number=$NINGYO_FRESH; $*"\n',
      { mode: 0o755 },
    );
    const builds = [["--fresh"], ["--fresh"], []].map(async (more) => {
      const { code, out } = await tools.run(["model:build", "mina", ...more], {
        cwd: ready,
        PATH,
        NINGYO_FRESH: "left over",
      });
      expect(code, out).toBe(0);
      expect(out).toMatch(/; run .+build\.py .+mina\.vrm$/m);
      return out.match(/number=(.*);/)?.[1];
    });
    const numbers = await Promise.all(builds);
    expect(numbers[0]).toMatch(/^[\w-]{30,}$/);
    expect(numbers[1]).toMatch(/^[\w-]{30,}$/);
    expect(numbers[1]).not.toBe(numbers[0]);
    expect(numbers[2]).toBe("");
  });

  test("the list has the commands and their arguments", async () => {
    const { code, out } = await tools.run([]);
    expect(code, out).toBe(0);
    expect(out).toContain("ningyo model:pass <name> <step>");
  });
});

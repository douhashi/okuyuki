// The list of commands of the tools, and what they do. Called through bin/ningyo and ningyo.mjs.
// Usage: ningyo <command> [args...] (run ningyo help for the list)
// The location of the tools and the way to resolve the libraries they import (resolve.ts) are put into environment variables here and passed to everything that is called. The user does not set them.
import { type ChildProcess, spawn } from "node:child_process";
import { randomUUID } from "node:crypto";
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { doctor, lacks, type NeedName } from "./needs.ts";
import { PROJECT, ROOT } from "./places.ts";

const hook = `--import=${pathToFileURL(join(ROOT, "tools/resolve.ts")).href}`;
const own = process.env.NODE_OPTIONS ?? "";
const ENV = {
  ...process.env,
  NINGYO_ROOT: ROOT,
  NINGYO_PROJECT: PROJECT,
  NODE_OPTIONS: own.includes(hook) ? own : `${own} ${hook}`.trim(),
  // So that Python does not write __pycache__ into the tools folder when it imports the tools as modules
  PYTHONDONTWRITEBYTECODE: "1",
};

const running = new Set<ChildProcess>();
for (const signal of ["SIGINT", "SIGTERM", "SIGHUP"] as const)
  process.on(signal, () => {
    for (const child of running) child.kill(signal);
  });

interface Options {
  cwd?: string;
  env?: NodeJS.ProcessEnv;
  /** When running side by side, print everything at the end so that the outputs do not mix. If a file name is passed, also save the output there. */
  later?: true | string;
}
/** Run a command and return whether it succeeded. */
function run(
  command: string,
  args: string[],
  { cwd = PROJECT, env, later }: Options = {},
): Promise<boolean> {
  return new Promise((done, fail) => {
    const child = spawn(command, args, {
      cwd,
      env: { ...ENV, ...env },
      stdio: later ? ["ignore", "pipe", "pipe"] : "inherit",
    });
    running.add(child);
    const said: Buffer[] = [];
    child.stdout?.on("data", (data) => said.push(data));
    child.stderr?.on("data", (data) => said.push(data));
    child.on("error", fail);
    child.on("close", (code) => {
      running.delete(child);
      const all = Buffer.concat(said);
      if (typeof later === "string") writeFileSync(later, all);
      process.stdout.write(all);
      done(code === 0);
    });
  });
}
/** Run a tool or a script of the project. */
const script = (path: string, args: string[], options?: Options) =>
  path.endsWith(".py")
    ? run("uv", ["run", path, ...args], options)
    : run(process.execPath, [path, ...args], options);
const tool = (path: string, args: string[], options?: Options) =>
  script(join(ROOT, "tools", path), args, options);
/** A command in the project's node_modules. */
function library(name: string, args: string[], options?: Options) {
  const at = join(PROJECT, "node_modules", name);
  const { bin } = JSON.parse(readFileSync(join(at, "package.json"), "utf8"));
  return script(join(at, bin[name]), args, options);
}
const step = (what: string, args: string[]) =>
  tool("sculpt/step.py", [what, ...args]);
/** Run things that do not wait for each other side by side, and wait until all of them finish. Even if one fails, the values of the others can still be seen. */
const all = async (...jobs: Promise<boolean>[]) =>
  (await Promise.all(jobs)).every(Boolean);

const typecheck = (options?: Options) => tool("typecheck.ts", [], options);
// .tmp/ may contain copies of the repository, made for comparison
const test = (args: string[]) =>
  library("vitest", ["run", "--exclude", ".tmp/**", ...args]);

interface Command {
  /** The arguments. <> is required, [] is optional, and ... can be repeated. */
  args: string[];
  about: string;
  needs: NeedName[];
  run: (...args: string[]) => Promise<boolean> | boolean;
}
const NAME = "<name>";
const STEP = "<step>";

const COMMANDS: Record<string, Command> = {
  doctor: {
    args: [],
    about:
      "check that everything needed is there, and show how to install what is missing",
    needs: [],
    run: () => !doctor(),
  },
  init: {
    args: [],
    about:
      "make the current folder a project. Files that already exist are not changed",
    needs: ["uv"],
    run: () => tool("sculpt/init.py", []),
  },
  viewer: {
    args: [],
    about:
      "open the viewer to check models and motions (http://127.0.0.1:5181/)",
    needs: ["project", "libraries"],
    run: () =>
      library("vite", [
        "--configLoader",
        "native",
        "--config",
        join(ROOT, "viewer/vite.config.ts"),
      ]),
  },
  "model:start": {
    args: [NAME, "<display name>"],
    about:
      "start a new character from the neutral template. You can export a VRM even without design sheets",
    needs: ["project", "uv"],
    run: (name, title) => tool("sculpt/start.py", [name, title]),
  },
  "model:reference": {
    args: [NAME],
    about:
      "make the character references (body, head, expressions, hand) from the shared references and the design sheets, write them to reference/, and measure the result",
    needs: ["project", "uv"],
    run: async (name) => {
      const { at, out } = places(name);
      mkdirSync(join(at, "reference"), { recursive: true });
      const art = join(at, "build/art.json");
      const bones = join(at, "build/skeleton.py");
      const [body, head, hand] = ["body", "head", "hand"].map((k) =>
        join(at, `reference/${k}.npz`),
      );
      const common = (k: string) => join(ROOT, `reference/vroid/${k}.glb`);
      // Output the images to check even if a value is outside its limit
      const passed = [
        await all(
          tool("sculpt/fit.py", [art, bones, body], {
            later: join(out, "fit-body.txt"),
          }),
          tool("sculpt/face_fit.py", [art, common("head"), head]),
        ),
      ];
      if (existsSync(art) && "hand" in JSON.parse(readFileSync(art, "utf8")))
        passed.push(
          await tool("sculpt/hand_fit.py", [
            ...[art, bones, common("hand"), hand],
            join(out, "fit-hand.png"),
          ]),
        );
      passed.push(
        await tool("sculpt/reference_view.py", [
          ...[art, body, head],
          join(out, "fit.png"),
        ]),
      );
      return passed.every(Boolean);
    },
  },
  "model:build": {
    args: [NAME, "[--fresh]"],
    about:
      "build the character's VRM in code. The parts that did not change since the last build are reused. With --fresh, everything is rebuilt",
    needs: ["project", "uv"],
    run: (name, fresh) => {
      if (fresh && fresh !== "--fresh")
        return stop(`Usage: ningyo model:build ${NAME} [--fresh]`);
      const { at, vrm } = places(name);
      mkdirSync(join(at, "dist"), { recursive: true });
      // The number of this build. What the same build already made may be used (reuse.py)
      const env = { NINGYO_FRESH: fresh && randomUUID() };
      return script(join(at, "build/build.py"), [vrm], { env });
    },
  },
  "model:check": {
    args: [NAME, "[area...]"],
    about:
      "compare the VRM with the references and the design sheets from many directions and measure the differences. An area is body, head, expressions or the name of a body part",
    needs: ["project", "uv"],
    run: (name, ...parts) => {
      const { at, out, vrm } = places(name);
      const art = join(at, "build/art.json");
      return all(
        tool(
          "sculpt/quality.py",
          [vrm, art, join(out, "art.json"), join(out, "art.png")],
          { later: join(out, "art.txt") },
        ),
        tool("sculpt/compare.py", [
          ...[
            vrm,
            join(at, "reference/body.npz"),
            join(at, "reference/head.npz"),
          ],
          ...[art, join(out, "reference.json"), join(out, "reference.png")],
          ...parts,
        ]),
      );
    },
  },
  "model:ready": {
    args: [NAME, STEP],
    about:
      "check that the materials, the references and the earlier steps are ready before starting a step",
    needs: ["project", "uv"],
    run: (...args) => step("ready", args),
  },
  "model:pass": {
    args: [NAME, STEP],
    about:
      "run the checks of a step, and if they pass, record it in characters/<name>/progress.json",
    needs: ["project", "uv", "libraries"],
    run: (...args) => step("pass", args),
  },
  "model:pass-all": {
    args: [NAME],
    about:
      "pass every step in order with one rebuilt VRM, and stop at the first one that fails. Checks whose inputs have not changed are not run again",
    needs: ["project", "uv", "libraries"],
    run: (name) => step("pass-all", [name]),
  },
  "model:judge": {
    args: [NAME, "<approve|revise|waive>", "<note>"],
    about:
      "record the verdict of looking at the VRM from many directions, after it passed the final checks. Use waive (approve as an exception) only when the person who ordered the model decided so",
    needs: ["project", "uv"],
    run: (...args) => step("judge", args),
  },
  "model:look": {
    args: [NAME],
    about:
      "capture the body, the face and all expressions from many directions, and arrange them in 3 images in .tmp/<name>-look/",
    needs: ["project", "uv", "libraries", "chrome"],
    run: (name) =>
      tool("shoot-around.ts", [join(PROJECT, `.tmp/${name}-look`), name], {
        env: { SIZE: "700x800" },
      }),
  },
  "model:status": {
    args: [NAME],
    about:
      "list each step as passed, needs re-check or not done. Once final has passed, also list the steps that were checked with an older VRM",
    needs: ["project", "uv"],
    run: (...args) => step("status", args),
  },
  "model:recheck": {
    args: [NAME],
    about:
      "rebuild the VRM after the tools version changed. If the shape is the same as in the record, only record the version",
    needs: ["project", "uv"],
    run: (...args) => step("recheck", args),
  },
  "motions:build": {
    args: [],
    about:
      "write the shared motions and the custom motions to motions/, and print the measured values",
    needs: ["project", "libraries"],
    run: () => tool("motion/build.ts", ["motions"]),
  },
  test: {
    args: ["[vitest args...]"],
    about:
      "run the automated tests. The checks of models and motions run only where the actual files exist",
    needs: ["project", "libraries"],
    run: (...args) => test(args),
  },
  typecheck: {
    args: [],
    about: "check the TypeScript types",
    needs: ["project", "libraries"],
    run: () => typecheck(),
  },
  check: {
    args: [],
    about: "run the full check (type check and automated tests)",
    needs: ["project", "libraries"],
    run: () => all(typecheck({ later: true }), test([])),
  },
  run: {
    args: ["<script>", "[args...]"],
    about:
      "run a tool of the tool list (docs/tools.md) by its name tools/…. Any other path runs as a script of the project, in the same environment",
    needs: [],
    run: (path, ...args) => {
      const at = path.startsWith("tools/") ? join(ROOT, path) : path;
      if (!/\.(?:py|ts|mjs|js)$/.test(path) || !existsSync(at))
        return stop(`the script to run does not exist: ${path}`);
      const needs: NeedName[] = path.endsWith(".py")
        ? ["uv"]
        : ["project", "libraries"];
      if (/^tools\/shoot[\w-]*\.ts$/.test(path)) needs.push("chrome");
      return !lacks(needs) && script(at, args, { cwd: process.cwd() });
    },
  },
  root: {
    args: [],
    about:
      "print the location of the folder that contains the tools and the shared references",
    needs: [],
    run: () => {
      console.log(ROOT);
      return true;
    },
  },
};

/** The reason why it cannot continue. */
class Stop extends Error {}

/** The locations of a character. The folder for the check results is created here. */
function places(name: string) {
  const at = join(PROJECT, "characters", name);
  if (!existsSync(at))
    throw new Stop(
      `characters/${name}/ does not exist. Start it with \`ningyo model:start ${name} <display name>\``,
    );
  const out = join(PROJECT, `.tmp/${name}-check`);
  mkdirSync(out, { recursive: true });
  return { at, out, vrm: join(at, `dist/${name}.vrm`) };
}

function stop(why: string) {
  console.error(`✗ ${why}`);
  return false;
}

function help() {
  const lines = Object.entries(COMMANDS).map(
    ([name, { args, about }]) =>
      `  ${["ningyo", name, ...args].join(" ")}\n      ${about}`,
  );
  const version = readFileSync(join(ROOT, "tools/version.txt"), "utf8").trim();
  console.log(`ningyo ${version}\n\n${lines.join("\n")}`);
  return true;
}

async function main([name = "help", ...args]: string[]) {
  if (["help", "--help", "-h"].includes(name)) return help();
  if (!Object.hasOwn(COMMANDS, name))
    return stop(
      `there is no command ${name}. Run \`ningyo help\` to see the list`,
    );
  const command = COMMANDS[name];
  const least = command.args.filter((arg) => arg.startsWith("<")).length;
  const many = command.args.some((arg) => arg.includes("..."));
  if (args.length < least || (!many && args.length > command.args.length))
    return stop(`Usage: ${["ningyo", name, ...command.args].join(" ")}`);
  if (lacks(command.needs)) return false;
  try {
    return await command.run(...args);
  } catch (error) {
    if (error instanceof Stop) return stop(error.message);
    throw error;
  }
}

process.exitCode = (await main(process.argv.slice(2))) ? 0 : 1;

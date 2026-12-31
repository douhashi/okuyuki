// Checks what the commands need (tools, libraries, a project), and shows what is missing and how to install it. Before this, bin/ningyo checks that Node.js exists, and ningyo.mjs checks its version.
import { spawnSync } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { PROJECT, ROOT } from "./places.ts";

export interface Need {
  name: string;
  /** What was found if everything is there. If something is missing, lost has the reason. */
  look: () => { found: string } | { lost: string };
  /** How to install it. */
  how: string;
  /** For something that is not required to continue: when it is needed. */
  only?: string;
}

/** Check a command by asking for its version. This also finds an empty command left by a version manager. */
function command(name: string): Need["look"] {
  return () => {
    const { error, status, stdout, stderr } = spawnSync(name, ["--version"], {
      encoding: "utf8",
    });
    if (error) return { lost: "not found" };
    if (status)
      return { lost: `does not run (${stderr.trim().split("\n")[0]})` };
    return { found: stdout.trim().split("\n")[0] };
  };
}

/** Where the capture tools look for Chrome (channel: "chrome" of playwright-core). */
const CHROME: Partial<Record<NodeJS.Platform, string[]>> = {
  linux: ["/opt/google/chrome/chrome"],
  darwin: ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"],
  win32: ["LOCALAPPDATA", "PROGRAMFILES", "PROGRAMFILES(X86)"].map((k) =>
    join(process.env[k] ?? "", "Google/Chrome/Application/chrome.exe"),
  ),
};

const read = (path: string) => JSON.parse(readFileSync(path, "utf8"));
interface Package {
  dependencies?: Record<string, string>;
  devDependencies?: Record<string, string>;
  version?: string;
}
const wanted = ({ dependencies, devDependencies }: Package) => ({
  ...dependencies,
  ...devDependencies,
});

/** Whether the libraries the tools import are in node_modules, as written in the project's package.json. It does not matter what installed them. */
function libraries(): ReturnType<Need["look"]> {
  const names = Object.keys(
    wanted(read(join(ROOT, "tools/sculpt/project/package.json"))),
  );
  const mine = wanted(read(join(PROJECT, "package.json")));
  const lost = names.filter((name) => !mine[name]);
  if (lost.length)
    return {
      lost: `package.json does not have ${lost.join(", ")}. Copy the versions from ${join(ROOT, "tools/sculpt/project/package.json")}`,
    };
  const stale = names.filter((name) => {
    const at = join(PROJECT, "node_modules", name, "package.json");
    if (!existsSync(at)) return true;
    // If a range is written, an installed library counts as enough
    return /^\d/.test(mine[name]) && read(at).version !== mine[name];
  });
  return stale.length
    ? { lost: `not installed, or a different version: ${stale.join(", ")}` }
    : { found: `libraries: ${names.length}` };
}

export const NEEDS = {
  git: {
    name: "git",
    look: command("git"),
    how: "https://git-scm.com/downloads",
  },
  npm: {
    name: "npm",
    look: command("npm"),
    how: "It comes with Node.js. If you installed Node.js with an OS package, npm may be a separate package",
  },
  uv: {
    name: "uv",
    look: command("uv"),
    how: "https://docs.astral.sh/uv/getting-started/installation/ (you do not need to install Python, because uv downloads a matching version)",
  },
  chrome: {
    name: "Google Chrome",
    look: () => {
      const at = CHROME[process.platform]?.find((path) => existsSync(path));
      return at ? { found: at } : { lost: "not found" };
    },
    how: "https://www.google.com/chrome/",
    only: "needed only for capturing. Modeling and checks work without it",
  },
  project: {
    name: "project",
    look: () =>
      ["characters", "package.json"].every((k) => existsSync(join(PROJECT, k)))
        ? { found: PROJECT }
        : { lost: `${PROJECT} is not a project yet` },
    how: "run the command in the top folder of the project. To make a new one, run `ningyo init` in that folder",
  },
  libraries: {
    name: "libraries",
    look: libraries,
    how: "run `npm ci` in the top folder of the project (in a repository without package-lock.json, follow the rules of that repository)",
  },
} satisfies Record<string, Need>;
export type NeedName = keyof typeof NEEDS;

const GUIDE =
  "In Claude Code, /ningyo:project-setup guides you from checking to installing. Run `ningyo doctor` to see everything that is needed.";

/** Show what is missing and return true. If everything is there, print nothing. */
export function lacks(names: NeedName[]): boolean {
  for (const key of names) {
    const { name, look, how }: Need = NEEDS[key];
    const got = look();
    if ("found" in got) continue;
    // The libraries cannot be checked if this is not a project. Stop at the first problem
    console.error(`✗ ${name}: ${got.lost}\n  How to fix: ${how}\n${GUIDE}`);
    return true;
  }
  return false;
}

/** List everything that is needed. Returns true if something required is missing. */
export function doctor(): boolean {
  let bad = false;
  console.log(`✓ Node.js: ${process.versions.node}`);
  for (const [key, need] of Object.entries(NEEDS) as [NeedName, Need][]) {
    if (key === "libraries" && "lost" in NEEDS.project.look()) continue;
    const got = need.look();
    if ("found" in got) {
      console.log(`✓ ${need.name}: ${got.found}`);
      continue;
    }
    bad ||= !need.only;
    console.log(
      `${need.only ? "△" : "✗"} ${need.name}: ${got.lost}${need.only ? ` (${need.only})` : ""}\n  How to fix: ${need.how}`,
    );
  }
  console.log(
    bad ? "\nFix the items marked ✗" : "\nEverything required is there",
  );
  return bad;
}

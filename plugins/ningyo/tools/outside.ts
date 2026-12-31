// Puts the tools outside the project and makes an environment where only the required tools can be seen. Used only by the tests.
import { execFile } from "node:child_process";
import {
  cpSync,
  existsSync,
  globSync,
  mkdirSync,
  mkdtempSync,
  realpathSync,
  rmSync,
  statSync,
  symlinkSync,
} from "node:fs";
import { tmpdir } from "node:os";
import { basename, delimiter, dirname, join } from "node:path";
import { stripVTControlCharacters } from "node:util";
import { ROOT } from "./places.ts";

/** What the user prepares, and what the `#!/bin/sh` scripts use. No other development tools are put on the PATH. */
export const TOOLS = [..."node npm uv git sh env readlink".split(" ")];

const NPM = join(
  dirname(process.execPath),
  "../lib/node_modules/npm/bin/npm-cli.js",
);

/** Make a folder at at to pass as the PATH. It contains only the named tools. */
export function path(at: string, names: readonly string[] = TOOLS) {
  mkdirSync(at);
  // The shims of a version manager still need that manager when copied, so choose the actual files
  const folders = [
    dirname(process.execPath),
    ...(process.env.PATH ?? "").split(delimiter),
  ].filter((folder) => basename(folder) !== "shims");
  for (const name of names) {
    const found = [
      // A version manager may also wrap npm, so first choose the npm that came with Node.js
      ...(name === "npm" ? [NPM] : []),
      ...folders.map((k) => join(k, name)),
    ].find((k) => existsSync(k));
    if (!found)
      throw new Error(`${name} is needed for the tests but was not found`);
    symlinkSync(realpathSync(found), join(at, name));
  }
  return at;
}

/** Copy the tools and the shared references to a folder outside the project, with a space in its name. Like the distributed tools, the copy has no libraries. */
export function outside() {
  const at = mkdtempSync(join(tmpdir(), "ningyo tools-"));
  for (const part of ["bin", "tools", "viewer", "reference"])
    cpSync(join(ROOT, part), join(at, part), {
      recursive: true,
      filter: (path) => basename(path) !== "__pycache__",
    });
  /** The files in the tools folder and their modification times. They change if something writes there. */
  const files = () =>
    globSync("{bin,tools,viewer,reference}/**/*", { cwd: at })
      .sort()
      .map((path) => `${path} ${statSync(join(at, path)).mtimeMs}`);
  const only = path(join(at, "path"));
  // Remove what the user's environment does not have, so that the settings of the development side do not get in
  const clean = Object.fromEntries(
    Object.entries(process.env).filter(
      ([key]) => !/^(?:NINGYO_|NODE_OPTIONS$|npm_|VITEST)/i.test(key),
    ),
  );
  type Options = { cwd?: string } & NodeJS.ProcessEnv;
  /** Run a command as in the user's terminal. The PATH has only TOOLS. Passing undefined for an environment variable removes it. */
  const exec = (
    command: string,
    args: string[],
    { cwd = at, ...env }: Options = {},
  ) =>
    new Promise<{ code: number; out: string }>((done) => {
      execFile(
        command,
        args,
        { cwd, env: { ...clean, PATH: only, ...env }, maxBuffer: 1 << 26 },
        (error, stdout, stderr) =>
          done({
            code: error ? Number(error.code) || 1 : 0,
            // CI adds color codes, and then checks that look at the text no longer match
            out: stripVTControlCharacters(stdout + stderr),
          }),
      );
    });
  return {
    at,
    files,
    exec,
    /** Run a command of the tools. The location is not passed. The current folder is enough. */
    run: (args: string[], options?: Options) =>
      exec(join(at, "bin/ningyo"), args, options),
    remove: () => rmSync(at, { recursive: true }),
  };
}

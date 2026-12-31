// Checks that the list of motions is the shared motions plus the custom motions of the project. It uses only the shared bone lengths, so it runs without the actual files of the models.
import { spawnSync } from "node:child_process";
import {
  mkdirSync,
  mkdtempSync,
  readdirSync,
  rmSync,
  writeFileSync,
} from "node:fs";
import { tmpdir } from "node:os";
import { basename, join } from "node:path";
import { describe, expect, onTestFinished, test } from "vitest";
import { idOf, SHARED } from "./clips.ts";

const timeout = 60_000;
const shared = SHARED.map(idOf).sort();

/** Set NINGYO_PROJECT to a temporary folder that acts as a project, and write all motions. own is the name of a custom motion. */
function build(own?: string) {
  const project = mkdtempSync(join(tmpdir(), "ningyo-project-"));
  onTestFinished(() => rmSync(project, { recursive: true }));
  if (own) {
    const at = join(project, "characters/someone");
    mkdirSync(at, { recursive: true });
    writeFileSync(
      join(at, "clips.ts"),
      `import { standing } from "@ningyo/motion/gentle.ts";
import type { Clip } from "@ningyo/motion/timeline.ts";
export const CLIPS: Clip[] = [standing("shared")("${own}", 1, [])];`,
    );
  }
  const out = join(project, "motions");
  const { status, stdout, stderr } = spawnSync(
    process.execPath,
    [join(import.meta.dirname, "build.ts"), out],
    {
      cwd: project,
      env: { ...process.env, NINGYO_PROJECT: project },
      encoding: "utf8",
    },
  );
  return {
    status,
    log: stdout + stderr,
    ids: () => readdirSync(out).map((file) => basename(file, ".vrma")),
  };
}

describe("motions to write", () => {
  test("only the shared motions when there are no custom ones", {
    timeout,
  }, () => {
    const { status, log, ids } = build();
    expect(status, log).toBe(0);
    expect(ids().sort()).toEqual(shared);
  });

  test("placing characters/<name>/clips.ts is enough to add motions", {
    timeout,
  }, () => {
    const { status, log, ids } = build("Own Nod");
    expect(status, log).toBe(0);
    expect(ids().sort()).toEqual([...shared, "own-nod"].sort());
  });

  test("stops when ids are duplicated", { timeout }, () => {
    const { status, log } = build(SHARED[0].name);
    expect(status).not.toBe(0);
    expect(log).toContain(`duplicate motion ids: ${idOf(SHARED[0])}`);
  });
});

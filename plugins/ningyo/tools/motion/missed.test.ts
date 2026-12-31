// Checks that when a position is written that a hand cannot reach, the export reports which motion, at what second, and how many cm short. It uses only the shared bone lengths.
import { spawnSync } from "node:child_process";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { expect, onTestFinished, test } from "vitest";

const timeout = 60_000;

/** The output when writing a motion whose key pose at 2 seconds puts the left hand at x (m, to the left from the origin at the chest). */
function log(x: number) {
  const project = mkdtempSync(join(tmpdir(), "missed-"));
  onTestFinished(() => rmSync(project, { recursive: true }));
  mkdirSync(join(project, "characters/someone"), { recursive: true });
  writeFileSync(
    join(project, "characters/someone/clips.ts"),
    `import { standing } from "@ningyo/motion/gentle.ts";
export const CLIPS = [standing("shared")("Own Reach", 4, [[2, { left: { at: [${x}, 0.05, 0.1] } }]])];`,
  );
  const { status, stdout, stderr } = spawnSync(
    process.execPath,
    [join(import.meta.dirname, "build.ts"), "motions", "own-reach"],
    {
      cwd: project,
      env: { ...process.env, NINGYO_PROJECT: project },
      encoding: "utf8",
    },
  );
  expect(status, stderr).toBe(0);
  return stdout;
}

test("reports only the hand that does not reach, with the time and the length", {
  timeout,
}, () => {
  const [, time, side, short] =
    log(0.9).match(
      /⚠ own-reach: at ([\d.]+) s, the (\w+) wrist is ([\d.]+)cm short/,
    ) ?? [];
  expect(Number(time)).toBeCloseTo(2.1, 0);
  expect(side).toBe("left");
  // The arm is about 0.5 m long, and the shoulder is about 0.1 m to the left of the chest bone
  expect(Number(short)).toBeGreaterThan(20);
  expect(Number(short)).toBeLessThan(45);
});

test("says nothing when the position can be reached", { timeout }, () => {
  expect(log(0.35)).not.toContain("short");
});

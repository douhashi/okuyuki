// Checks that the capture tool (shoot.ts) reports settings it cannot capture and stops before opening Chrome. Look at the captured images on a machine with Chrome.
import { spawnSync } from "node:child_process";
import { existsSync, mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { afterAll, expect, test } from "vitest";

// Point inside our own folder, so that it does not clash with files other work left in /tmp
const at = mkdtempSync(join(tmpdir(), "ningyo shoot-"));
afterAll(() => rmSync(at, { recursive: true }));
const out = join(at, "none");
const shoot = (...jobs: string[]) => {
  const { status, stderr } = spawnSync(
    process.execPath,
    [join(import.meta.dirname, "shoot.ts"), out, ...jobs],
    // A port where nothing is listening. If it continues without stopping, it fails because it cannot open the page
    {
      env: { ...process.env, VIEWER: "http://127.0.0.1:9/" },
      encoding: "utf8",
    },
  );
  expect(status, stderr).toBe(1);
  expect(existsSync(out)).toBe(false);
  return stderr;
};

test("an unknown view stops and lists the available names", () => {
  const said = shoot("view=face", "motion=;view=front");
  expect(said).toContain("motion=;view=front: there is no view front");
  for (const name of ["full", "face", "upper", "art-front", "art-right"])
    expect(said).toContain(name);
});

test("the base images stop and say how to make the VRM if there is none", () => {
  const { status, stderr } = spawnSync(
    process.execPath,
    [join(import.meta.dirname, "shoot-base.ts"), out, "mina"],
    { env: { ...process.env, NINGYO_PROJECT: at }, encoding: "utf8" },
  );
  expect(status, stderr).toBe(1);
  expect(stderr).toContain("ningyo model:build mina");
  expect(existsSync(out)).toBe(false);
});

test("a view with the pose of the design sheets stops and says that it cannot be used with orbit", () => {
  expect(shoot("view=art-front;orbit=0,0,1,1")).toContain(
    "view=art-front and orbit cannot be used together",
  );
});

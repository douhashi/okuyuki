// Checks that the capture tool (shoot.ts) reports settings it cannot capture and stops before opening Chrome, and that it names the images that changed since the last capture.
// A stand-in takes the place of Chrome. Look at the captured images on a machine with Chrome.
import { spawnSync } from "node:child_process";
import {
  existsSync,
  mkdirSync,
  mkdtempSync,
  readdirSync,
  readFileSync,
  rmSync,
  statSync,
  utimesSync,
  writeFileSync,
} from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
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

// One capture for each test. Starting Node.js several times in one test would run into the time limit on a busy machine
test.each([
  [["name=eye;view=face", "view=side;name=eye"], "name eye is used twice"],
  [["name=01", "view=side"], "name 01 is used twice"],
  [["name=../eye"], '"../eye" cannot be used as an image name'],
  [["name="], '"" cannot be used as an image name'],
])("the image names %j stop", (jobs, why) => {
  expect(shoot(...jobs)).toContain(why);
});

// The stand-in for Chrome. Each capture returns the next text of SHOTS as the image (null: the browser crashes), and BROKEN is the error shown on the page.
// The page does not open without a limit for the waits, because the limit Playwright sets is too short for a busy machine
const chrome = join(at, "chrome.mjs");
writeFileSync(
  chrome,
  `const shots = JSON.parse(process.env.SHOTS);
let limit;
const answers = {
  then: undefined,
  setDefaultTimeout: (ms) => { limit = ms; },
  goto: async () => {
    if (!limit) throw new Error("no limit is set for the waits");
  },
  locator: () => page,
  $$: async () => [],
  $eval: async (selector) => selector === "#error" ? process.env.BROKEN : undefined,
  screenshot: async () => {
    const shot = shots.shift();
    if (shot === null) throw new Error("the browser crashed");
    return Buffer.from(shot);
  },
};
const page = new Proxy({}, { get: (_, key) => key in answers ? answers[key] : async () => undefined });
export const chromium = { launch: async () => ({ newPage: async () => page, close: async () => undefined }) };
`,
);
const swap = join(at, "swap.mjs");
writeFileSync(
  swap,
  `import { registerHooks } from "node:module";
registerHooks({
  resolve: (specifier, context, next) =>
    specifier === "playwright-core"
      ? { url: ${JSON.stringify(pathToFileURL(chrome).href)}, shortCircuit: true }
      : next(specifier, context),
});
`,
);
/** Run a capture tool with the stand-in, which returns these images. */
const capture = (
  tool: string,
  args: string[],
  shots: (string | null)[],
  env = {},
) => {
  const { status, stdout, stderr } = spawnSync(
    process.execPath,
    [join(import.meta.dirname, tool), ...args],
    {
      env: {
        ...process.env,
        NODE_OPTIONS: `--import=${pathToFileURL(swap).href}`,
        NINGYO_PROJECT: at,
        VIEWER: "http://127.0.0.1:9/",
        SHOTS: JSON.stringify(shots),
        ...env,
      },
      encoding: "utf8",
    },
  );
  return { status, stdout, stderr };
};

/** A folder with the images of the last capture. */
const last = (name: string, images: Record<string, string>) => {
  const folder = join(at, name);
  mkdirSync(folder);
  for (const [file, image] of Object.entries(images))
    writeFileSync(join(folder, file), image);
  return folder;
};

test("names every image as new in the first capture", () => {
  const folder = join(at, "first/eyes");
  const { status, stdout, stderr } = capture(
    "shoot.ts",
    [folder, "view=face", "name=side"],
    ["a", "b"],
  );
  expect(status, stderr).toBe(0);
  expect(stdout).toBe(`${folder}: new 00.png, side.png\n`);
  expect(readFileSync(join(folder, "side.png"), "utf8")).toBe("b");
});

test("names the images that changed, are new or are the same as in the last capture", () => {
  const folder = last("eyes", { "00.png": "a", "side.png": "b" });
  // An image that is the same is not written again
  const old = new Date(0);
  utimesSync(join(folder, "00.png"), old, old);
  const { status, stdout, stderr } = capture(
    "shoot.ts",
    [folder, "view=face", "name=side", "view=back"],
    ["a", "B", "c"],
  );
  expect(status, stderr).toBe(0);
  expect(stdout).toBe(`${folder}: changed side.png; new 02.png; same 00.png\n`);
  expect(statSync(join(folder, "00.png")).mtime).toEqual(old);
  expect(readFileSync(join(folder, "side.png"), "utf8")).toBe("B");
});

test.each([
  ["crash", ["A", null], {}, "the browser crashed"],
  ["broken", ["A", "B"], { BROKEN: "Cannot load a.vrma." }, "load a.vrma."],
])(
  "a capture that fails on the way (%s) leaves the last images as they are",
  (name, shots, env, why) => {
    const folder = last(name, { "00.png": "a", "01.png": "b" });
    const { status, stderr } = capture(
      "shoot.ts",
      [folder, "motion=a", "view=side"],
      shots,
      env,
    );
    expect(status).toBe(1);
    expect(stderr).toContain(why);
    expect(readFileSync(join(folder, "00.png"), "utf8")).toBe("a");
    expect(readFileSync(join(folder, "01.png"), "utf8")).toBe("b");
  },
);

test("the base images are compared by their view names", () => {
  mkdirSync(join(at, "characters/mina/dist"), { recursive: true });
  writeFileSync(join(at, "characters/mina/dist/mina.vrm"), "");
  const folder = last("base", {
    "front.png": "f",
    "left.png": "l",
    "back.png": "b",
    "right.png": "r",
  });
  const { status, stdout, stderr } = capture(
    "shoot-base.ts",
    [folder, "mina"],
    ["f", "L", "b", "r"],
  );
  expect(status, stderr).toBe(0);
  expect(stdout).toBe(
    `${folder}: changed left.png; same front.png, back.png, right.png\n`,
  );
  expect(readdirSync(folder)).toHaveLength(4);
});

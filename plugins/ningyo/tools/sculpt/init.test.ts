// Checks that the commands work in a project made from an empty folder, in an environment that has only the required tools.
// The tools folder has no node_modules. init_test.py checks the contents of the files that are placed and that nothing is overwritten.
import {
  cpSync,
  mkdirSync,
  mkdtempSync,
  readFileSync,
  realpathSync,
  rmSync,
  writeFileSync,
} from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { afterAll, beforeAll, describe, expect, test } from "vitest";
import { mark } from "../mark.ts";
import { outside } from "../outside.ts";
import { ROOT } from "../places.ts";
import { STEPS } from "../records.ts";
import { timeout as limit } from "../timeout.ts";

const timeout = 180_000;
// Made outside, so that node_modules and settings of the folders above do not get in
const project = realpathSync(mkdtempSync(join(tmpdir(), "Café Studio ")));
const tools = outside();
const before = tools.files();
afterAll(() => {
  // Look at this after all the tests below have finished
  try {
    expect(tools.files()).toEqual(before);
  } finally {
    tools.remove();
    rmSync(project, { recursive: true });
  }
});

const run = (...args: string[]) => tools.run(args, { cwd: project });
const write = (path: string, data: string | object) => {
  const at = join(project, path);
  mkdirSync(dirname(at), { recursive: true });
  writeFileSync(at, typeof data === "string" ? data : JSON.stringify(data));
};

const vrm = "characters/mina/dist/mina.vrm";

describe("an initialized project", () => {
  let empty: Awaited<ReturnType<typeof run>>;
  beforeAll(async () => {
    const { code, out } = await run("init");
    expect(code, out).toBe(0);
    empty = await run("check");
    const got = await tools.exec("npm", ["ci"], { cwd: project });
    expect(got.code, got.out).toBe(0);
  }, timeout);

  test.each(["mise", "pnpm", "python3", "python"])(
    "runs in an environment without %s on the PATH",
    async (name) => {
      const { code } = await tools.exec("sh", ["-c", `command -v ${name}`]);
      expect(code).not.toBe(0);
    },
  );

  test("before the libraries are installed, it stops and shows how to install them", () => {
    expect(empty.code).toBe(1);
    expect(empty.out).toContain("npm ci");
  });

  test("the type check and the automated tests pass even without a character", {
    timeout,
  }, async () => {
    const { code, out } = await run("check");
    expect(code, out).toBe(0);
  });

  test("the viewer can open the code in the tools folder", {
    timeout,
  }, async () => {
    // Without Chrome, fetch the files that the page loads one by one
    const script = `
      const { withViewer } = await import(process.env.NINGYO_ROOT + "/tools/viewer.ts");
      await withViewer(async (url) => {
        const main = await (await fetch(new URL("main.ts", url))).text();
        const parts = [...main.matchAll(/from "([^"]+)"/g)].map((m) => m[1]);
        const got = await Promise.all(parts.map((path) => fetch(new URL(path, url))));
        console.log(parts.length, got.filter(({ ok }) => !ok).map(({ url }) => url));
      });`;
    write(".tmp/open.mjs", script);
    const { code, out } = await run("run", ".tmp/open.mjs");
    expect(code, out).toBe(0);
    expect(out).toMatch(/^[1-9]\d* \[\]$/m);
  });

  describe("with a finished character", () => {
    const records = () => run("test", "characters/records.test.ts");
    beforeAll(async () => {
      write(
        "characters/mina/clips.ts",
        `import { standing } from "@ningyo/motion/gentle.ts";
import type { Clip } from "@ningyo/motion/timeline.ts";
export const CLIPS: Clip[] = [standing("shared")("Own Nod", 1, [])];`,
      );
      cpSync(
        join(ROOT, "tools/sculpt/template/character.test.ts"),
        join(project, "characters/mina/mina.test.ts"),
      );
      write("characters/mina/motions.json", {
        idle: { id: "own-nod", expression: "", exprWeight: 0, blink: "auto" },
        motions: {},
      });
      write("characters/characters.json", [
        { id: "mina", name: "Mina", variants: [{ id: "a", model: "mina" }] },
      ]);
      // Only the md5 is compared with the record, so the contents need not be a VRM
      write(vrm, "shape");
      write("characters/mina/progress.json", {
        ...Object.fromEntries(
          STEPS.map((step) => [step, { source_hash: "a" }]),
        ),
        reference: { source_hash: "b", reference_hash: "a" },
        final: {
          source_hash: "a",
          tools_version: "0.5.0",
          vrm_hash: mark(join(project, vrm)),
          visual_review: { verdict: "approve", note: "no flaws" },
        },
      });
      const { code, out } = await run("motions:build");
      expect(code, out).toBe(0);
    }, timeout);

    test("checks the types of the custom motions, and that the records, the VRM and the motions agree", {
      timeout,
    }, async () => {
      const [types, got] = await Promise.all([run("typecheck"), records()]);
      expect(types.code, types.out).toBe(0);
      expect(got.code, got.out).toBe(0);
    });

    test("a step with a value that could not be measured does not count as passed", {
      timeout,
    }, async () => {
      const at = join(project, "characters/mina/progress.json");
      const kept = readFileSync(at, "utf8");
      const book = JSON.parse(kept);
      const value = "face / iris / center offset (mm)";
      book.eyes.design_values = { "face / iris / overlap": 1, [value]: null };
      const text = JSON.stringify(book, null, 2);
      try {
        // Versions before 0.10.5 wrote the bare word Infinity
        for (const measured of ["null", "Infinity"]) {
          writeFileSync(at, text.replace(": null", `: ${measured}`));
          const { code, out } = await records();
          expect(code, out).not.toBe(0);
          expect(out).toContain(`eyes / ${value}`);
          expect(out).toMatch(/1 failed/);
        }
      } finally {
        writeFileSync(at, kept);
      }
    });

    test("accepts motions that differ only by rounding error, and does not change the kept files when writing again", {
      timeout,
    }, async () => {
      const at = join(project, "motions/own-nod.vrma");
      const made = readFileSync(at);
      const nudged = Buffer.from(made);
      // Shift the height of the hips (y of the last set of values) by the smallest step of a 32-bit float
      const y = nudged.length - 8;
      nudged.writeUInt32LE(nudged.readUInt32LE(y) + 1, y);
      writeFileSync(at, nudged);
      const [got, again] = [await records(), await run("motions:build")];
      expect(got.code, got.out).toBe(0);
      expect(again.code, again.out).toBe(0);
      expect(readFileSync(at).equals(nudged)).toBe(true);

      // A motion that was really changed fails, and writing again restores it
      nudged.writeFloatLE(made.readFloatLE(y) + 1e-5, y);
      writeFileSync(at, nudged);
      const bad = await records();
      expect(bad.code, bad.out).not.toBe(0);
      expect(bad.out).toContain("ningyo motions:build");
      await run("motions:build");
      expect(readFileSync(at).equals(made)).toBe(true);
    });

    test("every check of the tools has the time limit of the tools, whatever the project sets", {
      timeout,
    }, async () => {
      // Without the actual VRM the checks are skipped, but their limits can still be read
      write("characters/lost/motions.json", {
        idle: { id: "own-nod", expression: "", exprWeight: 0, blink: "auto" },
        motions: {},
      });
      write(
        "characters/lost/lost.test.ts",
        `import { checkStrain } from "@ningyo/model/check-strain.ts";
import { checkClear, checkVrm } from "@ningyo/model/check-vrm.ts";
checkVrm("vrm", "lost.vrm", []);
checkClear("clear", "lost.vrm", "tail", "shoulder", ["own-nod"]);
checkStrain("lost", { pairs: [], skin: [], close: [] });
`,
      );
      write(
        ".tmp/limits.mjs",
        `export default class {
  onTestRunEnd(modules) {
    for (const file of modules)
      for (const { fullName, options } of file.children.allTests())
        console.log(\`limit \${options.timeout} \${fullName}\`);
  }
}
`,
      );
      const { code, out } = await run(
        ...["test", "lost.test.ts", "records.test.ts"],
        ...["--testTimeout=1234", "--reporter=./.tmp/limits.mjs"],
      );
      rmSync(join(project, "characters/lost"), { recursive: true });
      expect(code, out).toBe(0);
      const seen = [...out.matchAll(/^limit (\S+) (.+)$/gm)];
      for (const name of [
        ...["the palm has no folds", "tail of clear", "when lost moves"],
        ...["production record of mina", "Own Nod", "is kept"],
      ])
        expect(seen.map(([, , name]) => name).join("\n")).toContain(name);
      expect(seen.filter(([, ms]) => ms !== String(limit))).toEqual([]);
    });

    test("refuses a poke-through kept without a reason, and limits for the number of triangles, also without the VRM", {
      timeout,
    }, async () => {
      write("characters/lost/motions.json", {
        idle: { id: "own-nod", expression: "", exprWeight: 0, blink: "auto" },
        motions: {},
      });
      const files = {
        kept: `{ pairs: ["Skin/Cloth"], skin: ["Skin"], close: [], kept: [{ motion: "own-nod", pair: "Skin/Cloth", mm: 50, seconds: 1, why: " " }] }`,
        counted: `{ "Skin/Cloth": 0 }, { "own-nod": { "Skin/Cloth": 20 } }`,
      };
      for (const [name, settings] of Object.entries(files))
        write(
          `characters/lost/${name}.test.ts`,
          `import { checkStrain } from "@ningyo/model/check-strain.ts";
checkStrain("lost", ${settings});
`,
        );
      const { code, out } = await run("test", "characters/lost");
      rmSync(join(project, "characters/lost"), { recursive: true });
      expect(code, out).not.toBe(0);
      expect(out).toContain("kept own-nod Skin/Cloth: it has no reason (why)");
      expect(out).toContain("goes to pairs without a number");
      expect(out).toMatch(/2 failed/);
    });

    test("finds a type error", { timeout }, async () => {
      write("characters/mina/wrong.ts", "export const one: string = 1;\n");
      const { code, out } = await run("typecheck");
      rmSync(join(project, "characters/mina/wrong.ts"));
      expect(code, out).not.toBe(0);
      expect(out).toContain("characters/mina/wrong.ts");
    });

    test("fails when the VRM and the motions differ from the records and the code", {
      timeout,
    }, async () => {
      write(vrm, "another shape");
      write("motions/own-nod.vrma", "another motion");
      const { code, out } = await records();
      expect(code, out).not.toBe(0);
      expect(out).toContain("ningyo model:pass mina final");
      expect(out).toContain("ningyo motions:build");
      expect(out).toMatch(/2 failed/);
    });

    test("fails when the VRM is not kept", { timeout }, async () => {
      rmSync(join(project, vrm));
      const { code, out } = await records();
      expect(code, out).not.toBe(0);
      expect(out).toContain("mina.vrm is missing");
    });
  });
});

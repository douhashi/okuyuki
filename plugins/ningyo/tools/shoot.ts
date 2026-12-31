// Opens the viewer in a real Chrome and captures an image for each pose, expression and view (start `ningyo viewer` first).
// Usage: ningyo run tools/shoot.ts <output folder> "motion=graceful-idle;t=2;view=face;happy=1" ...
// If the viewer runs on another port, set VIEWER=http://127.0.0.1:<port>/.
// If a file in the draft folders (.tmp/models/, .tmp/motions/) has the same name as a real one, add @tmp to the name (motion=side-fist@tmp).
// Available settings: model, motion, t (seconds), play (seconds to keep playing), sim (seconds to advance from the start in steps of 1/60 second before stopping. Even the swinging parts are the same every time),
// pick (pass a point as ratios from the top left to the bottom right of the image, such as 0.62,0.89, to print the surfaces at that point from front to back),
// orbit (such as 45,0,1.5,0.4: direction, angle looking down (degrees), height of the center, height to show (m), left-right offset of the center. Used instead of view. It cannot be used with view=art-*, which returns to the pose of the design sheets),
// To change the background color, set the environment variable BG (for example BG=#101014). The window of the consuming app may be transparent, so also look at the model on a dark background.
// turn (direction of the body with sim, in degrees), hide (accessories to take off: a list such as Glasses,Ribbon, or all),
// view (the view to capture. The names are the data-view values in viewer/index.html. art-front and similar stop the motion and show the pose of the design sheets), bones, springs, gaze, names of expressions
import { mkdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { chromium } from "playwright-core";
import { DRAFT } from "../viewer/named.ts";

const [out, ...jobs] = process.argv.slice(2);
/** The settings and values of each image to capture. */
const settings = jobs.map(
  (job) =>
    Object.fromEntries(job.split(";").map((p) => p.split("="))) as Record<
      string,
      string
    >,
);
const html = join(import.meta.dirname, "../viewer/index.html");
const VIEWS = [
  ...readFileSync(html, "utf8").matchAll(/data-view="([^"]+)"/g),
].map((m) => m[1]);
// Check before opening Chrome. After opening, it would wait a long time for the button to appear
for (const [i, { view, orbit }] of settings.entries()) {
  const stop = (why: string) => {
    console.error(`✗ ${jobs[i]}: ${why}`);
    process.exit(1);
  };
  if (view && !VIEWS.includes(view))
    stop(`there is no view ${view}. Available names: ${VIEWS.join(", ")}`);
  if (view?.startsWith("art-") && orbit)
    stop(
      `view=${view} and orbit cannot be used together (with orbit, the pose of the design sheets returns to the T-pose). Use only one of them`,
    );
}
const size = (process.env.SIZE ?? "1000x900").split("x").map(Number);
mkdirSync(out, { recursive: true });
const browser = await chromium.launch({
  channel: "chrome",
  args: ["--use-angle=gl", "--enable-gpu", "--ignore-gpu-blocklist"],
});
const page = await browser.newPage({
  viewport: { width: size[0], height: size[1] },
  deviceScaleFactor: Number(process.env.SCALE ?? 1),
});
page.on("console", (m) => {
  if (["error", "warning"].includes(m.type())) console.log(m.type(), m.text());
});
page.on("pageerror", (e) => console.log("pageerror", e.message));
await page.goto(process.env.VIEWER ?? "http://127.0.0.1:5181/");
await page.waitForSelector("body[data-ready]");
await page.uncheck("#blink");
if (process.env.BG)
  await page.evaluate(
    (color) =>
      (window as unknown as { backdrop(color: string): void }).backdrop(color),
    process.env.BG,
  );

const slide = (selector: string, value: string) =>
  page.$eval(
    selector,
    (e, v) => {
      (e as HTMLInputElement).value = v;
      e.dispatchEvent(new Event("input"));
    },
    value,
  );
let model: string | undefined;
let motion: string | undefined;
for (const [i, setting] of settings.entries()) {
  const { t, play, sim, turn, hide = "", view, pick, orbit, ...rest } = setting;
  if (rest.model && rest.model !== model) {
    model = rest.model;
    await page.selectOption("#model", { label: model });
    // A name with the mark (@tmp) means a file in the draft folder
    const file = model.endsWith(DRAFT)
      ? `.tmp/models/${model.slice(0, -DRAFT.length)}.vrm`
      : `/${model}.vrm`;
    await page.waitForFunction(
      (path) =>
        document.querySelector("#info")?.textContent?.includes(`${path}`),
      file,
    );
    await page.waitForTimeout(400);
  }
  if (rest.motion !== undefined && rest.motion !== motion) {
    motion = rest.motion;
    await page.selectOption(
      "#motion",
      motion ? { label: motion } : { value: "" },
    );
    await page.waitForTimeout(400);
  }
  await page.click("#reset");
  for (const name of ["bones", "springs", "gaze"])
    await page.setChecked(`#${name}`, rest[name] === "1");
  for (const [k, v] of Object.entries(rest))
    if (await page.$(`[data-expression="${k}"]`))
      await slide(`[data-expression="${k}"]`, v);
  for (const box of await page.$$("[data-accessory]")) {
    const name = await box.getAttribute("data-accessory");
    await box.setChecked(
      hide !== "all" && !hide.split(",").includes(`${name}`),
    );
  }
  await page.evaluate(() => (window as unknown as { resume(): void }).resume());
  if (t !== undefined) await slide("#seek", t);
  if (sim !== undefined)
    await page.evaluate(
      ([time, angle]) =>
        (
          window as unknown as { simulate(time: number, turn: number): void }
        ).simulate(time, angle),
      [Number(sim), Number(turn ?? 0)],
    );
  await page.waitForTimeout(play ? Number(play) * 1000 : sim ? 50 : 700);
  if (view) await page.click(`[data-view="${view}"]`);
  if (orbit)
    await page.evaluate(
      (v) => (window as unknown as { orbit(...v: number[]): void }).orbit(...v),
      orbit.split(",").map(Number),
    );
  await page.waitForTimeout(120);
  // Without a GPU, one frame takes about a second, and the clicks and the capture wait for several. So stop drawing here, until the settings of the next image are in
  await page.evaluate(() =>
    (window as unknown as { hold(): Promise<void> }).hold(),
  );
  const path = `${out}/${String(i).padStart(2, "0")}.png`;
  await (process.env.PAGE ? page : page.locator("#view")).screenshot({ path });
  if (pick) {
    const faces = await page.evaluate(
      ([x, y]) =>
        (window as unknown as { pick(x: number, y: number): object[] }).pick(
          x,
          y,
        ),
      pick.split(",").map(Number),
    );
    console.log(path, pick);
    for (const f of faces) console.log(" ", JSON.stringify(f));
  }
}
await browser.close();

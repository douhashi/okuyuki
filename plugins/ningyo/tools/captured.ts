// Saves captured images, and tells which ones changed since the last capture, so that you can choose what to open without opening everything.
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";

/** Save the images (file name → PNG) in the folder, and return one line that names the changed, new and same ones. An image with the same bytes as the file already there is not written again. */
export function save(folder: string, images: ReadonlyMap<string, Buffer>) {
  mkdirSync(folder, { recursive: true });
  const names: Record<"changed" | "new" | "same", string[]> = {
    changed: [],
    new: [],
    same: [],
  };
  for (const [name, image] of images) {
    const path = join(folder, name);
    const state = !existsSync(path)
      ? "new"
      : readFileSync(path).equals(image)
        ? "same"
        : "changed";
    if (state !== "same") writeFileSync(path, image);
    names[state].push(name);
  }
  const found = Object.entries(names).filter(([, some]) => some.length);
  return `${folder}: ${found.map(([state, some]) => `${state} ${some.join(", ")}`).join("; ")}`;
}

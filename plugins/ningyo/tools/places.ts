// The locations of the tools and the project. The rules are in docs/tools.md#how-locations-are-passed. In Python, tools/sculpt/places.py does the same.
import { statSync } from "node:fs";
import { resolve } from "node:path";

/** The folder that contains the tools and the shared references (tools/, viewer/, reference/). Nothing is written here. */
export const ROOT = resolve(import.meta.dirname, "..");
/** The project (characters/, motions/, docs/business/, .tmp/). */
export const PROJECT = resolve(process.env.NINGYO_PROJECT || ".");
if (!statSync(PROJECT, { throwIfNoEntry: false })?.isDirectory())
  throw new Error(
    `the folder NINGYO_PROJECT points to does not exist: ${PROJECT}`,
  );

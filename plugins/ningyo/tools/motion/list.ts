// The list of motions. Adds the custom motions of the project (CLIPS exported by characters/<name>/clips.ts) to the shared motions (clips.ts).
import { globSync } from "node:fs";
import { registerHooks } from "node:module";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";
import { PROJECT, ROOT } from "../places.ts";
import { idOf, SHARED } from "./clips.ts";
import type { Clip } from "./timeline.ts";

// The custom motions import the shared code with @ningyo/. In vitest, the alias in vitest.config.ts does the same
const PREFIX = "@ningyo/";
registerHooks({
  resolve: (specifier, context, next) =>
    next(
      specifier.startsWith(PREFIX)
        ? pathToFileURL(resolve(ROOT, "tools", specifier.slice(PREFIX.length)))
            .href
        : specifier,
      context,
    ),
});

/** The shared motions and the custom motions of all characters. */
export const CLIPS: Clip[] = [...SHARED];
for (const path of globSync("characters/*/clips.ts", { cwd: PROJECT }).sort())
  CLIPS.push(
    ...(await import(pathToFileURL(resolve(PROJECT, path)).href)).CLIPS,
  );

const ids = CLIPS.map(idOf);
const twice = ids.filter((id, i) => ids.indexOf(id) !== i);
if (twice.length) throw new Error(`duplicate motion ids: ${twice.join(", ")}`);

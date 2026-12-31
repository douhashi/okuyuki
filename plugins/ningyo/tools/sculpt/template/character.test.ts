import { basename, resolve } from "node:path";
import { checkVrm } from "@ningyo/model/check-vrm.ts";

// Checks that the exported VRM has no flaws even when it moves. For the settings you can pass, see docs/pipeline.md#which-check-covers-what of the tools
const name = basename(import.meta.dirname);
// The names of the swinging parts are the same as the bone chains in swing.py. If you add a hair strand, add it here too
checkVrm(name, resolve(import.meta.dirname, `dist/${name}.vrm`), ["back"], {
  apart: true,
  palm: true,
  shut: ["blink", "happy"],
  wide: ["surprised"],
});

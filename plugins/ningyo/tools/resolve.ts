// When the tools are outside the project, the libraries the tools import are resolved from the project's node_modules.
// The commands (tools/cli.ts) pass this file with --import in NODE_OPTIONS, so child node processes get it too. Inside the viewer, viewer/vite.config.ts does the same.
import { registerHooks } from "node:module";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { PROJECT } from "./places.ts";

const parentURL = pathToFileURL(join(PROJECT, "package.json")).href;

registerHooks({
  resolve(specifier, context, next) {
    try {
      return next(specifier, context);
    } catch (error) {
      const lost =
        (error as NodeJS.ErrnoException).code === "ERR_MODULE_NOT_FOUND" &&
        !/^(?:[./#]|[a-z]+:)/i.test(specifier);
      if (!lost) throw error;
      return next(specifier, { ...context, parentURL });
    }
  },
});

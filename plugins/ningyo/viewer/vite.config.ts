import { createReadStream, globSync, statSync } from "node:fs";
import { resolve } from "node:path";
import { defineConfig, type Plugin } from "vite";
import { PROJECT, ROOT } from "../tools/places.ts";
import { named } from "./named.ts";

// The viewer (`ningyo viewer`). It only reads the finished VRM and VRMA files and does not change them.

const SOURCES = {
  models: ["characters/*/dist/*.vrm", ".tmp/models/*.vrm"], // the second one is for drafts to compare and versions before a fix
  motions: ["motions/*.vrma", ".tmp/motions/*.vrma"], // the second one is for motions used only for checking, such as extreme poses
};

/** The list of the finished files. url includes the modification time, so that a rebuilt file is loaded again. */
function list(patterns: string[]) {
  return named(globSync(patterns, { cwd: PROJECT }))
    .sort((a, b) => a.path.localeCompare(b.path, "ja", { numeric: true }))
    .map(({ name, path }) => ({
      name,
      path,
      url: `/files/${path.split("/").map(encodeURIComponent).join("/")}?${statSync(resolve(PROJECT, path)).mtimeMs}`,
    }));
}

/** Return only the list (/api/files) and the files in the list (/files/<path>). */
function artifacts(): Plugin {
  return {
    name: "artifacts",
    configureServer(server) {
      server.middlewares.use((req, res, next) => {
        const url = (req.url ?? "").split("?")[0];
        const files = () => ({
          models: list(SOURCES.models),
          motions: list(SOURCES.motions),
        });
        if (url === "/api/files") {
          res.setHeader("content-type", "application/json");
          res.end(JSON.stringify(files()));
        } else if (url.startsWith("/files/")) {
          const { models, motions } = files();
          const hit = [...models, ...motions].find(
            (f) => f.url.split("?")[0] === url,
          );
          if (!hit) {
            res.statusCode = 404;
            res.end();
            return;
          }
          createReadStream(resolve(PROJECT, hit.path)).pipe(res);
        } else next();
      });
    },
  };
}

/** When the tools are outside the project, resolve the libraries that the code in the tools folder imports from the project's node_modules. For the parts that run in node, tools/resolve.ts does the same. */
function borrowed(): Plugin {
  return {
    name: "borrowed",
    enforce: "pre",
    resolveId(source, importer) {
      if (!importer || importer.includes("/node_modules/")) return;
      if (/^(?:[./#\0]|[a-z]+:)/i.test(source)) return;
      return this.resolve(source, resolve(PROJECT, "package.json"), {
        skipSelf: true,
      });
    },
  };
}

export default defineConfig({
  root: import.meta.dirname,
  cacheDir: resolve(PROJECT, ".tmp/cache/vite"), // the default, node_modules/.vite, would be made in the tools folder
  clearScreen: false,
  server: {
    host: "127.0.0.1",
    port: 5181,
    strictPort: true,
    fs: { allow: [ROOT, PROJECT] },
  },
  plugins: [artifacts(), borrowed()],
});

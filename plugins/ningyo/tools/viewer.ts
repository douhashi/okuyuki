// Starts the viewer that the capture tools use. To use a viewer that is already running, set VIEWER to its URL.
import { resolve } from "node:path";
import { createServer } from "vite";

/** Start the viewer on a free port, pass its URL to use, and close it when use is done. */
export async function withViewer<T>(use: (url: string) => Promise<T>) {
  if (process.env.VIEWER) return use(process.env.VIEWER);
  const server = await createServer({
    configFile: resolve(import.meta.dirname, "../viewer/vite.config.ts"),
    configLoader: "native", // by default, a converted copy of the config is written into the tools folder
    server: { port: 0, strictPort: false },
    logLevel: "error",
  });
  try {
    await server.listen();
    const url = server.resolvedUrls?.local[0];
    if (!url) throw new Error("could not start the viewer");
    return await use(url);
  } finally {
    await server.close();
  }
}

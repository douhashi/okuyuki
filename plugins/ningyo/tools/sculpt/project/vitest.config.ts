import { resolve } from "node:path";
import { defineConfig } from "vitest/config";

export default defineConfig({
  // The tests of the characters import the tools with @ningyo/. The rules for the locations are in docs/tools.md#how-locations-are-passed of the tools
  resolve: {
    alias: {
      "@ningyo": resolve(
        process.env.NINGYO_ROOT || import.meta.dirname,
        "tools",
      ),
    },
  },
});

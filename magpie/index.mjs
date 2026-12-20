import { fileURLToPath, pathToFileURL } from "node:url";
import path from "node:path";

const here = path.dirname(fileURLToPath(import.meta.url));
let starting;

const plugin = {
  id: "antigravity-gemini-usage-magpie",
  server: async (_input, options) => {
    if (!starting) {
      const value = Number(options?.port);
      const port = Number.isInteger(value) && value > 0 && value < 65536 ? value : 3498;
      starting = import(pathToFileURL(path.join(here, "service.mjs")).href)
        .then((module) => module.startServer({ port }))
        .catch((error) => { starting = undefined; throw error; });
    }
    return starting;
  },
};

export default plugin;

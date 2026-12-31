// The part that check-strain.ts runs in a separate thread for each motion. It plays one motion and returns the worst value and its time for each rule.
// Usage: new Worker("tools/model/strain-worker.ts", { workerData: { path, vrma, parts, rules } }). To measure by hand, use strain.ts.
import { parentPort, workerData } from "node:worker_threads";
import { measure, strained } from "./strain.ts";

const { path, vrma, parts, rules } = workerData as {
  path: string;
  vrma: string | Uint8Array;
  parts: number[];
  rules: string[];
};
const worst: Record<string, { value: number; time: number }> = {};
let seen = 0;
await strained(path, vrma, parts, (surfaces, time) => {
  seen += 1;
  for (const rule of rules) {
    const { value } = measure(surfaces, rule);
    if (!worst[rule] || value > worst[rule].value)
      worst[rule] = { value, time };
  }
});
parentPort?.postMessage({ seen, worst });

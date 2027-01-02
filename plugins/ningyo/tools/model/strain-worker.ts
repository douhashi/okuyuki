// The part that check-strain.ts runs in a separate thread for each motion. It plays one motion once, and returns the worst value and its time for each rule, and what can be seen of each pair.
// Usage: new Worker("tools/model/strain-worker.ts", { workerData: { path, vrma, parts, rules, watched } satisfies Job }). To measure by hand, use strain.ts and visible.ts.
import { parentPort, workerData } from "node:worker_threads";
import { measure } from "./strain.ts";
import { look, type Watched } from "./visible.ts";

export interface Job {
  path: string;
  vrma: string | Uint8Array;
  /** The ratios of the time to measure the rules at. */
  parts: number[];
  rules: string[];
  watched: Watched;
}
export type Result = Awaited<ReturnType<typeof look>> & {
  worst: Record<string, { value: number; time: number }>;
};

const { path, vrma, parts, rules, watched } = workerData as Job;
const worst: Result["worst"] = {};
const seen = await look(path, vrma, watched, parts, (surfaces, time) => {
  for (const rule of rules) {
    const { value } = measure(surfaces, rule);
    if (!worst[rule] || value > worst[rule].value)
      worst[rule] = { value, time };
  }
});
parentPort?.postMessage({ ...seen, worst } satisfies Result);

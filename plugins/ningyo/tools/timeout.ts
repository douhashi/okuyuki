/**
 * The time limit of one automated test that runs in the user's project (ms). Pass it to every describe and test of the checks that a project calls.
 * The default of vitest is 5 seconds. A correct model goes over it on a busy machine, because one test reads a whole VRM or measures motions side by side with others.
 * The slowest check is one long motion in check-strain.ts: 65 seconds on a fast 16-thread machine when its file runs alone, and over 180 seconds when the other checks compete for the CPU. The limit is about 11 times the 65 seconds, to leave room for slower machines. Waiting for a turn among the concurrent tests is not counted.
 * It is set here and not in the project's vitest.config.ts, so it also works in projects that were initialized earlier. It is not unlimited, so a check that hangs is still found.
 */
export const timeout = 720_000;

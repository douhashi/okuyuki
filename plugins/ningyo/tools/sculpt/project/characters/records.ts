import { checkMotions, checkProgress } from "@ningyo/records.ts";

// Checks that the production records agree with the kept VRM and motions. tools/records.ts of the tools defines what is checked
checkProgress();
checkMotions();

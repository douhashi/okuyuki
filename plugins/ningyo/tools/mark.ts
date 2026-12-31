// The md5 of a file that is kept. In a repository that does not put large files in Git, the pointer file next to it (.dvc) stands in for the actual file.
import { createHash } from "node:crypto";
import { existsSync, readFileSync } from "node:fs";

/** The value written in the pointer file if there is one, otherwise the value of the actual file. undefined if neither exists. */
export function mark(path: string) {
  if (existsSync(`${path}.dvc`))
    return readFileSync(`${path}.dvc`, "utf8").match(/md5: (\w{32})/)?.[1];
  return existsSync(path) ? md5(readFileSync(path)) : undefined;
}

export const md5 = (data: Uint8Array) =>
  createHash("md5").update(data).digest("hex");

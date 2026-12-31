import { basename } from "node:path";

/** The mark for a file in the draft folders (.tmp/) that has the same name as a real one. */
export const DRAFT = "@tmp";

/** Decide the names in the list from the paths. If a real file and a draft have the same name, the draft gets the mark. Choosing by the plain name always opens the real one. */
export function named(paths: string[]) {
  const plain = (path: string) => basename(path).replace(/\.vrma?$/, "");
  const real = new Set(
    paths.filter((path) => !path.startsWith(".tmp/")).map(plain),
  );
  return paths.map((path) => {
    const name = plain(path);
    const draft = path.startsWith(".tmp/") && real.has(name);
    return { name: draft ? name + DRAFT : name, path };
  });
}

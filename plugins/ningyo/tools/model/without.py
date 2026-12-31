# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""Makes a copy of a VRM without the surfaces of the named nodes. Use it to look, in the viewer, at places hidden by hair or clothes.

Usage: ningyo run tools/model/without.py <original.vrm> <output.vrm> <name of a node to remove>...
If you write it to .tmp/models/<name>.vrm, `model:look <name>` and tools/shoot.ts can open it by that name. The bones, expressions and swinging parts stay as they are.
"""

import json
import struct
import sys
from pathlib import Path


def main(source, out, *names):
    data = Path(source).read_bytes()
    size = struct.unpack_from("<I", data, 12)[0]
    glb = json.loads(data[20 : 20 + size])
    known = {n.get("name") for n in glb["nodes"] if "mesh" in n}
    if not names or not set(names) <= known:
        sys.exit(f"the nodes that can be removed are: {', '.join(sorted(known))}")
    for n in glb["nodes"]:
        if n.get("name") in names:
            n.pop("mesh", None)
            n.pop("skin", None)
    text = json.dumps(glb, ensure_ascii=False, separators=(",", ":")).encode()
    text += b" " * (-len(text) % 4)
    rest = data[20 + size :]
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    Path(out).write_bytes(struct.pack("<4sII", b"glTF", 2, 20 + len(text) + len(rest)) + struct.pack("<I4s", len(text), b"JSON") + text + rest)


if __name__ == "__main__":
    main(*sys.argv[1:])

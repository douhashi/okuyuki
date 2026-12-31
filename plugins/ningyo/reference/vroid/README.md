# Shared head, expression and hand references (Vita)

The head, expression and hand references shared by all characters. They are used to learn what the front design sheet does not show (the depth of the eyes, the roundness of the cheeks, the curve of the eyelids), how far and over what area the skin moves in expressions, and the thickness and bending of the fingers.

| File | Contents |
|---|---|
| `head.glb` | The head cut out of Vita: skin, back of the head, eyes, eyebrows, eyelashes and mouth, and the movement of each expression. The process reads it |
| `hand.glb` | The left hand and the end of the forearm cut out of Vita: skin, nails, bones and weights. The right hand is made by mirroring it |

- Source: the VRM 1.0 version of "Vita", one of the past sample models on VRoid Hub (<https://hub.vroid.com/en/characters/4593660874193246717/models/7942721847119018516>; v2.0, by pixiv Inc. and coati). The original file is `8183619569923460562.vrm` (18MB), and its SHA-256 is `f4b03bd8a9c2a3675a0b3c8e6844d0530a91923735f03ceac604c233dae58b60`. The process does not read it, so it is not included here.
- Terms: according to the metadata of the original file (`meta` of VRM 1.0), anyone may use it, commercial use, modification and redistribution of modified versions are allowed, and no credit is required. `head.py` and `hand.py` also check this every time they cut the parts out, and stop if it is not allowed. The source and the terms are also written into the files that were cut out.

  | Item of `meta` | Value |
  |---|---|
  | `licenseUrl` | `https://vrm.dev/licenses/1.0/` |
  | `modification` | `allowModificationRedistribution` |
  | `allowRedistribution` | `true` |
  | `creditNotation` | `unnecessary` |

- Changes: for `head.glb`, only the head was cut out, and the textures, hair and bones were removed. For `hand.glb`, only the left hand and a part of the forearm were cut out, the textures were removed, and marker bones were added at the fingertips.
- Cutting them out again: `ningyo run tools/sculpt/head.py <original file> "$(ningyo root)/reference/vroid/head.glb"` and `ningyo run tools/sculpt/hand.py <original file> "$(ningyo root)/reference/vroid/hand.glb"`. First check that the SHA-256 of the original file is the same as above. Do not include the body, hair, clothes or textures. The neck is in the [body reference](../gnm/README.md), so do not include it either.
- Used by: `ningyo model:reference <name>` fits the head to the outline, the profile and the positions of the eyes, nose and mouth on the design sheets, puts the expressions through the same deformation, and makes `characters/<name>/reference/head.npz`. The hand is set to the direction of the arm and a size that suits the body, and becomes `reference/hand.npz`.
- Use as the eye reference: read the direction and depth of the iris surface, the depth of the eyelid edges, and how far the eyelashes stick out. Do not copy the size or lines of the irises. The iris is a plate larger than on the design sheets, and the sclera is sunk deep inside, so `tools/sculpt/eye_check.py` compares them under matching conditions.
- Do not put these surfaces or textures into the finished model. Only the cross sections and distances, the amount of movement of the expressions, and the bones and weights of the hand are read.

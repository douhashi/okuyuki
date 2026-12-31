# Anime proportions standard

A female body and skeleton for comparing the bones and body lines of models with anime-like proportions. The height is 1.65m, and the body is 6.5 heads tall including the hair.

| File | Contents |
|---|---|
| `anime.json` | Joint positions, chin height, and the shoulder line with the arms down |

It was made by deforming the [human body standard](../human/README.md) only 45% of the way toward the sizes of a sample with anime proportions.

| Part | How it was decided | Ratio to the human body standard |
|---|---|---|
| Head | 6.5 heads tall with 2cm added for the hair. The width is moved toward the sample | Height 1.06, width 1.1 |
| Shoulder width | Moved toward the sample | 0.88 |
| Arm length | Moved toward the sample. The angle is not changed | 0.93 |
| Leg and crotch height | Same as the human body standard, to look like a 27-year-old adult | 1 |
| Thickness of the neck, torso, arms and legs | Moved toward the sample. The sample has no surface at the chest, so the chest connects the waist and shoulders | 0.84 to 1.05 |

- Sample: `VRM1_Constraint_Twist_Sample.vrm` by pixiv (v1.0.1, <https://github.com/pixiv/three-vrm/tree/dev/packages/three-vrm/examples/models>, SHA-256 `12c2b97e95e700783a6a550dc0eee2d7880aeedccef9ae67bc4c5a2f0f2631a2`). Modification and redistribution are allowed, and no credit is required (confirmed in the metadata of the file). Only the sizes were used, and none of its surfaces are included.
- The sample is only 1 body, not an average of anime proportions. The sample itself is about 6.2 heads tall.
- The shape file (GLB) is not included, because the process does not read it. `anime.json` contains values measured from that shape. The original human body standard is CC0.

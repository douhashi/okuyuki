# Shared human body reference (GNM Body)

A copy of Google's GNM Body, used to learn the bone positions, the skin weights, how twist is distributed, and the movement of expressions. The shape is not copied. Only how the bones are placed and how they move is used as the reference.

| File | Contents |
|---|---|
| `gnm.npz` | The body surface, bone positions, skin weights and expression movements, with the bone names changed to those of VRM |
| `faces.npz` | The triangles that connect the vertices of `gnm.npz` (`triangles`). Used to make the body reference of a new character without design sheets, without extracting the original data |

- Source: Google's GNM (<https://github.com/google/GNM>, <https://huggingface.co/google/gnm-v4>). The license is Apache 2.0, and the full text is in [`LICENSE`](LICENSE) (copied unchanged from the original commit `69a73d4e70c0daacdb2af9e71cc8e52260868781`; it includes the MIT notice that applies to some of the tongue movements). The original has no NOTICE file.
- Changes: the 2 npz files were made by processing the original data. Only the vertices of the body skin were extracted, the bone names were changed to those of VRM, the weights were rounded to 4 decimal places, and the average movement of each kind of expression was calculated and added. The surfaces of the eyeballs and the inside of the mouth are not included.
- The version to extract and the hashes of its contents are in `tools/sculpt/gnm_reference.py`. The original data (about 80MB) is not kept in the repository. The tool keeps it in `~/.cache/ningyo/`.
- Making it again: `ningyo run tools/sculpt/gnm_reference.py "$(ningyo root)/reference/gnm/gnm.npz"`. It also writes `faces.npz` to the same folder
- Used by: the mannequin weights (`tools/sculpt/mannequin.py`), `tools/sculpt/fit.py`, which makes the body reference of a character fitted to the turnaround (`characters/<name>/reference/body.npz`), and `tools/sculpt/start.py`, which makes the neutral body reference.
- It is not used as a reference for the face. A human face and an anime face differ too much in the size of the eyes, the roundness of the cheeks and the shape of the jaw.

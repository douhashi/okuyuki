# Modeling in code

The single source of truth for how to make each part when surfaces, textures, bones and expressions are made from numbers. The order of the steps and the conditions for moving on are in [`pipeline.md`](pipeline.md).

The coordinate rules are in [2-1. Measuring](pipeline.md#2-1-measuring) (m, the character's left is +x, up is +y, the front is +z). What the references mean is defined in [2. Making the references](pipeline.md#2-making-the-references).

**The numbers in this document are initial values.** They were chosen for a body 1.65 m tall and 6.5 heads tall including the hair. If the size of the body is different, scale them by the ratio, then refine them by looking at the values of the checks. Read the clothes, hair and accessories as examples of how to make each kind. "The first model" and "the second model" are the two characters made earlier with this process. Function and table names that are not in `tools/sculpt/` are the names used in the `build/` of those two models, and you may change them.

Each time you make a part, compare it with the reference from many directions with `ningyo model:check <name> <area>`. What to check in which step is defined in [How a step runs](pipeline.md#how-a-step-runs) and in the table of [3. Modeling](pipeline.md#3-modeling).

## Choosing how to make a surface

The shared tools are in `tools/sculpt/mesh.py`.

| Method | Good for | Function |
|---|---|---|
| Describe a solid with a **distance function**, and turn its surface into a mesh | Things that join smoothly: torso and sleeves, neck, hands, legs, shoes | `sculpt` |
| **Lattice** (line up cross sections and stretch a surface over them) | Tubes, bands and boards: hair, skirt, collar, cuffs, buttons, eyebrows | `lattice` |
| Lift a **flat triangulation** into 3D | Things whose edge lines must match the design sheets exactly: face, eyelashes, the turned-back part of a shirt | Use `triangle` directly |

### Distance functions

Write a function that returns the distance from a point to the surface (positive outside, negative inside). The surface is where the value is 0.

- Use these as parts: rods with changing thickness (`capsule`), ellipsoids (`ellipsoid`), and cross sections at each height (`section` for one cross section, `tube` for a tube that connects "Cross-section tables" below).
- Add smoothly with `smin(a, b, k)`, and carve with `smax(a, -b, k)`. `k` is the width over which the border blends. The values used are 14 mm for shoulder and sleeve, 30 mm for chest and torso, and 0 (`np.minimum`) between fingers so that they do not blend.
- Make the relief of wrinkles and knits by adding small bumps to the distance or subtracting them (`np.exp(-(((s - center) / width) ** 2))`). A height of 1 to 5 mm is enough.
- `sculpt(f, low corner, high corner, h)` makes an even mesh with edges of about `h`. The values used for `h` are 5.8 mm for the torso, 4 mm for the neck, 2 mm for the hands, 10 mm for the legs and 5.2 mm for the shoes. Use a smaller value where the shape is finer.

### Cut edges and thickness

- `clip(m, g)` keeps only the side where `g` is positive. The cut follows the line exactly. If you pass `snap`, vertices near the line are first moved onto the line, which reduces thin triangles. Without it, the edges of collars and hems become jagged.
- `rimmed(m, thickness)` gives thickness to the edge. It splits the normals at the corners, so the outline and the shading come out sharp. Always add it to the edge of cloth.
- Make the right half of the body with `mirrored(m)`. Make only the left, and make separately only what differs between left and right (hair, skirt).

### Cross-section tables

Keep the torso, skirt, shoes, hair and head as **tables of dimensions at each height**. Connect the rows with a curve that does not overshoot (`spline`). To use a table as a distance function, pass it as is to `tube(p, TORSO)`.

```python
TORSO = np.array([
    # height, half width, front, back
    [1.041, 0.1050, 0.0960, -0.0740],
    [1.096, 0.0925, 0.0935, -0.0620],  # waist
    [1.206, 0.1200, 0.0900, -0.0835],
])
```

Copy the tables from the output of `tools/sculpt/measure.py`. For the half width, take the average of the front and back views. For the front and back, take the average of the 2 side views. A row every 2 to 3 cm is enough. Use closer rows only where the direction changes, such as the waist and the hem.
To fix a shape, change only the rows at the heights that show color in the difference images of the checks.

## Bones (`skeleton.py`)

- Build in the same A-pose as the design sheets, with the arms lowered. **Do not move the vertices. Put only the bones into the T-pose when you export** (`t_pose` in `vrm.py`). The shape is not twisted, so the pose with the arms down, which is shown the longest, stays clean.
- The palms face the front in the design sheets, but **build them facing the body (thumbs forward)**. Then the forearm does not twist when it is raised to the T-pose (palms down). For this reason the hands are not compared with the design sheets (`hands` in `art.json`), but with the hand reference. The finger bones also come from the bones of the hand reference (`joints` in `hand_fit.py`).
- Put 3 helper bones in the forearm to share the twist. They take 1/4, 1/2 and 3/4 of the wrist rotation, and a VRM constraint (`VRMC_node_constraint`) moves them. The arm does not collapse into a thin shape when the palm turns over.
- Use the VRM bone names as they are.

## Body and clothes (`body.py`)

Match the body reference (`reference/body.npz`). Check skin by its distance from the reference surface, and clothes by whether the reference pokes out of them. The following is an example of an upper body with a thin jacket over a shirt.

1. **Torso.** Turn the cross-section table into a solid with ellipses that have slightly squared corners (exponent 2.3). For the chest, add a left and a right ellipsoid. For the shoulders, add rods from the base of the neck to the shoulder tips.
2. **Sleeves.** Decide the thickness at each position along the axis from the shoulder to the elbow. For the wrinkles before the elbow, put bumps at positions along the axis, and shift them between the upper and lower sides. Join the sleeves and the torso into one solid. If they are separate surfaces, the armpit tears when the arm is raised.
3. **Push it outside the reference.** Use `Bare` (the distance from the reference surface) and add "3.5 mm outside the reference". The body under the clothes does not poke through. Leave out only the end of the sleeve, so that it fits into the turned-back cuff.
4. **Cut.** Cut at the neckline (a table for the V shape, and an ellipse at the back of the neck), the hem and the cuffs, and add a thickness of 4 mm.
5. **Skin.** Make only the neck and upper chest, and cut away what the clothes hide. Build up the collarbones by 2 mm in the shape of thin rods.
6. **Shirt.** Make it by moving the torso surface 4 mm inward. Keep only what shows through the V and 13 mm under the jacket.
7. **Collar.** Decide 2 lines (the upper edge and the lower edge) that stand at the back of the neck, fold over and come down to the front tips. Stretch a lattice between them. Push out any point that sank into the surface below with `outside`. Extend the back edge to below the neckline of the jacket and lay it along the cloth. If it is too short or floats, a gap shows from behind or below.
8. **Turned-back cuffs and buttons.** Make them with a lattice whose cross section goes all the way around. A cuff near a joint bends with the same spread of weights as the sleeve under it. If it is attached to only one bone, the sleeve comes out through it when it bends. Find the position of the buttons by casting a line from the front onto the surface (`ray`).

- The hem of the jacket and the thickness of the sleeves are fixed only in the 4 views of the turnaround. The diagonal shape is decided by how square the corners of the cross section are (the exponent), so fix it by looking at the diagonal images.
- For trousers and long-sleeved clothes, start from the surface of the body reference moved outward by the cloth thickness. Then the positions of the joints stay right.

Make overlapping cloth in order from the lowest surface, and push the upper cloth out by the distance to the lower cloth. In the reverse order, whichever you fix, the place that sinks in only moves.

### Lower cloth hidden by upper cloth

Even when the upper cloth has the weights of the cloth below it, the two move apart a little when the arm moves, and the lower cloth comes out. Draw the lower cloth in where the upper cloth hides it. The following values are for a short cape over a coat. Use them as a starting point.

- Move the hidden points inward along their normals by up to 13 mm, and always stop 1 mm outside the body.
- Start at the edges of the upper cloth, so that the lower cloth is unchanged where it shows. The depth grows from 0 to its full value between 4 and 28 mm from the front edge, and between 10 and 60 mm from the upper edge. At the hem, let it fade out under the frill.
- Average the depth with the neighbors 12 times, and apply the limit of the body each time. Otherwise a step remains at the border of the hidden area.

### Hands

Match the hand reference (`reference/hand.npz`). The check, `tools/sculpt/hand_check.py`, compares the T-pose and 3 shapes with bent fingers.

- **Decide the size from the body, not from the design sheets.** Make the length from the wrist to the tip of the middle finger 0.092 to 0.101 times the height of the head bone (`hand.length` in `art.json`), and scale the thickness and width by the same ratio. The hands in the turnaround are drawn large with the fingers spread, so if you copy them, the hands stand out too much when the model moves.
- Make the palm from the distance to the reference surface. If you blend rods along the bones, corners and bulges remain at the bases of the fingers.
- Make the fingers as tubes that connect the cross sections of the reference (center and radius) with smooth curves (`BareHand` in `mannequin.py`). The mesh of the reference is coarse, so if you use its distance directly, the corners at the joints are copied.
- Model the fingers slightly spread (`hand.spread`). If a gap is narrower than the grid, jagged scraps like teeth remain between the finger bases. When the bones are raised to the T-pose, the fingers become parallel again.
- Blend widely between the finger bases, and smooth the borders of both the vertices and the weights. Collapse short edges (`tidied` in `mesh.py`). If any one of these is missing, the surface folds over when the fingers bend.
- Include the forearm in the same solid. If the surface is split at the wrist, a step appears when it bends. Make the mesh coarser as it gets farther from the hand.
- For the weights, copy the weights of the hand reference (`BareHand.weights`). Only the forearm uses the weights of the body reference.
- Make the nails as boards laid along the back of the tubes, 0.35 mm above them, facing the same way as the nails of the reference. Put them in a separate node (`Nails`). If they are in the body mesh, the check that each finger is separate counts a nail as another finger. Do not give them an outline. Draw the thin line at the edge in the texture (`nail` in `dress_art.py`). An outline breaks up into dots, and without any line the nails cannot be seen.
- Draw the joint creases only on the side opposite the nails. Make the outline thinner where the next finger is close.

### Skirts

- Make a skirt from a table of cross sections from the waist to the hem and the angles of the pleat folds (`PLEATS`). Make the angles uneven, to match the design sheets. Even spacing looks machine-made.
- In each pleat, up to 84% is the cloth that shows on the outside, and the rest is the fold that goes under the cloth in front of it. Make the depth and the slant of the pleats larger toward the hem.
- Make the inner surface 2 mm inside, with a different material. At the hem, tilt the normals downward, so that an outline also appears under the hem.

### Legs and shoes

- For legs where bare skin or thin tights show, move the surface of the body reference 1 mm outward and use it as is. This gives the most reliable shape. Cut off everything above the waist, because the clothes hide it.
- For boots, blend the cross-section table of the shin with the foot of the body reference inflated by 4 mm. Add the toe and heel with ellipsoids and rods, and put 4 wrinkles at the ankle.
- Make the sole as a board by extruding the outline seen from above, and split it into the toe side and the heel block. Split the surfaces at the corners to keep them sharp. Fill the body of the shoe down to the top of the sole, and do not leave a gap at the arch.

## Hair (`hair.py`)

Split the hair into the following layers.

| Layer | What it does |
|---|---|
| Hair surface (`SURFACE`) | The outer shape of the whole hair. A table of the half width, front and back at each height. It has no mesh. The hair strands are placed on it |
| Side and back surface (`cap`) | One continuous surface from the parting to the hair tips. The bottom is cut into the shape of the tips. A second, smaller surface inside it keeps the scalp from showing through the gaps |
| Hair strands (`lock`) | The strands beside the face and those that make layers. For each strand, decide the points its center passes through and its thickness |
| Bangs (`blade`) | Strands made by placing the left and right edges read from the design sheets directly on a surface along the forehead |

1. Copy `SURFACE` from the turnaround. This decides the outline of the hair.
2. Decide the line of the parting (`parting`). **Start every hair strand at the parting and let it flow to the tip.** If strands gather at the top of the head or start halfway, the hair lines form a herringbone pattern.
3. For the bangs, write **the left and right edges** of each strand as 8 points each, in the coordinates of the face design sheet (`BANGS`). The depth comes from a surface that moves smoothly from the hair surface to just in front of the forehead (`draped`). Overlap neighboring strands with an offset of about 1.2 mm. If you write a center line and a thickness instead, the diagonal flow of the design sheets is lost, and steps show from above.
4. For the sides and back, place the angles of the borders between strands (`EDGE`) unevenly, and vary the height of the tips and the depth of the cuts with random numbers for each strand.
5. Bring the strands that frame the face down from the parting, passing **over** the cut edge of the side surface. If they pass under it, the cut edge shows as a step at the temple. Sink the cut edge itself by 14 mm. Where the edge of a strand sticks out of the outer shape of the hair, move it back onto the outer shape (`onto`). Where it goes under the skin, move it back in front of the skin (`off_skin`).

- A hair strand has the shape of a leaf with a bulging cross section. It is thin at the root, widens in the middle and is pointed at the tip (`widths`). Sink the root slightly below the hair surface.
- Do not make the strands beside the face the same on the left and right. On the side where the bangs are short, pull them back so that the forehead shows. On the long side, bring them forward so that no skin shows between them and the bangs.
- Judge the amount of hair by the skin overlap in the profile. A check of only the outline and the colors does not show in its numbers that hair covers the face.

### Long curls

For a long tail of hair wound in a spiral, place every strand around one center line. The numbers are starting points.

- **Table.** Keep the center (left-right, front-back), the half width and the half depth for each height, with a row every 2.5 to 5 cm. Read them from the front, side and back views.
- **Strands.** Place each strand by its angle around the center and its distance as a ratio of the radius. The angle grows on the way down. Make one turn long at the root (0.6 m) and short at the tip (0.2 m).
- **Tips.** Extend each strand with a curl that gets tighter toward its end. Where the strands come apart, wind only a few of them back, and try the thin ones first. If all of them wind the same way, the tips look stiff, like a rope. If many of the wide ones wind back, the tail looks like a woven basket. Two mixtures that worked: 3 of 9 thin strands wound back at 0.5 to 0.6 times the speed; and 2 of 7 wide strands wound back at 0.9 to 1.0 times the speed, with all thin strands wound the same way and only the curl at the tip reversed in 1 of 3.
- **Weights.** Decide them only from the height, for all strands together. Then the strands keep their places relative to each other when the tail swings. Each bone has the weight 1 in the middle of its section, and changes linearly to the next one. Give the whole curl at a tip the weights of the one height where the curl begins, so that it keeps its round shape.

### Braids

Three strands woven along sine curves look like a row of feathers when the braid is large. Make a braid on the head from round lumps instead. The numbers are starting points.

- Lay 2 rows of lumps side by side, 31 mm apart in each row, and shift one row by half of that distance. A lump has a half width of 11 mm and a half thickness of 9 mm, and is 1.36 times as long as the distance.
- Let each lump run from the outer side to the middle line, and sink its inner end 3 mm under the next lump.
- Lay a thin cord in the groove between the rows if the design sheets show one. Put a dark band under the lumps, so that no gap shows between the braid and the hair beside it.
- For a thin braid that lies on other strands, 3 woven strands are enough. Measure the distance to the surface of the strands below it, smooth that distance along the braid, and lay the braid on it. At a fixed radius, it sinks in here and there and looks broken.

### Tied hair

Instead of the side and back surface, make the following 4 things. The bangs and the strands beside the face are the same as for loose hair.

1. **Pulled surface** (`cap`): Write the hairline all the way around, and connect it to the ring of the knot with arcs, in directions seen from the center of the head. At the hairline, sink it into the skin, and from there let it swell to the outer shape of the hair over 4 to 6 cm. If the rows at the sides sag down slightly, the flow looks pulled back and then up. If only the roots of the rows at the nape move toward the middle along the hairline, they gather into a V shape.
2. **Hair tie**: Wrap it around the ring of the knot. End the edge of the pulled surface and the root of the tail inside the tie. Also close the inside of the ring.
3. **Sideburns**: Cover the temple in front of the ear with a thin strand that hangs down from under the pulled surface. If you lower the hairline in front of the ear instead, the rows pass through the ear. Without sideburns, bare skin shows behind the side strands when seen diagonally from behind.
4. **Tail** (`tail`): Make one closed shape from a center line and a table of thickness, and lay a few strands over it to split the tip. Define the strands by their position along the same center line, and place the swinging bones on the center line.

- To move a strand outside the hair below it, use a surface without grooves as the base, and make the border smooth. If you push it out with a grooved surface, the edges become jagged.
- Give the root of a strand a thickness of 0 and sink it into the hair below. An open cut edge looks like a brown dot.
- Turn the normals at the edges of a strand sideways. If they keep facing outward, the surface that goes around to the back is counted as folded.
- In `face.scalp` of `art.json`, write the height at which the scalp must not show. The check measures the scalp that shows through the gaps, from above, from below and from all around. In `face.temple`, write a height slightly below the top of the ear and a depth behind the outer corner of the eye. Always write these 2 settings together.
- The shadow of the bangs drawn on the face stretches sideways at the temples and becomes a square patch, because the texture is projected from the front. Keep it within 6 cm of the middle.

## Face (`face.py`)

Match the head reference (`reference/head.npz`). Its outline, profile and the positions of the eyes, nose and mouth are already fitted to the design sheets. So copy the shape from the reference, and read only the lines of the eyes, eyebrows and mouth from the design sheets.

### Head shape

Keep it in 2 tables.

- `HEAD`: the half width and the center line of the back, at each height.
- `FRONT`: the depth for height × direction (every 15 degrees from the front to the side).

```sh
ningyo run tools/sculpt/face_table.py characters/<name>/build/art.json characters/<name>/reference/head.npz
```

The template `face.py` takes these 2 tables directly from the head reference, in a shape that is closed all the way to the back (`closed` in `face_table.py`). Fix rows of the received tables only where a mismatch with the design sheets remains.
If you keep the tables by hand, this tool outputs 2 drafts from the cross sections of the head reference. Fix the following by hand.

- The side (90 degrees) and the width above the ears. The design sheets hide them under hair, and the reference has ears there too.
- Above the forehead. Lower it so that it fits under the hair.
- The center line of the back. Place it inside the hair surface.
- Close it all the way around the back. If you leave it open because the hair hides it, the inside of the head shows from behind and below. Narrow the top of the head and the chin tip to one point.

Do not decide the roundness with the formula of an ellipse. An anime face has flat cheeks and turns suddenly just before the temples. With the formula, the outer corners of the eyes were 10 to 13 mm too deep and the cheeks were off by 4 to 11 mm.
Do not put the bumps of the nose and lips in the tables. Add them separately as small bumps (`nose`, `lips`). The nose tip is 13 mm, and no nostril wings are made.

### Reading the lines of the eyes, eyebrows and mouth

![Reading the lines](images/read-lines.webp)

The left is `face.png`. The right is the smile sample laid over the coordinates of `face.png`.

```sh
# The neutral face
ningyo run tools/sculpt/grid.py characters/<name>/design/face.png .tmp/eye.png 1080,920,1480,1280
# An expression sample (top left frame). Choose the scale and offset so that the chin tip and the center of the face line up
ningyo run tools/sculpt/grid.py characters/<name>/design/expressions.png .tmp/happy.png 1080,920,1480,1280 3 3.0534,-31.4,93.7
```

- Change the numbers of the crop range for each design sheet.
- Write the lines in the pixel coordinates of `face.png`. Only `eye_xy` and `mouth_xy` convert them to m. This lets you fix them while looking at the design sheet.
- Copy the eye that is not hidden by hair, and mirror it for the other side. If the left and right eyes are at different heights in the design sheet, bring both to the middle (`TILT`).
- Lines to read for the neutral face: the top and bottom of the eye opening (`UPPER`, `LOWER`), the outside of the lashes (`LASH`), the lower line of the lash band (`BAND`), the eyelid crease (`CREASE`), the center line and thickness of the eyebrows (`BROW`, `BROW_WIDE`) and the mouth (`MOUTH`).
- For the other frames of the expression sample, subtract "frame width × scale" from the horizontal offset to line them up.

### Face surface

- **Cut open** the eyes and the mouth exactly along the lines. Cut in the plane with a triangulation that fixes the edge points, then place it on the head shape. Make the front of the face fine (1.4 mm near the edges, twice that farther away), and make it coarse, 4.5 mm, from the ears back. Keep it as one surface without seams.
- For the lines of the eyebrows and mouth, float separate surfaces 0.7 to 1.3 mm in front of the skin (for the lashes, see "Eyes"). If you draw them on the skin, they stretch with the skin when it moves.
- The mouth line splits into upper and lower parts when the mouth opens. Do not make the thickness in the middle 0. Keep 30% of the thickness at the mouth corners.
- The inside of the mouth has 3 parts: the dark surface at the back, the tongue and the upper teeth. Normally they are hidden behind the closed lips. Make the dark surface a bag that starts from the edge points of the mouth in the skin, and move it as much as the edge. If you only place a board at the back, the inside of the opposite cheek shows from the diagonal.
- Compute the normals of the skin from the head shape, not from the triangles. Where the skin faces the front, move them 75% toward "one plane that faces forward and up". If the shading splits at the bridge of the nose, the face looks scary.
- Remove the outline of the face only at the edges of the eyes and the mouth (with the outline thickness texture).

## Eyes (`face.py`, `face_art.py`)

For the depth and the direction of the surfaces, follow the head reference. For the lines, the size of the iris and the shape of the lashes, follow `face.png`. If you fix the eyes by looking only at the overlap from the front, you will not notice that the iris sinks in from the diagonal. `tools/sculpt/eye_check.py` measures how the eyes look from many directions and the differences from the design sheets.
How the eyes close and the lines for each emotion are in "Expressions".

### Sclera and iris

- Place the sclera and the iris on **the surface of a very large sphere (radius 8 cm) centered on the eye bone**. Put the sclera 0.6 mm behind the iris, and attach only the iris to the eye bone. Wherever the gaze turns, the iris slides on the surface of the same sphere, so it does not sink into the sclera and does not go through a closed eyelid. If you lay them along the surface of the face, they intersect at the gaze limits.
- **Place the center of the sphere so that the sphere lies on the iris surface of the reference.** If the center is above the iris, the iris faces down and moves back, away from the lower eyelid (5 mm in the second model). Then a white gap shows between the iris and the eyelid from above or diagonally. If you move the sphere forward, the eyelids have to stay in front of it too, open and closed (see "Closed eyes" in "Expressions").
- Keep the surface of the sphere at least 1 mm behind the skin everywhere the iris can reach. **Do not model a deep-set eyeball as a solid.** It looks scary, like a doll.
- Bring the edge of the sclera 3.5 mm around behind the eyelid, then bend it forward to the points of the eye edge in the skin. In blinks and in emotions, move it exactly as much as the edge. If you separate it from the edge, a hole shows between them from the diagonal or the side.
- Decide how far the gaze can turn (`look_at` in `vrm.export`) to match the radius of the sphere. With a radius of 8 cm, 6.75 degrees left and right and 4.5 degrees up and down make the iris slide 9.4 mm and 6.3 mm.

### Eyelashes and eyelid crease

- Make the lashes a separate surface. **Attach them to the skin at the edge of the eye, and lift them more the farther they are from it.** If you lift the whole surface by the same amount, skin shows between the lashes and the eye from the diagonal. Let the edge cover the inside of the eye by 0.3 mm.
- For the outer shape, keep corners only at the lash tips, and make the rest a curve through the points you read. If you connect the points with straight lines, it looks angular when shown large.
- For lash tips that go outside the temple, continue the depth with the same slope as before. If you follow the shape of the head, the tips bend backward.
- Do not round the outer corner of the eye. If you do, the eyes look younger than in the design sheet and their outline looks blurred.
- Draw the lower lashes as thin hairs, one by one. Make the line of the eyelid crease thin at both ends, and blur the edge of the redness on the eyelid.

### Iris texture

- Close the bottom of the iris in a round shape above the line of the lower eyelid. If the eyelid cuts it, the bottom looks flat.
- Draw the dark edge, the pupil, the shade at the top, the bright area at the bottom and the highlights at the positions read from the design sheets. Put the highlights on the same side in both eyes.
- On the upper part of the sclera, draw the shadow of the lashes with a curved edge.

## Expressions (lines in `FACES` of `lines.py`, movement in `face.py`)

There are 2 references.

| What to decide | Reference |
|---|---|
| The shapes of the eyebrows, the eyelid lines and the mouth | `expressions.png` of that character |
| How far and over what range the cheeks and jaw move, how the eyelids close, the profile with the mouth open | The expression references (the movement for each expression, stored in `reference/head.npz`) |

Do not copy the mouth shapes of the reference as well. Every character would smile in the same way.
Before you make an expression, look at the movement of the reference in `.tmp/<name>-check/fit-expressions.png`. After you make it, compare them side by side from the front, diagonally, the side and below with `ningyo model:check <name> expressions`.

Make an expression by **moving the position seen from the front (x, y) and placing it on the surface of the head again**. The depth is decided afterwards, so when the eyes close or the mouth opens, the surfaces neither float off the face nor sink into it.

```python
"happy": {"lash": [...], "lid": [...], "low": [...], "brow": [...], "mouth": (127, 1383, 1418, 1418, 1), "cheek": 0.0034},
```

| Item | Meaning |
|---|---|
| `lid`, `low` | The edge lines of the upper and lower eyelids. Without `low`, the lower one does not move |
| `lash` | The lower line of the lash band |
| `brow` | The movement of each point of the eyebrow (pixels). In the second model, the line after the movement itself |
| `mouth` | Half width, mouth corner, upper edge, lower edge, roundness (1 is a closed mouth, 2 is an open mouth) |
| `cheek`, `jaw`, `pucker` | How far the cheeks rise, the jaw drops and the lips push out (m) |

- **Eyelids.** Move the edge points to the line, keep the skin far away still, and connect the area between them like a stretched membrane (Laplace equation, `Lids`). If the movement is weakened only by the distance from the edge, the skin flips at the inner corner of the eye and black fragments appear. When the eye closes fully, the line of the eyelid crease comes down with it.
- **Closed eyes.** Move the upper and lower eyelids to the same line. Do not lower it to the edge of the lower eyelid. Make it a shallow arc that connects the inner and outer corners. Swell the eyelid 1.2 mm forward to make room for the roundness of the iris. That is not enough when the sphere of the iris is moved forward, and the iris goes through the closed eyelid. So `push` in the template `face.py` also keeps the eyelid 0.6 mm in front of the sphere (`LID_ROOM`), over the range the iris reaches at the gaze limits, in every expression with `lid`. It does not change the neutral face. For open eyes, look at the check value "iris in front of the eyelid at the gaze limits". Half-closed eyes are not measured, and the iris can still come through there if the neutral face has too little room, so look at them in images with the gaze at its limits. Shrink the ring at the edge of the sclera to the closing line too.
- **Eyes closed in a smile.** Make the blink an arc that curves downward and the smiling eyes an arc that curves upward, and keep the flicked lashes short. Put the line where the eyelids meet 1.4 mm above the line of the lashes. At the same height, the line of the lower eyelid and the lashes look like a double line. Raise the mouth corners and the cheeks too. Some scenes use only half of this expression, so also check that 50% does not look sleepy.
- **Blinks of one eye.** Do not model them. The export (`tools/sculpt/vrm.py`) splits the blink at the middle of the face into `blinkLeft` and `blinkRight` (the character's own left and right). For this, the blink must not move the middle of the face, such as the bridge of the nose.
- **Lashes.** Define them by the position along the line of the band and the distance from it, and place them again on the line of each expression. In a blink, fold the upper flicked lashes into the band, and show separate lashes that point down (`SPIKES`). If you turn the flicked lashes straight down, the outer corner of the eye splits in two.
- **Jaw.** Do not lower it much. In the reference, only the area around the mouth moves. Even `aa` uses 2.2 mm. When it was lowered 6 mm, the cheeks became hollow.
- **Partial strength.** The shape in between is the result of connecting the start and end points with straight lines. Even when 100% is good, it can break in between, so also look at 5 to 75%.
  - A surface that moves over round skin takes a shortcut and sinks on the way. Move the lashes forward in proportion to the square of the distance they move.
  - Do not sink the overlay copy of the eyebrows on the bangs into the hair, even in an expression where it disappears. It would be cut off on the way, before it comes out. Make it disappear by shrinking its width where it goes out. But if the width becomes 0, the surface is degenerate and the export silently drops it, so leave about 0.1 mm. A shrunk eyebrow easily breaks up at partial strength. If you keep its width while it overlaps the hair and lift it about 2 mm forward, it does not break up, but from the diagonal it shows as a thin shape outside the outline of the face. You cannot have both, so decide from the images which one to keep. For points that overlap the edge of a strand, move them to the same edge in the expressions too, and give the eyebrow on the skin the same point movement (`hair.brow_slides`).
- **Teeth.** Move them along the line of the upper lip. If they stay still, they look square when the mouth opens wide. Place them right behind the lip, and bring both ends around past the mouth corners. If they are away from the lip, their cut ends show from the diagonal.
- **Blush.** Place a transparent surface in front of the skin, and use the VRM expression to show its color only in a smile.
- **Overlap with blinks.** For emotions that move the eyelids (happy, angry, sad, relaxed, surprised), set `overrideBlink` to `blend`. This keeps the eyes from closing twice and flipping, and from staying partly open by the amount they were widened.
- **Overlap with mouth shapes.** For an emotion with an open mouth (surprised), set `overrideMouth` to `blend`. For emotions with a closed mouth, keep `none` so that the mouth moves when the character talks, and do not pucker `ou` and `oh` too much. When the width is less than 10 mm, the mouth looks crushed into a vertical shape.
- **Lift of the mouth line.** Bring the outer edge of the line and the ends at the mouth corners down to just above the skin, and sink the inner edge. If you lift the whole line, the inside of the mouth or the background shows outside the line from the diagonal when the mouth is half open.

## Textures (`face_art.py`, `dress_art.py`, `hair.py`)

The drawing tool is `tools/sculpt/paint.py`. It is a small tool that only fills outlines, draws lines and blurs. The colors and lines are drawn in code. The only places that use pixels of the design sheets are the shading of the cloth and shoes of the first model.

- **Take the colors from the design sheets.** Take the median around fixed points of the design sheets, and decide 3 colors for each part: base, shade and line. Move the shade slightly toward the main color of the character.
- **Draw the lines that follow a shape by calculation.** For knit bands, seams and plackets, find the distance from the 3D position of each pixel and draw. When you fix the shape, the lines follow.
- **Draw the shading and seams of cloth in code, in the coordinates of the turnaround, and project them** (the method of the second model). Draw them on front, back and side sheets, and blend them by the direction of the surface. No pixels of the design sheets are used, so their smears and stretching do not appear.
- For shapes that overlap themselves (hood, shoes, hands), let `xatlas` cut them apart to make the UVs (`Chart.cut`).
- Another method takes the shading of cloth from the pixels of the turnaround (the method of the first model). Keep only the pixels with the color of the cloth, and fill the lines and everything outside the cloth with the nearest cloth color. Blend the front and back by the direction of the surface, and return to the base color where the surface faces sideways. **Do not project onto places the design sheets do not show.** In the armpits and on the soles, the neighboring colors stretch into streaks. Where the texture is stretched, such as the instep, replace it with a smoothed image.
- **Compute the position and normal of each pixel of the UV map before you draw** (`Chart`). The color is decided from the position, so no lines appear at the seams. Fill the pixels outside the surface with the values of the nearest pixel on the surface.
- For parts that are nearly one color, use a band that looks up a color by a value from 0 to 1 (`ramp`). Then the part does not need a texture of its own.
- For the hair, draw a texture for each strand. Layer the color change toward the tip, the flow lines, the shade at the ends and the ring of light at the height of the forehead.
- No outline appears where hair strands intersect. Find the distance from the line of intersection and draw a line in the texture.
- **Do not let the background show through the hair.** On a screen with a transparent background, or where the body turns all the way around, semi-transparent bangs let the background through from the side and look like a hole. To show the eyebrows over the hair, keep the hair opaque and place an overlay copy of the eyebrows along the surface of the bangs. The check value "background seen through hair" watches for this. Look on a dark background too (`BG=#101014 ningyo model:look <name>`).
- Draw the shadow of the bangs on the face texture by moving the same coordinates as the bangs down by 26 pixels. Do not draw it on skin that moves with the eyelids (within 24 mm of the edge of the eye). If you do, the shadow stretches into streaks when the eyes close. If you add the shapes to `hair_shadow` of the template, the skin that moves with the eyelids is excluded.

### Materials (MToon)

They are set for each part in `look` of `build.py`.

| Value | Initial value | Effect |
|---|---|---|
| `shade` | Bright colors (200 to 250) | The color of the shade. It is multiplied with the color of the texture. Move it toward the same tint in every part |
| `shift` | -0.05 to -0.12 | How wide the shade is. The more negative, the wider |
| `toony` | 0.80 to 0.94 | How hard the border of the shade is |
| `outline` | 0.3 to 1.2 mm, and a color | The outline. Use a darker version of the color of the part, not black |
| `line` | A thickness texture | Makes the line thinner at the edges of the eyes and mouth, at the parting and at the hair tips |

- Do not shade the eyes, lashes, eyebrows and mouth (`shift` 1).
- Reduce the thickness of the line at the hair tips. Otherwise the lines of the strands overlap and form a black clump.
- Use a transparent surface only for the blush.

## Weights (`tools/sculpt/mannequin.py`)

- For each vertex of a surface, copy the weights of the 6 nearest points of the reference and smooth them with the neighbors (`Mannequin.weights`). The spread around a joint becomes the same as in the reference.
- **Limit which bones each part may use.** If head or leg bones mix into the jacket, the shoulders move when the head turns.
- The numbers of smoothing passes used are 14 for the torso, 8 for the skin and tights, 3 for the forearms and 20 for the waist of the skirt. More passes make it bend more softly, and fewer passes keep the shape better.
- For the elbow of a sleeve, even a thin one, do not copy from the body reference. Decide how the weight is split between the upper arm and the forearm only from the position along the axis of the sleeve, and change it over 7 cm to each side (`elbowed` in `build.py`). If you copy, it changes over a short distance, the texture on the outside of the bend stretches nearly 3 times, and the lines and shading tear. Use the same method for a forearm hidden in a sleeve. If they are different, skin shows on the inside of the bend. `tools/sculpt/bend_check.py` measures the stretch and how much the lines bend.
- For overlapping cloth (shirt, collar), copy the weights of the cloth below (`worn`). If you compute them separately, the cloth sinks in when the shoulder is raised. Where the upper cloth hides the lower one, also draw the lower one in ([Lower cloth hidden by upper cloth](#lower-cloth-hidden-by-upper-cloth)).
- For a frill sewn to a hem, store at each point its position along the columns of the hem as a decimal number. Blend the weights of the 2 columns beside it linearly. With only the nearest column, the weights change in steps and the folds tear.
- At the crotch of short pants, only the ends do not fully close when the legs are together, and the background shows through from front to back. Put one piece of cloth across the inside, and extend it into the cloth of both legs. If you blend and join the cloth itself, the end of the seam becomes uneven like teeth.
- Where a low step appears during movement, such as the tops of the legs, remove the line with the outline thickness texture. If the line shows, it looks like a crack in the cloth.
- When weights copied from the left and right shoulders meet in the middle of the chest, the cloth folds vertically. Fill the band in the middle smoothly from the values around it.
- Attach the neckline only to the spine bones. If shoulder weights mix in, it folds at the nape when an arm is raised. If neck weights mix in, it shrinks when the head turns.
- For nails and hard accessories (the face of a watch), give the whole part one set of weights. For a band around the arm, copy the weights of the skin below it. With one set, it sinks into the skin when the wrist bends.
- Set the weights **before** you split the surface for the textures. If you smooth after the split, it tears at the seams.

## Swinging parts (spring bones, `swing.py`)

Decide what swings from the design sheets before you make any bone chain. Parts that nobody decided about are left out without anyone noticing.

### Record of the swinging parts

Write `characters/<name>/swing-review.json` in the `weights` step. Look in the design sheets and the accessory samples for each candidate in the table of [Initial values](#initial-values-of-the-springs), and for anything else that hangs or stands free. `weights` and `final` compare the record with the VRM (`tools/model/swing.ts`).

```json
{
  "absent": ["wings"],
  "parts": {
    "fox ears": { "kind": "ears", "from": "face.png", "swing": true, "why": "thin and soft", "springs": ["earLeft", "earRight"], "colliders": [] },
    "cap": { "kind": "other", "from": "turnaround.png, front", "swing": false, "why": "stiff felt" }
  }
}
```

This example is not complete: the check also asks for the candidates it does not mention.

| Item | Meaning |
|---|---|
| `absent` | The ids of the candidates that are not in the drawings. Every other candidate needs a part |
| `parts` | Every part that could swing, also the ones you keep still, under any name |
| `kind` | The id of the candidate, or `other` (such as a skirt) |
| `from` | Where in the drawings the part is |
| `swing`, `why` | Whether it swings, and the reason |
| `springs` | Only if it swings: the names of its bone chains without the numbers at the end. All the springs of the VRM must be in the record |
| `colliders` | Only if it swings: the collider groups that each of these chains touches. `[]` if none. Give chains that touch different groups different names, and write them as separate parts |

- `model:start` does not make this file. A model made before the record existed needs it the next time it goes through `weights` or `final`. Its earlier records stay valid.
- For a removable accessory that swings, make the bone chain and the colliders here, and the surface in the `accessories` step. The chain follows the sample, so prepare the [accessory sample](character-design.md#accessory-samples) before the chain.

Keep these still:

- Hard things (hats, glasses, shoes, metal ornaments). If they bend, they look like rubber. Attach them to one bone. What hangs from them may swing.
- Cloth that lies on the body (tight sleeves, tights, a bodice). It already moves with the weights of the body, and a spring would only push it into the skin.

### Initial values of the springs

| Part (`kind`) | Joints | Stiffness (root → tip) | Gravity | Drag | Collision radius | Colliders |
|---|---|---|---|---|---|---|
| Hair at the sides and back (`hair`) | 3 or 4 | 1.10 → 0.60 | 0.10 | 0.50 | 10 mm | Neck, shoulders |
| Hair beside the face (`hair`) | 3 or 4 | 1.30 → 0.70 | 0.10 | 0.50 | 10 mm | Neck, shoulders |
| Bangs (`hair`) | 3 or 4 | 2.0 → 1.1 | 0.10 | 0.50 | 6 mm | Neck, shoulders |
| Skirt (`other`) | 5 | 0.90 → 0.50 | 0.25 | 0.55 | 22 mm | Thighs, shins, hips |
| Hood, cape (`cape`) * | 5 | As the skirt. A small hood: as the hair at the back | | | | Shoulders, back |
| Animal ears (`ears`) * | 3 | 4.0 → 2.2 | 0 | 0.60 | 6 mm | Standing: none. Drooping: head |
| Wings (`wings`) * | 3 | As the ears | | | | Back |
| Hanging ornament, tassel, earring (`pendant`) | 3 | 0.35 → 0.25 | 0.05 | 0.20 | 5 mm. Beside the head, 10 mm | What it hangs against: hips, or head and neck |
| Necklace (`necklace`) * | 3 | As the hanging ornament | | | | Chest |
| Tail (`tail`) | 8 | 0.38 → 0.16 | 0 | 0.20 | Half its thickness | Legs |
| Ribbon, cord (`ribbon`) | 4 | 0.70 → 0.50 | 0.02 | 0.35 | 10 mm | None. If it reaches the body, hips or chest |

`*`: a starting point that no character has used yet. The others come from characters made with these tools. The ears, and the ornament beside the head, were tried on the template with shaking, nodding and tilting of the head, and did not sink into it.

- The last joint only marks the end of the tip. Its own values are not used.
- The radius must cover half the thickness of the part and how far the collider lies inside the surface. An ornament 7 mm thick beside the head, with a radius of 5 mm, sank 3 mm into the hair where the colliders were up to 13 mm inside it. Follow the head with several capsules instead of 1 or 2 spheres.
- Hair: 8 chains at the sides and back, and one for each strand of the bangs and beside the face.
- Skirt: 16 bone chains, one every 22.5 degrees, from the waist to the hem. With 10, the legs come out between them. Name them in the order around the hem, with a number at the end (`skirt` in [Which check covers what](pipeline.md#which-check-covers-what)).
- Split the weights of the surface between the 2 bone chains closest in direction (`spread`). If you attach it to only one, it looks folded at the border between bone chains.
- For a tail of hair tied high, use a stiffness of 1.5 and include the head in the colliders (because it is one bone chain and its root is away from the head). Give the overlay copy of the eyebrows on the bangs the same weights as the bangs.
- Make the colliders slightly thinner than the real body, and place them inside the surface. Do not include the head and arms in the colliders for loose hair. With the head, the strands jump. With the arms, the hair is knocked away every time a hand moves.

### What the springs cannot prevent

Only the joints stay out of the colliders, each as a ball of its collision radius. So these still happen, and the automated tests do not show all of them. Look for them in the images of the motions.

- Swinging parts go through each other, such as hair through a ribbon. Keep them apart in the shape, or keep one of them still.
- The surface sinks in between two joints or two bone chains. Add joints or chains, or make the radius larger.
- An arm or a leg goes into a part that does not touch it, or that cannot move away fast enough or is held between two colliders. Fix the shape or the motion ([When the peak pokes through](motion.md#when-the-peak-pokes-through)).

## Accessories (`accessories.py`)

Match the accessory sample (`design/accessory-<accessory>.png`). If there is none, prepare it first ([requirements](character-design.md#accessory-samples)). `tools/sculpt/accessory_check.py` measures the errors in shape, color and pattern for each direction.

- Make every part you can see in the sample (the fitting at the base, clasp, knob, holes) as a separate shape. If you settle for a flat board or a single circle, people cannot tell what it is up close.
- Keep the triangle count of all the accessories together below 11,000 (`<name>.test.ts` fails otherwise). The triangle count of `sculpt` is about "surface area ÷ (0.43 × `h` squared)". A hair clip 5 cm long made with `h` 0.45 mm has about 10,000 triangles.
- Bevel or round the edges, and measure the thickness from the side frame of the sample. If you match only the front view, it looks like a board from the diagonal.
- Draw lines thinner than 0.5 mm in the texture instead of making them shapes. For the shading of large surfaces, put only the shading levels drawn in the sample into the texture.
- If the accessory swings, its bone chain is already there from the `weights` step ([Record of the swinging parts](#record-of-the-swinging-parts)). Give the surface the weights of that chain.
- Start the node names with `Accessory` (`AccessoryRibbon`). The viewer uses this name to put them on and take them off.
- Use materials separate from those of the body. If they share a material, a part remains when the accessory is taken off.
- Decide the position from the direction and height on the hair surface (`hair.at`). When you fix the shape of the hair, the accessory follows.

## Export (`tools/sculpt/vrm.py`)

- Split the nodes into `Face`, `Hair`, `BodyMesh`, `Nails` and `Accessory…`. The automated tests tell the parts apart by these names.
- The bones have no rotation, only their positions in the T-pose. The difference from the pose of the design sheets is stored in `inverseBindMatrices`.
- If the design sheets draw the toes turned outward, pass that angle to `toes` of `export`. For wide shoes, open the legs slightly with `legs`. If you do not pass them, the left and right heels overlap in motions that bring the feet together.
- Keep the 4 largest weights. For expressions, write only the vertices that move (this makes the file smaller).
- The name, the model version, the authors and the terms of use go into `meta`. Except for the name, `tools/sculpt/terms.py` reads them from the following settings. Decide redistribution and the other permissions to match the rights to the design sheets ([Rights and terms of use](pipeline.md#rights-and-terms-of-use)).

| Setting | What it contains |
|---|---|
| `characters/vrm-meta.json` | The values shared by all characters |
| `characters/<name>/vrm-meta.json` | Only the items that differ for that character. It is optional. Only the items written there replace the shared values |

The format is JSON with the following items. The names and choices are the same as in `meta` of VRM 1.0. Except for `generator`, if the two files together do not provide every item, `build.py` stops before modeling. There are no default values.

| Item | Value |
|---|---|
| `version` | A non-empty string for the version of this model. Raise it when you change the shape or textures and distribute the model again. Write it in `characters/<name>/vrm-meta.json` |
| `generator` | The name of whoever made the exported file. Optional. It can be written only in `characters/vrm-meta.json`. The VRM gets `<generator> sculpt`, and the VRMA of a motion gets `<generator>`. Without it, `ningyo` is used |
| `authors` | An array of the names of the authors |
| `licenseUrl` | The URL of the license. Only `https://vrm.dev/licenses/1.0/` can be used. The viewer and the capture tools refuse to load a VRM with any other URL, so the build stops before modeling |
| `avatarPermission` | `onlyAuthor`, `onlySeparatelyLicensedPerson`, `everyone` |
| `commercialUsage` | `personalNonProfit`, `personalProfit`, `corporation` |
| `creditNotation` | `required`, `unnecessary` |
| `modification` | `prohibited`, `allowModification`, `allowModificationRedistribution` |
| `allowExcessivelyViolentUsage`, `allowExcessivelySexualUsage`, `allowPoliticalOrReligiousUsage`, `allowAntisocialOrHateUsage`, `allowRedistribution` | `true`, `false` |

## Troubleshooting

| What you see | Cause and fix |
|---|---|
| Black fragments at the outer corner of the eye or the edge of the mouth | An expression flips the surface, and the back of the outline shows. Look at how the eyelids are connected. It appears in the check value "area flipped by an expression" |
| The lines of the hair form a herringbone pattern | The hair strands do not follow the flow from the parting to the tips |
| Dark triangles appear on a hair strand | The rows of the strand fold over, and the outline at the back comes out to the front. When a process moves vertices, let it weaken smoothly to 0 at the ends of its range. It appears in the check value "folded hair strand area" |
| The hair tips become a black clump | The outlines of the strands overlap. Make them thinner at the tips with the thickness texture |
| A cut edge is jagged | Pass `snap` to `clip` to move vertices onto the edge |
| Lines appear at texture seams | Extend the color to the pixels outside the surface. Decide the color from the position, not from the UV |
| Holes or black bands show only from the side or below | The surface ends partway (the back of the head, the inner corner of the eye, under the collar). Extend it to where it is hidden, or bend it forward to close it |
| The sleeve comes out through the turned-back cuff when the elbow bends | The cuff is attached to only one bone. Give it the same spread of weights as the sleeve |
| The armpit tears when the arm is raised | The torso and the sleeve are separate surfaces. Make them one solid |
| From the diagonal, the face looks flat or the eyes look sunken | The depth was decided only from the front design sheet. Look at the values and images for each direction in `ningyo model:check <name> head` |
| The neck is too thick or too thin | The design sheets do not show it, because the collar and hair hide it. Compare it with the reference |
| Skin appears as dots on the clothes | The body pokes through. Cut away the hidden skin, or push the clothes outside the reference |
| The file changes every time you rebuild | The random seed is not fixed, or a process has an undefined order (sets, the order of parallel processing). `ningyo model:build <name> --fresh` prints the names of the parts that come out different |

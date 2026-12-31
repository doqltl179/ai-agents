# Head And Face

The numbers were measured on popular stylized avatars. The unit is the distance between the two pupils, so that heads of any size compare. The values of «Proportions» led to the approved woman; a man differs per [male.md](male.md), and [female.md](female.md) shows both next to each other.

## Order
1. Draw lines first, in 3D: the profile from the forehead to the neck, the line where the front of the face turns to the side, the jaw line from the chin to behind the ear, and the outlines of eyes and mouth.
2. Lay faces through these lines, with closed rings around the eyes, the mouth, and the nose. Do not blend spheres or stack cross-sections: that leaves cheeks and jaw without a place where the surface turns.
3. Compare with a reference: same pupil distance, same height of the eyes, both bald and gray, outlines on top of each other. Align front and back by the forehead, not by the bangs. An equal pupil distance hides eyes that stand too far apart; the table has a measure of its own for that.
4. Draw a new shape for the eyes, the nose, or the mouth as lines over a render of the head before you model it. When several shapes are possible, let the user choose between drawings.

## Proportions

| Measure | Start |
|---|---|
| Eyes to chin | 0.9 to 1.1 |
| Width of the iris | 0.28 to 0.39; near 0.5 the face looks childish |
| Width of an open eye | 0.5 to 0.6 |
| Between the inner corners of the eyes | At most one eye with its lashes; at 1.2 the face looked like a fish |
| Tip of the nose below the eyes | 0.45 to 0.55 |
| Forehead, eyebrow to hairline | Less than eyebrow to the tip of the nose |
| Mouth, from the eyes down to the chin | 60 to 66% of the way |
| Face width 0.8 below the eyes | 1.3 to 1.4 |

Eyes that move take lashes, brows, crease, and painted shade along. They leave a dent in the far outline at 25 to 40 degrees; fill it up to the outline from before.

After any change to the size of the head, compare the whole body again («Shape» in [body.md](body.md)).

## Faults To Look For

| Where | Check |
|---|---|
| 25 to 65 degrees, far side | The outline goes in at the eye, out at the cheek beside the mouth, and turns below it. This is the view that front and side views miss |
| 90 degrees | Below the lower lip the outline goes in before the chin; the tip of the nose stands clear of the forehead line; the chin ends behind the lower lip: 1 to 2 mm on a man, about 1 cm on the approved woman, whose line runs back from the lip. Further in, the mouth seems to stick out. When a chin looks too strong, raise and round its flat underside and leave its front |
| 90 degrees, nose | Forehead, then in between the eyes, then out to the tip, with a slightly hollow bridge. For a higher nose, move the root in as well (0.6 cm behind the forehead was right); a bridge pushed forward as a whole ended up in front of the forehead and was rejected, and a straight one lets the tip droop |
| 90 degrees, eyes | Each lid line is one curve. An S-bend from a few straight pieces shows only here |
| Mouth, close up in gray | No raised plate around the lips, no gap between them, and level corners on a neutral face |
| 65, 90, and 120 degrees, hair hidden | The jaw line runs in one curve from the chin to behind the ear and on into the neck, without a hook or a second line. At 32 degrees, the front of the neck shows no notch below the chin |
| Front | The space between the outer corner of the eye and the edge of the face is narrow; the ears are visible and about as tall as eyebrow to the tip of the nose |
| Above and below | The skull is round without corners, the face is not a flat plate |
| Front, bald | The crown closes like half a ball, and the skull is widest at 0.45 to 0.6 of the way from the chin to its top. A crown that comes to a point with the widest place at the eyes looks like an egg; more width without the round crown looks like a box. Look at 30, 60, 120, and 150 degrees too: there, up to 5% of half the width inside the circle was accepted, and 8% looked pointed. Measure it on every new head; the fault comes back |
| 90 degrees, bald | A circle fits from the forehead over the crown to the back of the head within 3%. From there into the neck the outline is one line that you draw, not what the neck leaves over, or it breaks like a shelf |

## Uneven Surface
- Ripples appear where two local changes meet, such as the eye corner, the ear, and the jaw line, each moved on its own: beside the cheekbone, in front of the ear, and where the jaw runs into the neck. Paint hides them; look at 65, 90, and 120 degrees and from below, bald, with `--clay` in several lights and with `--stripes`.
- Remove only waves shorter than a chosen length (about 5 cm on the cheek and 3 cm at the jaw, at human size) and keep the large shape. Leave the rims of eyes, mouth, and ears out of the calculation, or their sharp turns spread into the skin. Averaging each point with its neighbors shrinks the face instead.
- Where many points lie close together, such as below the ear, smoothing keeps the lump. Leave these points out, lay one smooth surface through the ring of skin around them, put them on it, and take their normals from it.
- Move points only along their normals, so that the paint does not slide, and compare the outlines before and after: a millimeter or two is enough.

## Eyes
- The upper lid is rather flat and covers the top of the iris, up to a third of it. An iris that is visible all around looks startled.
- Expression comes from the height and the lines of the lids, not from the width. For a sly or calm look, lower the middle of the upper lid and raise the outer part of the lower lid; the upper lid alone looks sleepy. Do not flatten the iris with it.
- The pupil is round or a little higher than wide, and close in color to the iris.
- The band of the upper lashes follows the eye and bends down at the outer corner. Vary its width, not its strength of color; leave the inner corner without a line.
- Lashes stand in clumps, long and short in turn, lie along the band, and lift only at the tip. Measure their length along the skin. Evenly spaced upright ones look like thorns.
- The inner side of the lash band reaches back far enough to hide the edge of the eye opening from the side.
- The lower lash line starts beside the inner corner and grows steadily to the outer one (0.05 to 0.2 cm at human size). It has to be wider than one pixel in a picture of the whole face. Several lines below the eye look like wrinkles.
- Keep eyebrows and lid crease close to the eye.

## Expression
Model a neutral face unless the user asks for another. Eyes, eyebrows, and mouth must say the same thing: sly eyes over a blank mouth look wrong without the viewer knowing why.

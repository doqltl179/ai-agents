# Head And Face

The numbers were measured on popular stylized avatars. The unit is the distance between the two pupils, so that heads of any size compare. The values of «Proportions» led to the approved woman; a man differs per [male.md](male.md), and [female.md](female.md) shows both next to each other. [measure_base.py](measure_base.py) holds the accepted ranges for a woman, a man, a child, and a chibi, and compares any model with them.

## Order
Outline, skull, eyes, brows, nose, mouth, and ears are separate parts, per «The Parts Of A Face» in [tools.md](tools.md): make, show, and correct each on its own, and check that the others are still what they were. A value, line, or brush that moves two of them at once has to be split first. Separate does not mean independent: the eye opening lies on the approved surface of the face, lash band and crease run along its lids, and the eyebrow stands above these, per «Eyes» in [made-from.md](made-from.md).

With an approved base, move its points with smooth functions of their place, a little at several places: cheeks, jaw, chin, length, nose, mouth. One large change makes a fault, and most of the other person comes from eyes, eyebrows, hair, and figure. Then go on with «Faults To Look For».

Without a base, a script builds the head from lines:

1. Draw the lines first, in 3D and for the left half: the profile from the forehead to the neck, the outline of the skull from the front and from the side, the line where the front of the face turns to the side, the jaw line from the chin to behind the ear, and the outlines of eyes and mouth. Take their places from «Proportions» and from the outlines of a reference.
2. Lay the smoothest surface through them: for each direction from the middle of the head one distance, chosen so that the surface bends as little as it can and still passes through the lines. Nose, lips, and ears come onto it as shapes of their own. Do not blend spheres or stack cross-sections: that leaves cheeks and jaw without a place where the surface turns.
3. Lay faces on this surface, with closed rings around the eyes, the mouth, the nose, and the ears, and a wall behind the edge of the eye opening. Keep the order of the points the same in every version: then two versions compare point by point, and UVs, paint, and expressions carry over.
4. Compare with a reference: same pupil distance, same height of the eyes, both bald and gray, outlines on top of each other. Align front and back by the forehead, not by the bangs. An equal pupil distance hides eyes that stand too far apart; the table has a measure of its own for that.
5. Draw a new shape for the nose or the mouth as lines over a render of the head before you model it. When several shapes are possible, let the user choose between drawings. Eyes have a stage of their own: «Choose The Eyes».

## Proportions

| Measure | Start |
|---|---|
| Eyes to chin | 0.9 to 1.1 |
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
| 90 degrees, bald | A circle fits from the hairline over the crown to the back of the head within 3%. The back neither stands out nor is cut off: «skull from front to back / crown above the eyes» of `measure_base.py`, and point 5 of «The Parts Of A Face» in [tools.md](tools.md). From there into the neck the outline is one line that you draw, not what the neck leaves over, or it breaks like a shelf |

## Uneven Surface
- Ripples appear where two local changes meet, such as the eye corner, the ear, and the jaw line, each moved on its own: beside the cheekbone, in front of the ear, and where the jaw runs into the neck. Paint hides them; look at 65, 90, and 120 degrees and from below, bald, with `--clay` in several lights and with `--stripes`.
- Remove only waves shorter than a chosen length (about 5 cm on the cheek and 3 cm at the jaw, at human size) and keep the large shape. Leave the rims of eyes, mouth, and ears out of the calculation, or their sharp turns spread into the skin. Averaging each point with its neighbors shrinks the face instead.
- Where many points lie close together, such as below the ear, smoothing keeps the lump. Leave these points out, lay one smooth surface through the ring of skin around them, put them on it, and take their normals from it.
- Move points only along their normals, so that the paint does not slide, and compare the outlines before and after: a millimeter or two is enough.

## Eyes
- The upper lid is rather flat and covers the top of the iris: about 40% of it on a woman and a child, a third on a chibi, a quarter on a man. The lower lid touches the iris. An iris that is visible all around looks startled.
- Expression comes from the height and the lines of the lids, not from the width. For a sly or calm look, lower the middle of the upper lid and raise the outer part of the lower lid; the upper lid alone looks sleepy. Do not flatten the iris with it.
- The pupil is round or a little higher than wide, and close in color to the iris.
- The band of the upper lashes follows the eye and bends down at the outer corner. Vary its width, not its strength of color; leave the inner corner without a line.
- Lashes stand in clumps, long and short in turn, lie along the band, and lift only at the tip. Measure their length along the skin. Evenly spaced upright ones look like thorns.
- The inner side of the lash band reaches back far enough to hide the edge of the eye opening from the side.
- The lower lash line starts beside the inner corner and grows steadily to the outer one (0.05 to 0.2 cm at human size). It has to be wider than one pixel in a picture of the whole face. Several lines below the eye look like wrinkles.
- Keep eyebrows and lid crease close to the eye.

## Choose The Eyes
The stage `eyes`. It comes when the head is approved, and before the body, hair, or expressions.

1. Start from eyes that the user approved on a face of the same sex and age, when there are any, or else from a reference that you measured: height to width, slant, how much of the iris each lid hides, the gap between the irises. When the design is a picture, measure its eyes.
2. Another character needs another kind of eye, not the same one with another slant or height: then all eyes of a user look alike. The line of the upper lid, the lashes, the crease, the eyebrow, and the iris each have a shape of their own in every kind. Draw the kinds as plain lines over the gray face first, and let the user choose between the drawings. Painted eyes in which all of these were changed at once looked strange beside the approved ones, and nobody could say why.
3. Paint the chosen one in two or three versions that differ in one thing with a name: a calmer upper lid, a wider iris, or eyes closer together. Change one thing at a time from then on, also when something looks off.
4. Measure. The gap between the visible irises decides whether eyes look too far apart, not the gap between the corners: 0.53 to 0.62 was accepted on a woman, 0.70 to 0.80 on a man, whose irises are smaller, and 0.50 to 0.58 on a child and a chibi. A version whose corners were right and whose irises were not was called too far apart. Much white beside or below the iris makes it worse, and looks startled.
5. Show all versions in one picture: the whole bald face, painted, from the front, 45, and 90 degrees, below an approved face of the same kind. Look at the front once at a height of 200 pixels yourself; most people see the eyes at that size. Close-ups of an eye mislead: it has to fit the face.
6. The user chooses, or names what is wrong with each. Afterwards, the eyes stay as they are, and everything later is fitted to them.

The eyes of a child and a chibi were approved on girls only. For a boy, show more versions and expect more rounds.

## Expression
Model a neutral face unless the user asks for another. For a mouth that smiles faintly all the time, lift its corners by about 0.035, or one of them for a smirk; 0.02 cannot be seen on the whole figure. Expressions come later. Eyes, eyebrows, and mouth must say the same thing: sly eyes over a blank mouth look wrong without the viewer knowing why.

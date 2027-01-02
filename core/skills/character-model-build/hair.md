# Hair

Hair is judged by its large shape first. Strands, color, and gloss on a rejected shape are lost work. On a man, «Hair» in [male.md](male.md) holds as well.

## Order
1. Ask for a photo or a named style. Do not carry over the last style without asking.
2. Large shape: the outline from all sides, first in black (`--silhouette` of [render_views.py](render_views.py)) and then in gray, the parting, the bangs, where the ends fall. Show it (stage `hair:shape`).
3. Build it in layers, each a piece of its own, and look at each in gray before the next: a base that carries the volume and the hairline; the layer closest to the scalp (nape, back, sides, top), which has to look like a haircut already; then the bangs and the details. Hair cut out of one surface in one go was rejected.
4. Middle shapes: broad folds inside each layer. Then a few loose strands. Show it.
5. Paint, per [paint.md](paint.md).

What each layer takes from the skull, the face, and the clothes: «Hair» in [made-from.md](made-from.md).

## How To Build It
- Do not fill a head with hair from a table of values in one go, per «What Has To Be Made By Hand» in [tools.md](tools.md). Work out one sheet, such as the bangs, until it stands up to approved hair beside it, and show it. Then build the others like it.
- Build broad sheets, each a few guide curves joined into one surface that runs from the parting to the ends, with shallow folds across it. Split a sheet into strands only near its ends, and let the strands share their points above the split.
- Do not build it from closed, swollen locks, from one shell with grooves, or from hundreds of thin strands. These read as clumps, a helmet, and wire.
- Cut the ends like scissors do: blunt or slightly slanted, at uneven widths and depths. Ends that all run to a point look like spikes, and even ones like a saw. Long loose strands and a tied tail do taper, each by its own amount and split at its own height, with long, fine painted hairs at the end.
- On short hair, let a strand keep about 40% of its width at the end of its mesh, and cut that end into thick and thin hairs of uneven depth in the alpha of the texture, one step darker than the rest. The cut shortens the hair: let the bangs down by as much. Smooth cones at the ends were the clearest difference from a good model.
- Raise the middle of each strand, so that its thickness shows in gray, and mix widths, for example 1 and 0.5. An upper layer stays above the lower one all the way to its end.
- Use separate layers: outer hair, neck, upper layer to ear height, side hair, bangs, and three to six loose strands. Keep about 0.4 cm between layers at human size; closer layers cut through each other and the edge between them becomes ragged. Put more points at a lifted edge.
- Keep the roots close to the skull and give volume from the cheeks to the ends. Hair pressed on everywhere becomes a bell, and hair lifted at the roots floats. When it seems to float, measure its distance to the skin: on short hair, 3.4 cm at the crown and 1.7 cm at the ends looked like a cap; 1.0 to 1.4 cm at the crown, at most 1.2 cm at the nape, and 0.4 to 0.6 cm at the tips of the bangs were accepted.
- Side hair covers the edge of the cheeks. A face that is open to both sides looks wide.
- Where two sheets meet, give the points along the edge the same places, or lift one clearly above the other. A slight overlap cuts through itself in a wavy line.
- Hair that is combed back and tied shows the whole hairline. Lift the edge of the sheet 1 to 5 mm off the skin, let its last 2 mm run into the color of the skin, and add short hairs only; long ones look like a tear. Give the combed folds uneven widths and heights, or the head looks like a pumpkin.
- Keep the crown as broad and flat as the skull below it, and the combed sheet lower than the roots of the bangs, or a peak stands out from the front. Use more rows where a tail or the back of the head bends sharply.
- Spend about a sixth of the vertex limit on hair.
- A tip color far from the main color marks the end of every strand, most of all on waved hair. When the ends look frayed, bring the two colors closer before you change the cut.
- "Neat" means fewer ends and one direction, not less hair. When the user asks for another hairstyle, change at least two of outline, length, and how much of the forehead shows, or they will see no change.

## Long Loose Hair
No hair that falls loose past the shoulders has been approved yet; one was rejected. Take this as a start, and make a trial first, per «First Time» in [design-picture.md](design-picture.md).

- Decide for each section where it goes: down the back, or over the shoulder and down the chest. Let none end half way or stand out over the arm like a tent.
- Draw the outline from behind and from the side as one line each. From the widest place of the head it falls nearly straight to the shoulders and lies on them. From the side it runs from the back of the head to the shoulder blades and does not follow the neck inwards. The rejected hair went in at the neck and then spread like a cape.
- A long length does not excuse the crown: the rejected one had a flat top with corners above the temples, seen in black from the front and behind.
- Give the length a few broad locks of different width that overlap, turn a little, and end at different heights. A curtain of equal strips side by side looks like corrugated sheet, above all from behind. A few single strands may leave the outline.
- Look at the locks beside the face from the front as well. Their broad side faced sideways in the rejected hair, so the front showed only edges, thin as wire.
- It lies on what is worn. Approve the head, the outline, and the length over the bare body, with the arms hanging. After the top and the coat are approved in step 6, or at once on a model that is already dressed, lay the part below the collar on them, as the piece `hair:length`, and show it. Until then it is a rough outline without locks.
- Collar and neck stay visible where the design shows them, and neither side covers the arm.

## Faults To Look For
- The silhouette from 0, 45, 90, 135, and 180 degrees and from above: no corner, dent, or bump, with accessories hidden. In black, short hair must not look like a mushroom: its widest place at most 1.25 times as wide as the hair and head at the ears (1.5 was rejected), and ends at different heights in front, at the sides, and behind. Look at the crown from close above too: gloss of even length and height looks like a string of beads only from there, and gloss in separate patches looks like chipped paint.
- Skin or scalp showing between layers when seen from above and behind.
- Hair that cuts through lashes, eyebrows, or collar: count it with `--apart` of [check_model.py](check_model.py). The ears belong to the head, which a scalp cap touches on purpose: name only the loose layers for that pair (`--apart "Head:Hair_Bangs"`), not `Hair_*`.
- Hair in another color that peeks out beside the face or the ears looks like a stain. Keep an inner color to the nape.
- A saw or a wave along an edge: find out first whether the mesh or the painted picture makes it.
- After the skull, ears, or face width changed: move only the hair that touches, by as much as the skin below it moved, and compare the silhouette with the approved one.

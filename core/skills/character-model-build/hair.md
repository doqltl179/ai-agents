# Hair

Hair is judged by its large shape first. Strands, color, and gloss on a rejected shape are lost work.

## Order
1. Ask for a photo or a named style. Do not carry over the last style without asking.
2. Large shape in gray: the outline from all sides, the parting, the bangs, where the ends fall. Show it.
3. Middle shapes: broad folds inside each layer. Then a few loose strands. Show it.
4. Paint, per [paint.md](paint.md).

## How To Build It
- Build broad sheets, each a few guide curves joined into one surface that runs from the parting to the ends, with shallow folds across it. Split a sheet into strands only near its ends, and let the strands share their points above the split.
- Do not build it from closed, swollen locks, from one shell with grooves, or from hundreds of thin strands. These read as clumps, a helmet, and wire.
- Cut the ends like scissors do: blunt or slightly slanted, at uneven widths and depths. Ends that all run to a point look like spikes, and even ones like a saw.
- Use separate layers: outer hair, neck, upper layer to ear height, side hair, bangs, and three to six loose strands. Keep about 0.4 cm between layers at human size; closer layers cut through each other and the edge between them becomes ragged. Put more points at a lifted edge.
- Keep the roots close to the skull and give volume from the cheeks to the ends. Hair pressed on everywhere becomes a bell, and hair lifted at the roots floats.
- Side hair covers the edge of the cheeks. A face that is open to both sides looks wide.
- Spend about a sixth of the vertex limit on hair.

## Faults To Look For
- The silhouette from 0, 45, 90, 135, and 180 degrees and from above: no corner, dent, or bump, with accessories hidden.
- Skin or scalp showing between layers when seen from above and behind.
- Hair that cuts through lashes, eyebrows, or collar: count it with `--apart` of [check_model.py](check_model.py). The ears belong to the head, which a scalp cap touches on purpose: name only the loose layers for that pair (`--apart "Head:Hair_Bangs"`), not `Hair_*`.
- After the skull, ears, or face width changed: move only the hair that touches, and compare the silhouette with the approved one.

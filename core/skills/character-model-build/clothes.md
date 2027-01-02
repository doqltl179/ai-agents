# Clothes

For step 6 of [SKILL.md](SKILL.md). Centimeters are for an adult body; they come from two outfits, each with a coat that comes off. What each garment hangs on and what to measure there: «Clothes» in [made-from.md](made-from.md). No hood, loose sweatshirt, or pleated skirt has been approved yet: what is said about them comes from rejected ones and one trial, so make a trial first, per «First Time» in [design-picture.md](design-picture.md). When a man gets the clothes of a woman, add «Clothes Taken From A Female Version» in [male.md](male.md).

## Order
1. Who wears it: start on the approved bare body, since it decides the size and the fall of every garment. A fault of the body shows through every garment. Shoulders squared for an old jacket made a knitted top stand up, and a dip between collarbone and breast showed in the side view of the top. Repair that in the body, after the user agreed, and not in each garment.
2. Agree on the design, then on the list of pieces: top, bottom, and shoes; when they fit the design, socks, gloves, coat, and hat; and as accents something at the wrist, ear, or hair, a tattoo, nails, or make-up.
3. Make one piece at a time in the order in which it is put on: top, bottom, coat, shoes, accents. Each piece is a whole garment, including what a later piece will cover, and an object of its own that can be switched on and off. Its script measures the body and the finished pieces below it, and the check «Does It Follow» in made-from.md holds for it.
4. Work out the first piece until it stands up to an approved garment beside it. Do not make a whole wardrobe from a table of values, per «What Has To Be Made By Hand» in [tools.md](tools.md). Show each piece in gray and wait for the verdict before the next one.
5. Keep the whole pieces, also after they are painted, in a file of their own. Covered parts are cut away only when an outfit is joined for a lighter version, which the skill `vrchat-avatar-build` does if the catalog lists it.

With the coat on or off, the same top has to be seen. Never put a second or shortened top below a coat: its ribs and folds differ, and the user saw it at once. When only the coat was approved, make a whole top first and fit the coat to it.

## Shape
| Cloth | How it gets its shape |
|---|---|
| Knitwear, tight or loose, but not sweatshirts | Take over the flow of the faces of the body and lift it off. Around each height the outline is convex, so that it spans the gap between the breasts and the spine. Below the widest place it falls nearly straight. Draw only a few wide folds |
| Trousers | The same from the hips, measured over the body together with the top that is tucked in, but without the folded inside of its hem |
| Jackets and coats | Flat pieces placed around the body, dropped onto it by a cloth simulation, then frozen and cleaned |
| Cloth that gathers at a band, such as cargo trousers at the ankle | Hold the waistband and the hem band, and let a simulation pile up the extra length between them. Put a rounded collider right above the hem band and start with the cloth more than 1 cm outside it, or the cloth slips into the band and leaves a hole. Rings of folds drawn by hand looked like a balloon |
| Loose sweatshirts and hoodies | The two rows above together: flat pieces and a simulation, with cloth that piles up above the bands of sleeve and hem. In black, the outline shows it: the sleeve hangs over its band in uneven bumps. A smooth outline looks inflated, whatever is painted on it |
| Hoods | A garment piece of its own with an outside, a lining, and a rounded edge. Lying down, it starts close around the neck, meets at the front, and falls over the upper back. The rejected one stood away from the neck all around, like a swimming ring |
| Pleated skirts | Each pleat is shape: a flat front and a fold that goes under the next one, so that the hem runs in steps. The number comes from the design, the width from the girth of waist and hips, as said below. Fit the pattern of the cloth to each pleat laid flat |

- Knitwear from a simulation came out crinkled and clung to the breasts. Cloth that is only pushed outwards from the body, without the convex outline, keeps the shape of the body and hangs from nothing.
- The cloth of one pleat has the same length from the band to the hem: its share of the hips plus twice the depth of the fold. At the waist more of it is folded away; below the hips, where the skirt gets wider, the pleat stands up by what is left over, and only as far as there is room to the body. Choose the fold so that all the cloth is at most three times as long as the band, or the folds lie in more than three layers there and cut through each other. Let the skirt widen slowly from a little above the hips; a sudden start shows as a corner. In a trial made this way, band, hips, and hem came from the body with seven values, and followed it by 100 to 105%; the user has not judged it yet.
- Take the theme from the brief into the cut: seams, hems, closures, and one accent. Detail comes from tailoring, not from more accessories.
- Draw folds as lines and turn them into displacement: ridges with one steep and one soft side, where cloth is pulled (elbow, waist, crotch, knee) and where it piles up (sleeve end, trouser hem). Evenly spaced folds look artificial. Widen a fold that shows steps. Paint follows the folds of the mesh and never adds one: folds that were only in the texture, as dark lines with a light edge, looked like scratches on black cloth.
- Give the outfit a waist. Compare waist and widest hem with the references; a straight outline makes the figure a tube.
- Lay pockets, straps, and belts on the finished surface of the cloth, not on a smoothed copy of it, or the cloth comes through them.
- Fasten small things such as stitches, buttons, and stripes to the triangle of cloth below them, so that they follow when the cloth moves. Measure thin bands between their points and at both ends, where they sink in.
- Where cloth is turned over, as on a folded collar, a cuff, or a hem, the layer that shows has to look outwards. One sheet that is folded shows its back there. Turn the faces of the folded layer together with their normals, and hide the line where the direction changes inside the fold.
- Widen a trouser hem only where the shoe needs the room, and let the shaft of the shoe end inside the trousers.

## Ribs And Stripes
- Lay each panel flat like a paper pattern, and draw ribs, stripes, and folds in these coordinates, with the middle of front and back as straight upright lines. Ribs that divide the width at each height evenly wave over shoulder and side.
- Look enlarged at every line where two panels meet, the shoulder first. Ribs of the body that ran over the shoulder bumped into those of the sleeve. It looked right when the ribs of the sleeve ran on over the shoulder to the neck and met those of the body in one slanted seam from the armpit to the neck.
- A kink in the ribs comes from the panel, not from the picture: look for points of its border that folded inwards when it was laid flat.
- Let a pleat open only as far as the hips get wider. Otherwise the stripes bend into an S.

## Check
- After each change, look for skin or an inner layer that shows through, from many directions, not only from the front. To count such points, send a horizontal ray outwards from each: when it crosses the outer layer of the garment an odd number of times, the point is covered. A measured distance is misled by linings and folded hems.
- Look at the outline from the side and at 45 degrees too, above all from the collarbone over the breast and at the seat of the trousers.
- Run [check_model.py](check_model.py) after each piece, and again with `--hide` for the coat. It names materials whose back shows. No render of Blender shows this fault, since Blender turns the shading of a back towards the camera. In the game the light on a turned-down collar was reversed, and the user saw a collar of another color. The inside of an open coat may show its back when its material is made for that.
- Hide what will not be worn together before baking shadow, or its shadow stays on the cloth. The same goes for a coat that comes off and for a strap that swings.

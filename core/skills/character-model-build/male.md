# A Male Character

For a new male character, and for the male version of a finished female one. The numbers come from one character, approved after many rejected versions, that was to look like a virtual idol; centimeters are for a man of 186 cm. For a woman, also one beside this man, see [female.md](female.md).

## Decide First
Without an approved man as the base, draw the lines of his face anew per «Order» in [head-and-face.md](head-and-face.md): a woman's face that is only made wider still looks like her.

- Ask which kind of man the user means, with pictures. The word "male" says nothing about the face, and the first version failed on its face alone.
- For the avatar and idol style, the appeal lies in a contrast: a man's body with broad shoulders under a soft, pretty face. Both shortcuts were rejected: an angular jaw with heavy brows (a rugged man), and very large eyes over a short jaw (a child).
- Agree on height, shoulders, hairstyle, and make-up before modeling.

## Order
1. Start from an approved man when there is one, per «Choose The Base First» in [female.md](female.md), which holds for a man as well. For the male version of a finished female character, take from her the design and what has no sex, such as hair color and the cut of the clothes; the original stays as it is.
2. Build the base per steps 3 and 4 of [SKILL.md](SKILL.md), and show it bare, without hair. Do not push the old body into a new shape: what was hidden under clothes, such as chest, back, belly, and feet, is still a woman's. Compare it per «Compare Woman And Man» in [female.md](female.md).
3. Go on with expressions, hair, and clothes only after the user approved the base. Make the expressions new per `expressions.md` of the skill `vrchat-avatar-build`, if the catalog lists it.
4. For a version of a finished character, run [compare_proportions.py](compare_proportions.py) for its numbers. Its WARNINGs about a flattened body, the neck, and the outline expect the same build; ignore them here.

## Face
Distances are in the unit of [head-and-face.md](head-and-face.md), which also holds what is true for every face, such as the space between the eyes. An eye is measured with its lash band.

| Measure | Approved | Rejected |
|---|---|---|
| Eyes to chin | 1.21 | 1.14, together with eyes too far apart |
| Height of the open eye | 0.20, long and low | As round above as below, like a lemon |
| Width of the iris, as a share of the eye | 0.40 | 0.55 |
| Face width 0.8 below the eyes | 1.26, nearly straight from the ear to the chin | 1.34, too much cheek |
| Shape of the chin | A narrow V with a rounded tip | Square |

- Remove what reads as a woman's make-up: red or pink at the outer corner, a red line under the eye, blush, a wing, and single lashes combed outwards. Two steps of brown shade on the upper lid were accepted.
- Strong eyes come from the lash lines instead: a thick, dark upper band, and a lower line that grows thicker to the outside. More of both was asked for in several rounds.
- Eyebrows are thicker, less curved, and close to the eye.
- The nose is higher than on the female version, by its root as much as by its tip; see «Faults To Look For» in head-and-face.md.

## Body
- Shoulders carry the look. With clothes on, their outline was about 3 times as wide as the face; the female original had 2. The shoulder joints are 21% of the height apart, as [measure_base.py](measure_base.py) counts them; a version with an eighth less still looked narrow, and the woman has 13%.
- The head does not grow with the body: 7.7 heads beside 6.6 of the woman, counted with hair by compare_proportions.py. Bald, as `measure_base.py` counts, they are 8.3 and 6.9.
- The neck may be longer than hers: 9% of the height from the chin to the shoulder joints beside her 5%, in the same count. Its front runs down in one direction from the chin to the collarbone. An Adam's apple and neck muscles modeled as bumps looked wrong at 32 degrees.
- Muscles are broad, shallow forms that run into each other. A belly stamped with squares and legs like tubes were rejected.
- Give the hands and feet a man's thickness, per «Shape» in [body.md](body.md).

## Hair
- Locks that hang beside the cheeks down to the mouth or jaw make the face feminine. End them between the tip of the nose and the ear lobe, flat against the skin.
- Short hair shows the forehead, the ears, and the nape, so the skull and the outline count more than on a bob: check both per [hair.md](hair.md) before anything else.

## Clothes Taken From A Female Version
- The volume of the breasts stays in the cloth although the body below is flat: the shirt stood 3 cm and the lapel 5.6 cm off the skin. Measure the distance to the skin at the height of the chest, layer by layer; 0.5 to 1 cm was right for the shirt.
- Move all layers that lie at one place, seen from the front, by the same distance. Then they keep their order and none cuts through another.
- Lay the tips of a lapel and a strap a little closer still, or the view from the side goes in between them.
- Let shoes follow the new feet in length, height, and width.

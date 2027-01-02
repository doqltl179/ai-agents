# What Each Part Is Made From

The steps of [SKILL.md](SKILL.md) stand in their order because a part takes its size, its place, and its shape from the parts below it. Without them it cannot be made, only drawn. The same skirt is one shape on a hanger and another on each person who wears it. That a later change costs work is the smaller reason. Two test runs kept the order by name only. Each garment was an outline typed in from the picture, and the body was the filling: its shoulders were computed from the width of the coat, and where it came through the cloth, the body was pushed in. Then the waist and hips of the body were made 1.5 cm wider and narrower on each side, and the garments were built again. Approved trousers moved along by 81 to 100%, the skirt of the test not at all.

## Before Each Part
Write the answers into the head of its build script. When one is missing, work on the part below first.
1. What is it made from? Name the finished file that the script opens, and what it measures there: the sections of waist and hips, the line of the upper lid.
2. What do you add? Only values that belong to the part itself: room between body and cloth, length, number of pleats, thickness. They stand at the top of the script.
3. What follows from both? The outline of the finished part does. Never type it in: a table with the half width of a garment at each height is a result, not a value.

Never fit a lower part to an upper one: no shoulder from the width of a coat, no body pushed in under a shirt, no legs made longer inside finished trousers. Correct the lower part, show it, and make again what stands on it.

## Read A Design For Its Causes
To look like the design is the goal. The way there leads through what makes it look so. Before you measure an outline, write down the cause of each thing you see:

| You see | Ask |
|---|---|
| A skirt that stands out at the hem | How wide are the hips, where does the band sit, how deep are the pleats, how stiff is the cloth? |
| Folds piled up above a cuff | How much longer is the sleeve than the arm, and how tight is the cuff? |
| Wide shoulders | Is it the bones, or a seam that lies on the upper arm and thick cloth? |
| A tired look | How far does the upper lid come down, and how close is the eyebrow to it? |
| Hair that swells beside the neck | What does it lie on: shoulder, collar, or hood? |

Build the causes, then hold the result against the design. Where the two differ, find the cause that is wrong and correct that one. A skirt that the user called too wide got smaller numbers in its table of outlines, and nobody had asked why it stood out.

## Head
Age, sex, and the impression that the brief asks for decide the outline of the face and the skull. Nose, mouth, and ears sit on these, and the eyes come after them.

## Eyes
| Part | Made from | Takes from there |
|---|---|---|
| Eye opening: both lid lines | The approved face | Place, width as a share of the face, the curve of the surface |
| Iris and pupil | The opening | How much each lid covers |
| Upper lash band, lower lash line | The lid lines | Their run; only the width is its own |
| Crease | The upper lid line | Its run, at a distance that changes from the inner to the outer corner |
| Eyebrow | The upper lid, the crease, and the brow bone | Height above the lid, and slant beside that of the eye |

In a picture all of them can be measured from the pupil at once. Drawn that way, they do not belong to each other: when the lid moved, lashes, crease, and eyebrow stayed where they were. Use the picture to choose the distances in this table.

## Body
The body is a person, not the lining of the clothes. The size of the head and the height in heads give the joints, the joints carry rib cage and pelvis, and waist, arms, and legs run between them; hands and feet fit the limbs. When the design shows a dressed figure, decide on the person first, per «The Person Under The Clothes» in [design-picture.md](design-picture.md).

## Hair
| Part | Made from | Takes from there |
|---|---|---|
| Base and hairline | The bald skull | Where hair grows, how far it stands off |
| Bangs and side hair | The hairline, eyes, and cheeks | Where the ends fall, what stays open |
| Long loose hair below the collar | Shoulders, chest, and back with everything that is worn there | The way it falls, and where it rests |

So make the last row only when top, coat, and hood are approved, as the piece `hair:length`.

## Clothes
A garment is a kind of cloth, cut in some way, hung on a person. Answer in this order:
1. What is it, as a tailor would say: the kind of garment, its pieces, the cloth (thin or thick, limp or stiff), closed or open?
2. Who wears it? Open the approved body with the finished pieces that are worn below.
3. Where does it hang, and where does it only touch? It rests at the first place where it cannot slip further down.
4. How much room does it leave at each height? For slacks, 0.3 cm at the waist to 1.2 cm at the thigh was approved. For a kind without an approved number, try two.
5. How does it fall from there? Straight down from the widest place that it touches, or piled up where it is longer than the way to the next band.
6. Then the folds, which start where cloth is held, pulled, or piled up. Then thickness, edges, seams, pockets, and buttons.

| Garment | Hangs on | Measure | Its own values |
|---|---|---|---|
| Knitted top, shirt | Shoulders, then breast and shoulder blades | Slope of the shoulder, sections down to the hips, the arm | Room, length, sleeve |
| Trousers | Waist or hips | Waist, hips, seat, thigh, inner length of the leg, the top tucked in | Room, width and height of the hem |
| Pleated skirt | Waist | Girth of waist and hips, and the way between them, over the shirt | Number and depth of the pleats, how stiff, length as a share of the way from waist to knee. How they go together: «Shape» in [clothes.md](clothes.md) |
| Hoodie, jacket, coat | Shoulders and upper arms, over the top | The same as for the top, with the top on | Place of the shoulder seam, room, how much longer sleeve and body are than the way to their bands |
| Hood | Neck and upper back, over the collar | Girth of the neck, slope of the back | Depth, how it folds |
| Shoes | The foot with its sock | Length, width, height of the instep, ankle | Room at the toes, thickness of wall and sole |
| Socks | Foot and calf | Sections of the leg | Height, thickness |

## Does It Follow
This check needs no verdict, so it also works while the user is away. It proves that a part was made from what lies below it, not that the part is beautiful.
1. Make a copy of the approved file with a body that differs a little, with `change` of [check_follow.py](check_follow.py): waist and hips 1.5 cm wider on each side for a skirt or trousers, the chest for a top, the foot for a shoe.
2. Run the same build script with the same values on this copy, into a folder named `trial`.
3. Compare both with `compare`. Where the part lies on the body, it has to move along. Where it hangs free, it may follow less, and you have to be able to say what holds it there.
4. Do it once wider and once narrower (`--by -0.015`). A body that the script uses only as a wall pushes the cloth outwards and passes the first half: a shirt of the test followed the wider body and stayed where it was on the narrower one.
5. A part that does not follow goes back to «Before Each Part». Do not repair it with a rule that shifts it afterwards.
6. For a part of the face, move the line below it by 2 mm, build, and look: lashes, crease, and eyebrow go along with the lid.

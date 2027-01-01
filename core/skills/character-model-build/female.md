# A Female Character

For a new female character, for a man and a woman made together, and for the female version of a finished male one, which was not tried yet, so expect more rounds. The numbers come from one woman and one man, each approved after many rejected versions, and from one woman who was rejected because her face had been made from the man's.

## Choose The Base First
- With an approved woman: copy her bare head and body and her skin, then move the points to the new design.
- Without one: build head and body new per «Order» in [head-and-face.md](head-and-face.md) and «Shape» in [body.md](body.md). An approved man's mesh may then lend the order of its points and faces, with every point placed on newly drawn lines; do not reshape the man.
- Why: the rejected face had the eyes, the mouth, and the chin of its design when seen from the front. Everything that the design did not show stayed the man's: skull, cheeks, chin from the side, and neck. The user saw it at once, although her body had been made from a woman's.
- What has no sex may come from the other one: the order of points and faces, UVs, bone names, the list of expressions, a method.
- A shape key holds the movement of the face it was made on. When eyes or mouth differ from the base, take over only the list, and make the movements new per «After The Face Changed» in `expressions.md` of the skill `vrchat-avatar-build`, if the catalog lists it.
- Skin that was painted or baked on a man brings the shade of his nose, cheeks, and jaw along. Take the skin of a woman, on the body too, and compare it at the seams.
- The new character is still somebody else: the way the surface runs comes from the base, eyes, mouth, and proportions from her own design. An approved face with new hair on it is a failure too.

## Measures
All figures were measured in the same way, bald, and heights without hair. Distances are in the unit of [head-and-face.md](head-and-face.md). With one approved model of each sex, the values show where these two part, not limits for every woman or man; the design decides eyes and the length of the chin. The table of the body has the numbers of [measure_base.py](measure_base.py), which measures any base in the same way and has a range for each (`--kind woman` or `man`).

| Measure | Woman, approved | Man, approved | Woman from a man's face, rejected |
|---|---|---|---|
| Eyes to chin | 1.00 | 1.21 | Between the two |
| Width of the skull, as a share of its depth | 0.94 | 0.77 | 0.78 |
| Front of the chin, at 90 degrees | About 1 cm behind the lower lip, on a line that runs back from the lip | 1 to 2 mm behind it | 1 to 2 mm behind it |
| Neck just below the chin, width and depth as shares of the face width at the eyes | 0.42 and 0.42 | 0.62 and 0.68 | 0.46 and 0.62 |
| Width of the iris, as a share of the eye with its lashes | 0.58 | 0.40 | 0.56 |

| Body | Woman, approved | Man, approved |
|---|---|---|
| Height, in heads | 6.9 | 8.3 |
| Between the shoulder joints, as a share of the height | 13.4% | 20.9% |
| Width of the pelvis, as a share of the distance between the shoulder joints | 1.31 | 0.83 |
| Width of the waist, as a share of the pelvis | 0.67 | 0.77 |
| From the chin down to the shoulder joints, as a share of the height | 5.0% | 8.9% |
| Narrowest place, from the hip joints up to the shoulder joints | 45% of the way | 25% of the way |

## Compare Woman And Man
Do this in steps 3 and 4 of [SKILL.md](SKILL.md), before hair, clothes, or paint, and again after each larger change to the face.

1. Render each new figure, and the approved woman and man as far as they exist, from its own bare file with the same command: [render_views.py](render_views.py) with `--clay --views 0,35,90`, and a `--frame` whose height is the same multiple of the figure's distance from the eyes to the crown. Put the sheets below each other in one picture: approved woman, new woman, new man, approved man.
2. When there is an approved model of each sex, name for each new figure which of the two it is closer to, part by part: skull, cheek, nose, chin from the side, neck, shoulders, waist. Front views and hair hide a wrong base; 35 and 90 degrees show it.
3. When the heads also have the same points, measure it: scale and move one face onto the other, and take the median distance between the same points of the front of the face. The two approved faces were 0.77 cm apart; the rejected woman was 0.21 cm from the man and 0.51 cm from the woman. A new face that is nearer to the other sex probably has the wrong base: look up which file it was built from before you adjust anything.
4. Done when the user names the sex of each new figure from this picture without being told. When the user is away, stop here per «While The User Is Away» in [stage-gate.md](stage-gate.md). Being nearer to the own sex in part 3 does not replace that, and says nothing about beauty or likeness.

# The Scripts, And What Has To Be Made By Hand

This skill holds no model and no script that draws one. Its scripts keep the stages in order, measure, and render. Every shape comes from lines, curves, and surfaces that you set by hand per the page of its step, and from the verdicts of the user.

## The Parts Of A Face
Outline, skull, eyes, brows, nose, mouth, and ears are seven drawings. Give each its own lines and values in your script, and its own entry in the record: `head:outline`, `head:skull`. Why: when one value moved several parts, every repair of one spoiled another that the user had already approved.

1. Settle the outline first: eyes, nose, and ears sit on it, and move with it by about a millimeter. Then the eyes, and the eyebrows only when the lids are settled, per «Eyes» in [made-from.md](made-from.md).
2. Change one part, build, and compare the new points with those of the last version: outside of the part, nothing may have moved by more than that.
3. When the user approves a part, leave its values as they are from then on. When they name a fault, change the part it lies in, and no other.
4. Two characters differ by the kinds of their parts: an outline with wide cheeks and a narrow chin, a nose with a high bridge, a mouth with raised corners. Draw two or three kinds of a part, and let the user choose.
5. The skull is the exception. Keep it within 0.3 cm, at human size, of an outline that was approved or measured on a reference, from every side. Skulls that were drawn to look different, with a back that stood out by 1 cm, one cut off by as much, or a crown 0.5 cm higher, were all sent back as strange. Draw the accepted outline over the render, and repair where the two part before you show it.

## What Each One Does

| Script | Does |
|---|---|
| [stage.py](stage.py) | Keeps the record of a character, and prints the rules of a stage when it begins |
| [prepare_base.py](prepare_base.py) | Makes a bare base out of a finished model: hair, clothes, and armature gone, feet on the floor. Names holes in the skin |
| [measure_base.py](measure_base.py) | Measures a bare base and compares it with the accepted ranges of a woman, a man, a child, and a chibi |
| [check_follow.py](check_follow.py) | Changes the body a little in a copy, and measures how far a part that was built again on it moved along |
| [compare_proportions.py](compare_proportions.py) | Compares a version in other proportions, such as a chibi, with the original |
| [render_views.py](render_views.py) | Renders a model from several sides into one picture |
| [check_model.py](check_model.py) | Counts points, and finds faults in meshes, UV maps, and images |
| [samples.py](samples.py) | Keeps the list of sample models of a user, per [samples.md](samples.md) |

Run `measure_base.py` after every change to head or body. OUTSIDE means that a measure leaves the accepted range: change the shape until none is left, or show the user the place and say why the design needs it. A broad chin leaves the range near the chin: that is its kind, not a fault. No value replaces the look at the picture.

## What Has A Verdict
- The numbers in the pages led to approved models: the head, eyes, and body of a woman, a man, a girl of four heads, and a girl of two heads; a bob, a short cut for a man, and hair tied at the back; a knitted top, a shirt, slacks, two coats, and shoes.
- The way of «Order» in [head-and-face.md](head-and-face.md) led from lines alone, without a base, to gray heads of women with several kinds of outline, skull, nose, mouth, and ear that were approved from the front, at 45 degrees, and from the side. For a man, a child, and a chibi nobody has tried it without a base. Expect many rounds, and show the first one early.

## What Has To Be Made By Hand
Eyes, hair, clothes, and paint. Scripts that made whole hairstyles, garments, and their paint from tables of values were tried. No check found a fault in the results, and the user would have sent all of them back: beside approved work they looked cheap. So set the curves and surfaces by hand, one part at a time, beside an approved or a reference model, and show the first part before you make the second. What raised the quality of the approved ones was the number of verdicts, not the number of values.

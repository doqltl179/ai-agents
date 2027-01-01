---
name: character-model-build
description: "Build a stylized 3D character in Blender, from a design to a painted model split into parts, with the user's verdict after each stage: gray head, eyes, body, hair, clothes, paint. Brings scripts that measure and compare. Also adds a garment or hairstyle before it is rigged, repairs one part, or remakes a character in other proportions (chibi) or as the other sex. Not for rigs, expressions, export, or code that draws a model. Use when the user asks for a 3D character, avatar, or virtual streamer model, says a part of one looks off, or names a model as a sample for such work."
category: art
scope: opt-in
volatility: evolving
reviewed: 2027-01-01
---

# Build A Character Model

## Use When
- The user asks for a new 3D character model in Blender.
- The user judges a part or the whole of such a model: then start at «Repair».
- A finished model gets another garment or hairstyle: then start at step 6, or at step 5 for hair, and go on with steps 8 to 10 for the new part only. For a model that is already rigged for VRChat, `vrchat-avatar-build` leads this work, if the catalog lists it, and calls these steps.
- A finished character, rigged or not, shall also exist with other proportions, such as a chibi of two heads: then follow [proportions.md](proportions.md), which says where these steps apply.
- The user names a model to look at for some kind of this work: put it into their list per «Set Or Change One» in [samples.md](samples.md). When that is all they want, stop there. This list is optional; without that wish, do not bring it up.
- The character is a woman: read [female.md](female.md) with these steps; a man: [male.md](male.md). Read both when a man and a woman are made together, or when a finished character shall also exist as the other sex.

## Do Not Use When
- The work is code that draws or loads a model, such as a shader or an importer → the owner that «Selection Procedure» in [routing.md](../../wiki/operating-model/routing.md) finds.
- The model is finished and the user wants it rigged, given expressions, or put into VRChat, with VRChat or no target named; a model that is already rigged for VRChat shall get another outfit or hairstyle; or the fault shows only when the rigged model moves or only in VRChat → `vrchat-avatar-build`.
- The user wants a thumbnail, a profile picture, or poses for one, from a rigged character → `character-thumbnail-make`.
- The user wants a rig, expressions, an export, or a repair of these that no skill in `.ai/generated/catalog.md` covers → «No Owner Fits» in [routing.md](../../wiki/operating-model/routing.md).

## Inputs
- Blender (the scripts here were run with 5.3), without a window: `blender -b --factory-startup -P <script> -- <arguments>`. Building, baking, [check_model.py](check_model.py), and [compare_proportions.py](compare_proportions.py) use the CPU; [render_views.py](render_views.py) uses the GPU unless given `--cpu`.
- The brief: who the character is, woman or man, the style, two or three models or pictures the user likes, the vertex limit (70,000 for the whole character with modifiers applied, unless the user names one), and the folder for the files.
- The record of each character: `verdicts.md` in its folder, started with [stage.py](stage.py).
- Only when `python samples.py list` shows that the user set sample models: which of them serves which stage, per [samples.md](samples.md). Most users have none, and nothing here needs one.
- The base of each character: the bare stage file (head and body, or a finished character without hair and clothes) of a model of the same sex that was made by or for this user and approved by them, or «none»: then steps 3 and 4 build a new one. Trunk, legs, and feet have to be whole: [prepare_base.py](prepare_base.py) takes hair, clothes, and pose away and prints HOLE where skin is missing. A finished character often has the skin under its clothes cut away; then put the whole body from its earlier bare stage together with the finished head and hands first, and keep that as the base. Name also the file with its finished skin, the finished models with hair and clothes that the user approved, for «Compare» in [stage-gate.md](stage-gate.md), and, for comparison only, the bare file of an approved model of the other sex, if there is one. A bought or found model is never a base.
- A reference the user bought or found is for measuring only: proportions, outlines, how the surface flows, how light and dark are placed. Copy no mesh, texture, weight, or UV map from it, let no build script open it, and keep its renders out of what you deliver. A license that allows less decides; one that allows more changes nothing here.

## Working Rules
- Write one script for each part, with its values in one place at the top, so that a round takes minutes, and let it ask `may_write` of [stage.py](stage.py) before it saves. [tools.md](tools.md) lists what the scripts here do, and what no table of values can make. A part without a fault is not yet a good one: what counts is how it looks beside an approved model.
- Face, body, and skin paint of a character start from its base, or new when the base is «none»; never from a model of the other sex because that one is newer or has more shape keys. A man and a woman made together have two bases. Why: a woman whose face was fitted onto a man's matched her design from the front and still looked like the man.
- Every stage is a script that reads the last approved file and writes a new one into a folder of its own (`stages/07_hair/`). Never overwrite an approved file. Delete the output before a build, so that a crash cannot leave an old file that looks like the new one.
- The numbers in the supporting pages are starting values. The user's references and verdicts replace them.
- Judge shape in gray (`--clay`), without paint: color hides a wrong shape, and gray hides a wrong color. Light it from the front, from behind (`--light 150:30`), and from below, and look once more with `--stripes`, in a picture of its own: a surface can be uneven in one light and look smooth in another.
- Run one render at a time, small (about 400 pixels a view, 8 samples), and only when a picture answers a question. Measure with the CPU instead where a number answers it. Why: the user is working on the same computer.
- Look at every change from all default views of render_views.py: 0, 35, 65, 90, and 180 degrees, the other side, above, and below. First the part close up, then the whole body, each with the same `--frame` as before the change. Why: a part that is right alone can still not fit the rest, and a front view hides most faults. For the outline of hair and clothes, look once with `--silhouette`; paint draws the eye away from it.
- Show the user the whole face and the whole figure, and put front, 45 degrees, and side next to each other in one picture: the user could not judge from one direction. Enlarged parts are for your own check, or to show a fault before and after. Beauty comes from how the parts go together: when a part is fine alone but stands apart from the rest, change the part, or propose the change when the part is already approved.
- Model the body under the clothes like a mannequin, without sexual detail. A figure that looks like a child, or whose age the design leaves open, such as one in a school uniform, is never bare: from step 4 on, its body mesh is a plain sleeveless top and shorts, with no skin under them, and that is what «bare» and «without clothes» mean for it in every step. Under a skirt it wears opaque shorts, and pictures of its body or clothes never look up from below: use `--views 0,35,65,90,180,-65,0:20`. Close pictures of the head may.

## Steps
Begin each of steps 3 to 8 with `stage.py FOLDER begin STAGE`, and end it per [stage-gate.md](stage-gate.md). After steps 2 to 9, show the user the views of the stage and what changed, and wait. Record their verdict in their own words. Go on when they approve; an approved shape changes later only when they ask for it, or where a page says to fit it to something new. Never put a stage on one without a verdict, also when the user is away, asked you not to stop, or another agent gave you the work: «While The User Is Away» there says what to do instead, and names the only exception.

1. Write the brief down with the user. When they also want a rig, expressions, or an export, say that this skill ends at the unrigged model. The skill `vrchat-avatar-build` continues from there for VRChat on PC when the catalog lists it; agree on what to do about the rest. Done when each input above has an answer.
2. Design: take one theme from which every detail follows, with one accent color, and show it as one rough 3D figure with clothes and hair. When the user brings a finished design, build the rough figure from it and change nothing on your own; when it is a picture, follow «Measure It» and «What It Does Not Show» in [design-picture.md](design-picture.md) first. Do not line up generated pictures to choose from. Why: they repeat familiar combinations, and the user cannot judge the model from them.
3. Head, then eyes, each with a verdict of its own.
   - `head`: in gray, bald, with plain eyes, per [head-and-face.md](head-and-face.md). With a base, take the bare head that `prepare_base.py` makes of it, and move its points to the lines of the new design; without one, build it per «Order» there. Done when `measure_base.py` reports nothing OUTSIDE that the design does not ask for, the outlines at 0, 25, 35, 45, 55, 65, and 90 degrees have been compared with the references, and «Compare Woman And Man» in [female.md](female.md) is done for the head.
   - `eyes`: painted, two or three versions on the whole bald face, for the user to choose from, per «Choose The Eyes» in head-and-face.md. Why: the eyes were rejected more often than any other part, mostly after hair, clothes, and expressions stood on them.
4. Body in gray, without clothes or hair, as one mesh with the head, per «Shape» in [body.md](body.md); with a base, from its bare body. Done when `measure_base.py` was run again, each joint has been bent and looked at, the comparison of step 3 is done for the whole figure, and the user has approved the bare figure as a whole, face included. Put nothing on it before that. Why: when the base changes later, hair, clothes, and expressions have to be made again.
5. Hair in gray, large shape only, from a photo or style the user picked, per [hair.md](hair.md). Refine it only after the large shape is approved.
6. Clothes and accessories, one piece at a time in the order in which they are put on, per [clothes.md](clothes.md). Each piece is whole, also where another will cover it. Done when the user approved each piece, each can be switched off without another one changing, and long loose hair lies on the clothes, per hair.md.
7. Split the body into parts, only now that everything worn is finished, per «Parts» in body.md. Done when the split model looks the same as before.
8. Paint skin, hair, and clothes in the style of the eyes, per [paint.md](paint.md).
9. Final check: the views of «Working Rules» for the dressed model and for the bare body, in a neutral pose, bent, walking, sitting, with raised arms, with the legs apart, and with the head bent down and turned. For the poses, take a copy of the file, give the body a throwaway armature, copy its weights to the clothes, and tie the hair to the head; the copy is not delivered. Fix only faults, not the design. Done when no pose shows skin through the clothes or a torn seam between parts that the armature itself did not cause.
10. Deliver: pack the images or keep them beside the file with relative paths, and run `check_model.py` with one `--apart` for each pair that must not touch, such as eyelashes and hair, and once more for each outfit without its coat (`--hide`, `--show`). Done when it reports no ERROR and each WARNING is fixed or explained. Open the delivered file once more and render it. Name the approved bare file: it is the base of the next character of this kind.

## Repair
1. Render the part and the whole from the angles where the user sees the fault, and repeat their words as one checkable statement ("the jaw line breaks behind the ear at 90 degrees").
2. Find the cause before changing anything: measure, or hide objects one by one (`--hide`). For a dark or odd spot, cast a ray from that pixel and read which face, UV position, and color it hits. When a face or body reads as the other sex, or two characters look alike, run «Compare Woman And Man» in [female.md](female.md) and look up which file the build started from; when that was the wrong base, go back to step 3 of «Steps» instead of adjusting, and make every later stage again that the new shape touches.
3. When the user cannot say what is wrong, or the same part was rejected twice, stop adjusting. For eyes, start with the gap between the irises, per «Choose The Eyes» in [head-and-face.md](head-and-face.md). Put the model next to an approved one, or else a reference, in the same gray, frame, and light, name the differences by size, and switch each one on alone in a copy. Show that test picture, or two or three versions that differ in this one thing, and let the user choose.
4. Fix it in a new stage. Prefer moving points over new faces, so that UVs and paint stay valid. Check that the objects you did not mean to change are identical. "A little" means at most about half a centimeter at human size; show it beside the version before. When the user sees no change, find out first whether the new file was saved and shown.
5. When the user also rejects the version made after step 3, rebuild the part with another method instead of adjusting it again.

## Output
- The model file with its textures, a picture of it from all sides, and the vertex count against the limit.
- Beside the model, and kept with it: the build scripts with the order to run them in, the approved files in `stages/`, `verdicts.md`, and the result of `check_model.py`.
- What was not checked, such as how it moves with a real rig.

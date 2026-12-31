# Skeleton, Weights, And Light Version

## Skeleton
- One armature with the bones that Unity's humanoid rig asks for: hips, spine, chest, neck, head, and per side shoulder, arm, leg, toes, eye, and three bones per finger. Keep the pose in which the model was built; Unity stores the T-pose in its avatar definition.
- Give each loose thing (hair, coat hem, strap) chains of its own. Under the human bone that carries it, put one extra joint first, for example `HairRoot` under `Head`, and hang the chains on that. Why: a PhysBone must not start at a human bone, and Unity needs the joint in the file.
- Plan the chains against the limits under «Limits» in [unity.md](unity.md): group strands instead of giving each one a chain.
- For a flat, drawn eye, put the pivot of the eye bone about 20 cm behind the face and turn it by one or two degrees. Why: around a pivot inside the eye, the iris sinks into the white.

## Weights
- Compute weights with the skeleton as it was when it was fitted to the model. When joints move later, carry the weights over; do not compute them again.
- Weight the unsplit body and let both sides of a cut have the same weights. `check_rig.py` lists open borders that would come apart.
- Clothes take their weights from the body below. A stitch, button, or crease takes them from the triangle of cloth right below it, not from the nearest vertex.
- A larger piece that lies on the cloth, such as a pocket with its flap, crumples in a deep crouch when each of its points takes the weights below it. Let the weights change evenly from one end of the piece to the other, and give the same weights to everything in that place: flap, button, pocket, and the cloth they cover. After any change to the trousers, do this again, or the cloth comes through the flap.
- When the waistband is a piece of its own, give the upper 6 cm of the trousers its weights, or a gap opens below the belt when the avatar bends.
- At most four bones per vertex, adding up to 1. When there are more, hand the smallest share to a bone that moves alike; dropping it pulls neighboring points apart.
- Keep the share of the thigh to the region around the hip joint. Automatic or widely smoothed weights let it pull on the pelvis up to 10 cm above the joint: standing looks right, and on a chair the front folds in like a wedge. At human size, let the share run out about 8 cm above the joint in front, where the cloth folds, and spread it more widely behind, where it stretches.
- Give the middle of that region to a helper bone per side: at the place of the thigh bone, a child of the hips, turned by half of what the thigh turns (Copy Rotation in Blender, a `VRCRotationConstraint` with weight 0.5 in Unity). Between two bones alone, the fold loses volume.
- Change trousers and coat by the same rule, the coat a little wider. As long as both fold in together, the coat hides the fault; repaired trousers come through a coat that was left as it was.
- Let a coat front follow the thigh only in part. With full weight it is dragged between the legs.
- Do not paint the shadow of a part that moves onto the cloth below it. It stays behind as a dark mark.
- A band around the wrist takes the same weights as the skin right below it, at every point. Otherwise it lifts off, or the arm comes through, when the hand turns.
- A collar, and the cloth right below it, takes the weights of the skin on which it lies, at every point; let them change into those of the top within about 5 cm. A collar whose front followed the head more than the throat does sank into the neck on every nod, and the skin came through. When every outfit covers the same skin of the neck, also move that skin about 0.5 cm inwards, starting 1 cm below the upper edge of the lowest collar, and move it by the same amount in every shape key.
- The back of a collar or lapel shows when the arms go up. Give it the weights of its front side, and keep it about 1 mm behind the front. Where a thin piece such as a pocket flap lies on cloth that folds inwards, its back comes through its front: remove the back, which no one sees.

## Between The Legs
Skirts were not tried. The hip joint lies 15 cm and more above the crotch, so legs that go apart pull the insides of the thighs far away from each other. Where the weights change from one leg to the other within 3 cm, that strip becomes a flat band between the legs, drawn out 9 times at 20 degrees and 20 times at 45. At rest and on a chair nothing shows.
- Give the crotch a helper bone in the middle between the hip joints, a child of the hips. It follows how far both thighs are bent forward, on average, and not how far they are apart: in Blender two Copy Rotation constraints on that axis alone (target space «Local Space (Owner Orientation)»), the second with influence 0.5; in Unity a `VRCRotationConstraint` for that axis, whose sources are two empties, one under each thigh, turned like the helper bone at rest. The axis has to be one of the bone's own and of its parent's, so hang it on a parent without weights that is turned to fit. One helper bone per leg took the points over the limit of four bones, and the stripes broke behind.
- Compute the weights; painted or from a formula, they left cloth that folded. For each pose below, find the shape in which the cloth is distorted least, held by the old weights 20 cm around, then the weights of hips, thighs, and helper bones that come closest to all these shapes and change evenly from point to point.
- When one pose gets better and another worse, first ask for more evenness. Thirty times as much improved stretching, outline, and stripes in all poses at once.
- While walking, let only the cloth right around the crotch take the new shape. Otherwise the crotch holds the front of the thigh back, which then looks thin above a bulging knee. The user saw that at 45 degrees, where the front outline of the thigh caved in by 5.6 cm instead of 3; front and side looked right.
- Blend into the old weights without a step: a hard border made the seat angular from the side. Leave the shares of the waist, the lower legs, and swinging bones as they are, and use every one-sided pose with its mirror image, or the middle seam bends.
- `check_rig.py --thighs` measures the stretching. Skin that trousers hide in every state may stretch.

## Hands
- Set the bend of a fist by computing where the fingers touch the palm, not by eye.
- At rest, turn the thumb by about 40 degrees around its own length. While its nail faces the same way as the back of the hand, no bend looks right.
- In a fist, lay the thumb across the side of the bent index finger; do not only curl it forward. Solve it for each gesture that closes the hand.
- When the shape of a hand changes later, such as a narrower palm or webs that move towards the wrist, the moved points keep their old weights. Look at every gesture again.
- Look from the palm, the back at 45 degrees, the thumb's side, and the little finger's side. The palm alone hides the gap at the root of the thumb.

## Test Poses
- With each top: nod by 25 and 45 degrees and all the way down, look up, turn by 70, tilt, and nod while turned; look at the neck enlarged. `check_rig.py --head` measures the skin that comes through, but not a collar that stands off.
- Arms up, forward, and crossed; crouch, chair, kneel, lie, walk, run, kick; legs 20 and 45 degrees apart, one leg out, and legs apart on a chair; every gesture.
- Count points of an inner layer that lie outside the outer one, compared with the rest pose, before looking at pictures. Then look at each pose from the front, both 45-degree sides, and both sides. The count does not see cloth and skin that cave in together; on a chair, look at the hips from the front and slightly above, with and without the coat.
- For trousers, also fill the picture with the legs, from the front, both 45-degree sides, the side, and behind at 45 degrees. Stripes show a fault first. A walk, a chair, and a kick in small pictures showed none of the faults of «Between The Legs».
- After a repair for one pose, compare all of them with the version before. A repair for legs apart spoiled the walk, and the repair of the walk bent the stripes in the run.

## Light Version
- The limit counts triangles, not vertices. Keep the full file, and make the light one from it with the same UVs, bones, and shape keys.
- Merge to at most two skinned meshes and eight materials: the face with its shape keys, and everything else. Shape keys on a small mesh cost less. An avatar whose clothes come off is divided as [wardrobe.md](wardrobe.md) says instead.
- Reduce flat areas first. Leave the face, the hands, the bends of joints, seams between parts, and the open borders of layered cloth. Why: when the border of shell and lining is reduced, shreds of lining show outside.
- Never use an automatic reduction on hands: it leaves long, crossing triangles that show in every gesture. Take out whole rings between the joints by hand, and look at a picture with the edges drawn in.
- On striped, ribbed, or pleated cloth, remove only the rings that run across the stripes, or merge points into others that stay where they are. New points in between bend the stripes and need new weights.
- When the cloth moves by reduction, move the creases, stitches, and buttons on it by the same amount.
- Remove faces that no one can see: cast rays from many directions in all test poses. Never put the outermost layer among the candidates, and look into sleeves, collar, and hem afterwards.
- Where shell and lining lie close together, move only the lining inwards, by 1 to 2 mm.

## Export
- Export the armature and the meshes with bones in the rest pose, scale applied, no leaf bones, and no animation. On a mesh with shape keys, the FBX export keeps either the keys or the effect of its modifiers, so apply the modifiers of every mesh before making the keys, and export with «Apply Modifiers» off.
- Read the FBX back into an empty Blender file and compare vertices, triangles, bones with their positions, materials, and how far each shape key moves. Done when nothing differs.

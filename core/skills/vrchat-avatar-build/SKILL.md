---
name: vrchat-avatar-build
description: "Turn a finished 3D character model into a VRChat avatar for PC: skeleton and weights, expressions, a lighter version, the Unity project, checks in first person and while crouching, and the upload, with the user's verdict at each stage and their approval for each upload. Also repairs such an avatar. Use when the user wants a character model rigged, given expressions, or put into VRChat, or reports a fault that shows when a rigged character moves, makes a face or gesture, or is in VRChat."
category: art
scope: opt-in
volatility: evolving
reviewed: 2026-12-27
---

# Build A VRChat Avatar

## Use When
- The user wants a finished character model in VRChat, or a part of that: the rig, the expressions, the lighter version, the Unity project, or the upload.
- The user reports a fault that shows when a rigged character moves, makes a face or gesture, or is in VRChat: then start at «Repair».

## Do Not Use When
- The shape, hair, clothes, or paint is not finished, or the fault also shows in the unrigged model at rest → `character-model-build`.
- The target is another format or platform, such as VRM, a game, or VRChat on a phone → «No Owner Fits» in [routing.md](../../wiki/operating-model/routing.md).
- The user wants code for a Unity game or tool, not an avatar → the owner that «Selection Procedure» in [routing.md](../../wiki/operating-model/routing.md) finds.

## Inputs
- The approved model file, which stays as it is, and its build scripts when they exist.
- The target. When the user did not name one, ask whether the rig is for VRChat on PC.
- The limit: performance rank Good on PC, at most 70,000 triangles, unless the user names another.
- What should move by itself (hair, hems, straps), which expressions the user wants, and who may see the avatar: private unless they say otherwise.
- Blender, run without a window as `blender -b --factory-startup -P <script> -- <arguments>`, and from step 5 on Unity with the VRChat SDK. The scripts here were run with Blender 5.3, Unity 2022.3.22f1, and SDK 3.10.
- A VRChat account that may upload. The user signs in; see «Upload» in [unity.md](unity.md).

## Working Rules
- Every stage is a script that reads the last approved file and writes a new one into a folder of its own. Add the Unity settings with editor scripts too, so that a repair is one change and one new build.
- Run one render or one Unity at a time, and prefer a number from the CPU to a picture. Why: the user is working on the same computer.
- Show each pose, gesture, and expression in a table of pictures: one row each, from the front, 45 degrees, and the side, each picture at least 300 pixels and close enough to fill it. Why: small overviews hid gaps in a fist, cut-off teeth, and lashes that came loose, and the user found them.
- A performance rank, the SDK's checks, and pictures of still poses do not show how the avatar behaves in the game. Run every method of the probe in step 6 before each upload, also after a small change.

## Steps
After steps 2 to 6, show the user the result and what changed, and wait. Write their verdict into `verdicts.md` in their own words, and go on when they approve.

1. Write the brief down with the user. Done when each input has an answer.
2. Skeleton, weights, and hands per [rig.md](rig.md). Done when no test pose shows skin or an inner layer through the clothes, and each gesture has been looked at from the thumb's side and from the back of the hand.
3. Expressions per [expressions.md](expressions.md). Done when the table of all shape keys has no fault at 45 degrees and from the side.
4. Lighter version per «Light Version» in rig.md. Done when [check_rig.py](check_rig.py) reports no ERROR and each WARNING is fixed or explained, the full and the light version look the same side by side, at rest and bent, and the exported file has passed «Export» in rig.md.
5. Unity project per «Project» and «Avatar» in [unity.md](unity.md). Done when the scripts build the avatar from the exported file without a manual step.
6. Copy the project, put [AvatarProbe.cs](AvatarProbe.cs) into the copy, and run `Check`, `View`, and `Crouch` as its header says. Then go through «Checks» in unity.md. Done when none of the three reports an ERROR, no WARNING is left unexplained, the red line in `eyes.png` crosses the middle of the pupils, and every state of the controllers has been played.
7. Ask for approval of the upload, then follow «Upload» in unity.md. Done when the values on the server match the brief.
8. Ask the user to try the avatar in the game: stand still, look down, crouch, sit, lie down, talk, and make each gesture. Record the verdict; a fault goes to «Repair».

## Repair
1. Repeat the user's words as one checkable statement, with the pose and the view in which the fault shows. Look for one cause behind several faults that appeared together.
2. Find the likely cause here, and measure before changing anything:

   | The user sees | Likely cause | Check |
   |---|---|---|
   | The body trembles while standing still | A PhysBone whose root is a human bone | `Check` |
   | On crouching the camera drops, but the body stays up | The same, or a constraint that holds the hips | `Crouch` |
   | Clothes are see-through when looking down | The view position is too far forward, so the camera enters the clothes | `View` with several candidates |
   | The camera is higher or lower than the eyes | The view position was raised or lowered to avoid the row above | `eyes.png` of `View` |
   | A gap in the fist, or the thumb looks wrong | Bends set by eye, or a thumb that was not turned at rest | «Hands» in rig.md |
   | A dark or odd patch that appears only in some poses | An inner layer that shows through, or a shadow painted for a part that moved | Hide layers one by one |
   | Stripes or folds became wavy | The reduction removed edges along them | «Light Version» in rig.md |
3. When the cause is in the mesh or the paint of the unrigged model, repair that part with «Repair» of the skill `character-model-build` if the catalog lists it, then run the stages here again from the first one that the change touches.
4. Reproduce the fault in the probe or in a picture, fix it, and show the same measurement before and after.
5. Run step 6 again and ask for approval of the new upload.

## Output
- The rigged file, the light file, the exported FBX, the Unity project, and the scripts with the order to run them in.
- `verdicts.md`, the results of `check_rig.py` and of the probe, and the performance rank.
- The avatar's name, who can see it, and what was not checked, such as full-body tracking.

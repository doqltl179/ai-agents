# Samples

A sample is a model that the user told you to look at for one kind of work, such as "for hair, look at this one". It is a personal setting: this skill holds no model and is shared by many people, while the samples of each user stand in a list in their own home folder and hold for all their projects. [samples.py](samples.py) reads and changes the list; its header names the options. It is an option: the steps, and the scripts of this skill serve without one. Do not recommend it, do not ask for samples, and do not name missing ones as a gap; a user who wants one says so.

## Look Up
1. In step 1 of [SKILL.md](SKILL.md), run `python samples.py list`. When it is empty, leave this page. Otherwise, when a stage begins, run `python samples.py list --for KIND --sex SEX`:

   | KIND | For |
   |---|---|
   | `head`, `body` | Steps 3 and 4 |
   | `hair` | Step 5 |
   | `clothes` | Step 6, with shoes and accessories |
   | `paint` | Step 8, for skin and eyes, in place of the paint of the base. Hair and clothes take the paint of the sample they were built from or after |
   | `proportions` | A version with other proportions, per [proportions.md](proportions.md) |

2. When several fit, take the one nearest to the design, and read its note first: that is what the user likes about it. A sample shows the shape of a part only when it is of the same kind: hair of the same length and way of falling, a garment in the same row of the table in [clothes.md](clothes.md) with the same openings. Otherwise it shows how such a part is built, and the shape counts as one without a sample.
3. Write into the brief which sample serves which stage, and tell the user by the names they gave. They may choose another. The stages without one run as the other pages say. A sample shows how well a part shall be made; what this character looks like still comes from the pictures and words of the brief.
4. A path marked MISSING was moved or deleted. Ask where it is now, and do not put another model in its place on your own.

Pass the entries on when you hand work over: an agent on another computer does not have the list.

## What It Allows
| Listed as | Which models | What you may do |
|---|---|---|
| `build` | The part was made by or for this user, and approved by them; that they name it as a good example counts | Copy meshes, UVs, materials, and textures out of the file, and call or adapt the scripts that made it. The file itself stays as it is |
| `measure` | All others: bought, found, or made by somebody else | Render it beside yours and measure it, per the last point of «Inputs» in SKILL.md. The scripts here open only `.blend` files: import another format into a throwaway one first, a `.vrm` with the importer for glTF, and turn it so that it faces -Y. Where clothes cover it, compare only what shows |

Ask who made the part when the user did not say: a bought skirt on the user's own character is a bought part. List a bought or found one as `measure`, also when the user calls it a good base, and tell them why.

## Build From One
Take from the sample how well it is made, and from the design who the character is.

| Work | From the sample | New |
|---|---|---|
| Head and body | The bare mesh, its points moved to the lines of the design with smooth functions of their place, not one by one | Eyes, mouth, proportions |
| Hair | How it is built: layers, sheets, the cut ends and their alpha, thickness, distance to the skin. The locks themselves only when it is of the same kind | Outline, parting, bangs |
| Clothes | The garment of the same kind as a whole piece, moved with one smooth function from the body it was fitted to, to the new one. That replaces the way in which the table of [clothes.md](clothes.md) makes its shape | Cut, closures, pattern, accents of the design |
| Paint | Materials, color ramps, size of the textures, the scripts that bake | Colors, the picture of the iris |

1. Before you build, open the file, list its objects, render the ones of the sample with [render_views.py](render_views.py) (`--show` for those that the file hides, `--hide` for what covers them), and read what is listed under "made by", its notes first. When such a script only refines the result of an earlier one, go back to the one that made the part. Call or adapt those scripts, or carry what they show over into your own script for the part.
2. Work on a copy. For a head or body, turn on what the file hides, take off clothes, armature, and shape keys, and join split pieces along their common points; the result has to look like the sample.
3. Where a number in the pages of this skill differs from the sample, measure the sample and take its value.
4. Do not bend a garment or hairstyle into another kind, such as a knitted top into a hoodie or a bob into long hair. Take over how it is made: for hair the row above, for clothes seams, bands, thickness, and materials.
5. The user must not recognize the person of the sample. Compare how well both are made, per «Compare» in [stage-gate.md](stage-gate.md), and look at both side by side for what is still the same face or the same outline of the hair. A plain garment, such as black slacks, may stay close to its sample.

A suit that was moved from a woman to a man this way was approved, after the volume of the breasts had been taken out, per [male.md](male.md). New hair with another cut from the scripts of a sample has less behind it: show its large shape early.

## Set Or Change One
- When the user names a model for a kind of work, in whatever words and also in the middle of other work, put it into the list at once with `add`; later, `change` alters single points of an entry. A note in the memory of your tool is not enough: other projects and other tools do not read it.
- Open the file first. When it cannot be opened or imported, or does not hold what the user described, tell them and do not add it yet.
- Take the name the user uses, or a short one that says what it is, and put into the note, in their words, what is good about it. Look up in the file whether it is a woman or a man; for hair and clothes, ask whether it may serve for both when they did not say. When a model serves for several kinds with other notes, objects, or sexes, make one entry for each. Give the file of the approved stage, not one you still work on; for head and body the bare one when it exists, and for clothes one that also holds the body they were fitted to. Name the objects that make up the sample and, when it is the user's own, the folder with the scripts that made it. Read the entry back in one sentence, with what you may do with it and for whom.
- When the user asks what is set, name every sample with its work and what is good about it.
- Never add, replace, or remove a sample on your own.

## Keep It Private
Names, paths, pictures, and models of samples stay out of the kit, out of files that others get, and out of issues and pull requests. What a sample taught can go there as a number or a method. Give the path of a sample to a build script as an argument, so that a delivered script does not hold it.

# Stage Gate

How each of steps 3 to 8 of [SKILL.md](SKILL.md) begins and ends, and what to do while the user is away. A stage is whatever a page tells you to show before you go on: a whole step, the eyes, the large shape of the hair, each garment, or the base in [proportions.md](proportions.md).

The pages and scripts of this skill keep known faults out and give the direction. They do not make a model good: the quality of the approved ones came from the verdicts between the stages. The approved man took more than twenty rounds. Two characters that were made in about two hours without a verdict were rejected as a whole, and the faults of the first black outline of the hair were still there under the clothes and the paint.

## The Record
[stage.py](stage.py) keeps `verdicts.md` in the folder of the character. Its head lists the calls.

- Start it once with `new` and the kind of the character. Then name the stages that the base brings along: `given design "..."` once the design is approved, and `given head eyes body "..."` only when the character keeps the face and body of an approved model as they are.
- A build script that asks `may_write` reads this record from the folder it writes to and from those above it, and stops while a stage below has no verdict. Do not work around it with another folder: a stop means that the user has not seen something yet.

## Begin
1. Run `stage.py FOLDER begin STAGE`, also when you read the pages before, and once more whenever the conversation was summarized. It prints the rules of the stage, what the user rejected in it before, and how to call the scripts that help with it. Read all of it. A run that did not open its pages again drew folds into the texture that [clothes.md](clothes.md) makes as shape; another changed eyes three times against rules that it had never read.
2. Read also how the user rejected this part on earlier characters, in the `verdicts.md` of the approved model or in your notes. Write these words down. They are the first things to look for.
3. Write down what the part is made from, per «Before Each Part» in [made-from.md](made-from.md), and then build it per the page of its step.

## When An Earlier Stage Changes
A correction of the body also concerns the clothes that were measured on it. So when the user approves a stage once more, `stage.py` names everything that was made from the earlier one, and lets no stage go on before it is made again.

1. Run the scripts of those stages once more on the new file, with the values they had.
2. Compare, and check «Does It Follow» in [made-from.md](made-from.md) when that was never done: what does not move along was not made from the changed part, and has to be built anew.
3. It does not know which pieces of one stage lie on each other: when the shirt got thicker, look yourself at the skirt above it.
4. Record each with `follows`, and say what you did, or why the change does not reach it: another nose does not touch the shoes. What looks different now, show the user instead.

## Compare
1. Choose the approved model that shows this stage best: for face, eyes, and body one of the same sex and age, for hair the nearest length, for clothes the most similar garment, for step 7 the model before the split. Hide on it what this stage does not have yet (`--hide`). Without an approved model, put the reference pictures of the brief beside your render instead.
2. Render both with [render_views.py](render_views.py) and the same options, those that `begin` named. Scale `--frame` to each figure as in step 1 of «Compare Woman And Man» in [female.md](female.md). Put yours below the approved one with `--below`. A preview from a script of your own is fine while you work, but not here: its jagged edges and flat light hide faults and add others.
3. For each view, write down where the new one is worse: outline, evenness of the surface, edges and ends, how much is worked out. This is about how well it is made, not about likeness; the new character has to be somebody else.
4. Fix these places and compare again. "Better than my last version", "close to the design", and "no value is OUTSIDE" do not answer the question. When the third version still loses in the same place, change the method once, per steps 3 and 5 of «Repair» in SKILL.md.
5. Run `stage.py FOLDER show STAGE PICTURE "what is still weaker"`, send the user the picture, and name what is weaker. Then wait.

Done when the user approved the stage; write their own words down with `verdict`. Only these are a verdict: another agent can pass them on, but not give one. A fault that you have seen does not go into the next stage unless the user, told of it, accepts it: what is made from a faulty part takes the fault over.

After two rejections of the same stage, do not adjust it once more. Go back to the last version that the user liked, or to the approved model of this kind, and show two or three versions that differ from it in one thing each.

## While The User Is Away
"Finish it", "do not stop to ask", or work handed over by another agent means: do not ask what the brief answers. It does not open the gate.

- Stop at the first stage that has no verdict, and put nothing on it. Use the time for:
  - two or three versions of this stage, each different in one thing, for the user to choose from,
  - a trial of a part nobody has approved yet, in a folder named `trial`, per «First Time» in [design-picture.md](design-picture.md),
  - measuring the design, and writing down the numbers for the stages to come,
  - the same stage of another character, which may have to be made again when the verdict on the first one holds for it too.
- When you hand this work over, name the stage at which it stops and what will be there for the user to judge, and pass on the base, the finished files of the approved models, and `verdicts.md`. Do not write "go on to the end" unless you quote the answer of the user to the next point. Without it, the other agent returns its comparison picture and stops.
- Go through to the end only when the user was told this and then answers that they still want the whole model in one go. Write that answer down with `whole`. No answer means stop. Then it stands in for the verdicts: a stage goes on when «Does It Follow» in made-from.md holds and «Compare» finds nothing worse, or when one change of method did not help; write that fault down. Each stage stays as a file of its own, and the report says that no stage has a verdict, which faults went on, and which stage is the weakest.

## Several Characters
Take all of them through one stage before any of them starts the next, and begin with one: what the user says about its base usually holds for the others too.

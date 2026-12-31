# Stage Gate

How each of steps 3 to 8 of [SKILL.md](SKILL.md) begins and ends, and what to do while the user is away. A stage is whatever a page tells you to show before you go on: a whole step, the large shape of the hair, each garment, or the base in [proportions.md](proportions.md).

The pages of this skill help to find faults. They do not make a model good: the quality of the approved ones came from the verdicts between the stages. The approved man took more than twenty rounds. Two characters that were made in about two hours without a verdict were rejected as a whole, and the faults of the first black outline of the hair were still there under the clothes and the paint.

## Begin
1. Open the page of this step again, also when you read it before, and once more whenever the conversation was summarized. The rejected run did not, and drew folds into the texture that [clothes.md](clothes.md) makes as shape.
2. Read `verdicts.md`, also the one of the approved model, and write down which words the user used when they rejected such a part. These are the first things to look for.

## Compare
1. Choose the approved model that shows this stage best: for face and body one of the same sex, for hair the nearest length, for clothes the most similar garment, for step 7 the model before the split. Hide on it what this stage does not have yet (`--hide`). Without an approved model, put the reference pictures of the brief beside your render instead.
2. Render both with [render_views.py](render_views.py) and the same options: `--clay --views 0,35,90,180`, for hair and clothes once more with `--silhouette` instead of `--clay`, for step 8 with neither. Scale `--frame` to each figure as in step 1 of «Compare Woman And Man» in [female.md](female.md); one picture serves both comparisons. Put the sheets below each other. A preview from a script of your own is fine while you work, but not here: its jagged edges and flat light hide faults and add others.
3. For each view, write into `verdicts.md`, marked as your own check, where the new one is worse: outline, evenness of the surface, edges and ends, how much is worked out. This is about how well it is made, not about likeness; the new character has to be somebody else.
4. Fix these places and compare again. "Better than my last version" and "close to the design" do not answer the question. When the third version still loses in the same place, change the method once, per steps 3 and 5 of «Repair» in SKILL.md.
5. Show the user the picture, and name what is still weaker. Then wait for the verdict.

Done when the user approved the stage. Only their own words are a verdict: another agent can pass them on, but not give one. A fault that you have seen does not go into the next stage unless the user, told of it, accepts it; whatever is put on it would have to be made again.

## While The User Is Away
"Finish it", "do not stop to ask", or work handed over by another agent means: do not ask what the brief answers. It does not open the gate.

- Stop at the first stage that has no verdict, and put nothing on it. Use the time for:
  - two or three versions of this stage, each different in one thing, for the user to choose from,
  - a trial of a part nobody has approved yet, per «First Time» in [design-picture.md](design-picture.md),
  - measuring the design, and scripts that build faster,
  - the same stage of another character, which may have to be made again when the verdict on the first one holds for it too.
- When you hand this work over, name the stage at which it stops and what will be there for the user to judge, and pass on the base, the finished files of the approved models, and `verdicts.md`. Do not write "go on to the end" unless you quote the answer of the user to the next point. Without it, the other agent returns its comparison picture and stops.
- Go through to the end only when the user was told this and then answers that they still want the whole model in one go. No answer means stop. Then this answer stands in for the verdicts: a stage goes on when «Compare» finds nothing worse, or when one change of method did not help; write that fault down. Each stage stays as a file of its own, and the report says that no stage has a verdict, which faults went on, and which stage is the weakest.

## Several Characters
Take all of them through one stage before any of them starts the next, and begin with one: what the user says about its base usually holds for the others too.

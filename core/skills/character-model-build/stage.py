"""Keep the stages of a character in order: print the rules when one begins, and remember what the user said about it.

    python -X utf8 stage.py FOLDER new woman|man|child|chibi          start the record, FOLDER/verdicts.md
    python -X utf8 stage.py FOLDER begin STAGE                        print the rules of the stage and what was rejected before
    python -X utf8 stage.py FOLDER show STAGE PICTURE "what is still weaker than the model beside it"
    python -X utf8 stage.py FOLDER verdict STAGE approved|rejected|dropped "the words of the user"
    python -X utf8 stage.py FOLDER given STAGE ... "where these come from"     stages that a finished, approved model brings along
    python -X utf8 stage.py FOLDER follows STAGE ... "how it was made again, or why the change does not reach it"
    python -X utf8 stage.py FOLDER whole "the words of the user"      after «While The User Is Away» in stage-gate.md was told and answered
    python -X utf8 stage.py FOLDER                                    print where each stage is

STAGE is design, head, eyes, body, hair, clothes, parts, paint, or final. A piece has its own name behind a colon: clothes:shirt,
hair:shape. A stage begins when the user approved those that it stands on; otherwise this ends with 2 and names them. hair:length,
hair that lies on the clothes, stands on the clothes as well. When the user approves a stage once more, such as a corrected body,
whatever was made from the earlier one is outdated until follows or a new verdict says that it was made again. A script that builds
can ask the same question about the file that it will write, with may_write. In a folder named trial nothing waits: what lies there
is a try for yourself, and no stage of the character may be built on it.
The exit code is 0, 1 when the call is wrong, and 2 when the stage may not go on.
"""
from __future__ import annotations

import argparse
import datetime
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
RECORD = "verdicts.md"
KINDS = ("woman", "man", "child", "chibi")
LINE = re.compile(r"^- (\d{4}-\d\d-\d\d) ([\w:.-]+) \| (\w+) \|(?: (.*))?$")
HEADER = """# Verdicts

One line for each event, written by stage.py of the skill character-model-build. Notes may stand below or between the lines.

"""
MADE = ("made-from.md", "Before Each Part")
FOLLOW = ("made-from.md", "Does It Follow")
# For each stage: what it stands on, the text to follow, the scripts that help with it, and how to show it.
STAGES = {
    "design": ((), (("design-picture.md", None), ("made-from.md", "Read A Design For Its Causes")), "", "one rough figure from all sides"),
    "head": (("design",), (MADE, ("made-from.md", "Head"), ("head-and-face.md", "Order"), ("head-and-face.md", "Proportions"), ("head-and-face.md", "Faults To Look For")),
             "prepare_base.py, measure_base.py", "bald, --clay --views 0,35,65,90,120"),
    "eyes": (("head",), (MADE, ("made-from.md", "Eyes"), ("head-and-face.md", "Choose The Eyes"), ("head-and-face.md", "Eyes"), ("paint.md", "Eyes"), FOLLOW),
             "", "two or three versions, painted, each on the whole face, --views 0,45,90, next to an approved face of the same kind"),
    "body": (("head", "eyes"), (MADE, ("made-from.md", "Body"), ("body.md", "Shape")), "measure_base.py", "the whole figure without hair, --clay --views 0,45,90,180"),
    "hair": (("body",), (MADE, ("made-from.md", "Hair"), ("hair.md", None), FOLLOW), "check_follow.py", "--silhouette, then --clay, --views 0,40,90,135,180,0:60"),
    "clothes": (("body",), (MADE, ("made-from.md", "Clothes"), ("clothes.md", None), FOLLOW), "check_follow.py", "this piece on the whole figure, --clay and --silhouette --views 0,40,90,180"),
    "parts": (("hair", "clothes"), (("body.md", "Parts"),), "", "the whole figure, the same as before"),
    "paint": (("parts",), (("paint.md", None),), "", "the whole figure and the whole face, --views 0,40,90,180"),
    "final": (("paint",), (), "check_model.py", "the poses of step 9 in SKILL.md"),
}
# A piece that stands on more than the other pieces of its stage.
ALSO = {"hair:length": ("clothes",)}
# The stages from which each one takes its size, its place, or its shape: when one of them changes, it has to be made again.
TAKES = {"eyes": ("head",), "body": ("head",), "hair": ("head", "eyes", "body"), "clothes": ("body",), "parts": ("head", "body"),
         "paint": ("eyes", "hair", "clothes", "parts"), "final": ("paint",)}
# What each stage adds for this kind of character: every section of female.md and male.md belongs to at least one stage.
COMPARE = ("female.md", "Compare Woman And Man")
SMALL = {"design": (("proportions.md", "Age Before Proportion"),), "hair": (("proportions.md", "Head"),), "clothes": (("proportions.md", "Outfit"),),
         **dict.fromkeys(("head", "eyes", "body"), (("proportions.md", None),))}
OWN = {
    "woman": {"head": (("female.md", "Choose The Base First"), ("female.md", "Measures"), COMPARE), "eyes": (("female.md", "Measures"),),
              "body": (("female.md", "Measures"), COMPARE), "paint": (("female.md", "Choose The Base First"),)},
    "man": {"design": (("male.md", "Decide First"),), "head": (("male.md", "Order"), ("male.md", "Face"), COMPARE), "eyes": (("male.md", "Face"),),
            "body": (("male.md", "Body"), COMPARE), "hair": (("male.md", "Hair"),),
            "clothes": (("male.md", "Clothes Taken From A Female Version"),), "paint": (("male.md", "Face"),)},
    "child": SMALL,
    "chibi": SMALL,
}


class Stop(Exception):
    """The call is right, but the stage may not go on."""


def read(path: Path) -> list[tuple[str, str, str, str]]:
    """The events as (date, stage, what, words)."""
    text = path.read_text(encoding="utf-8") if path.is_file() else ""
    return [(m[1], m[2], m[3], m[4] or "") for m in map(LINE.match, text.splitlines()) if m]


def write(path: Path, stage: str, what: str, words: str) -> None:
    words = " ".join(words.split())
    text = path.read_text(encoding="utf-8") if path.is_file() else HEADER
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"{text.rstrip()}\n{'' if LINE.match(text.rstrip().splitlines()[-1]) else chr(10)}- {datetime.date.today()} {stage} | {what} | {words}\n",
                    encoding="utf-8", newline="\n")


def state(events) -> dict:
    """For each stage and piece, its last event out of begun, shown, approved, and rejected."""
    out: dict = {}
    for _, stage, what, _ in events:
        if what in ("begun", "shown", "approved", "rejected"):
            out[stage] = what
        elif what == "dropped":
            out.pop(stage, None)
    return out


def passes(events) -> tuple[str, ...]:
    """What counts as a yes: the approval of the user, and also «shown» when they want the whole model in one go."""
    return ("approved", "shown") if any(what == "whole" for _, _, what, _ in events) else ("approved",)


def closure(stage: str, table) -> list[str]:
    """Every stage that this one reaches in a table of stages, in their order."""
    found, todo = [], [*table(stage.split(":")[0]), *ALSO.get(stage, ())]
    while todo:
        name = todo.pop(0)
        if name not in found:
            found.append(name)
            todo += table(name)
    return [name for name in STAGES if name in found]


def outdated(events) -> dict[str, list[str]]:
    """For each stage or piece with a yes, the stages from which it takes its shape that got theirs again after it."""
    yes, now, last, changed = passes(events), state(events), {}, {}
    for i, (_, name, what, _) in enumerate(events):
        if what in (*yes, "follows"):
            last[name] = i
        if what in yes:
            changed[name.split(":")[0]] = i
    out = {name: [low for low in closure(name, lambda s: TAKES.get(s, ())) if changed.get(low, -1) > last[name]]
           for name, what in now.items() if what in yes}
    return {name: low for name, low in out.items() if low}


def missing(events, stage: str) -> list[str]:
    """The stages below this one without the approval of the user."""
    now, out, good = state(events), [], passes(events)
    for name in closure(stage, lambda s: STAGES[s][0]):
        pieces = {k: v for k, v in now.items() if k.split(":")[0] == name}
        out += [k for k, v in pieces.items() if v not in good] or ([] if pieces else [name])
    kind = stage.split(":")[0]
    if ":" in stage:                       # the pieces of one stage come one after the other as well
        out += [k for k, v in now.items() if k != stage and k.split(":")[0] == kind and v not in good]
    return out


def waits(events, stage: str) -> str | None:
    """Why this stage may not go on, or None."""
    low = missing(events, stage)
    if low:
        return f"{stage} stands on {', '.join(low)}, and the user has not approved that"
    below = closure(stage, lambda s: STAGES[s][0])
    old = {name: since for name, since in outdated(events).items() if name.split(":")[0] in below}
    if old:
        return (f"{stage} stands on " + "; ".join(f"{name}, which was made before {', '.join(since)} changed" for name, since in old.items())
                + ". Build it again from the new file with the same script, compare, and record it with follows; when it looks different now, show it")
    return None


def find(path) -> Path | None:
    """The record that belongs to a file, in its folder or up to four above."""
    path = Path(path).resolve()
    return next((p / RECORD for p in list(path.parents)[:5] if (p / RECORD).is_file()), None)


def is_trial(folder) -> bool:
    return "trial" in Path(folder).resolve().parts


def refuse(out, stage: str) -> str | None:
    """Why a script may not write this file, or None. Prints a note when nobody keeps a record."""
    if is_trial(Path(out).parent):
        return None
    record = find(out)
    if record is None:
        print(f"NOTE no {RECORD} belongs to this file; stage.py starts one, and prints the rules of the stage «{stage}»")
        return None
    why = waits(read(record), stage)
    return f"{why}. Do that first, or build into a folder named trial" if why else None


def may_write(out, stage: str) -> bool:
    """For scripts that save a stage: says why not, and makes the folder."""
    reason = refuse(out, stage)
    if reason:
        print(f"STOP {reason}")
    else:
        Path(out).resolve().parent.mkdir(parents=True, exist_ok=True)
    return reason is None


def section(page: str, title: str | None) -> str:
    text = (HERE / page).read_text(encoding="utf-8")
    if title is None:
        return text[text.index("\n# ") + 1 if not text.startswith("# ") else 0:].strip()
    part = re.search(rf"^## {re.escape(title)}\n.*?(?=^## |\Z)", text, re.M | re.S)
    if not part:
        raise KeyError(f"{page} has no section «{title}»")
    return part[0].strip()


def pages(stage: str, kind: str) -> tuple[tuple[str, str | None], ...]:
    stage = stage.split(":")[0]
    return STAGES[stage][1] + OWN[kind].get(stage, ())


def calls(tool: str) -> str:
    """The command lines from the head of a script."""
    lines = (HERE / tool).read_text(encoding="utf-8").split('"""')[1].splitlines()
    first = next(i for i, line in enumerate(lines) if line.startswith("    blender "))
    last = next((i for i in range(first, len(lines)) if not lines[i].strip()), len(lines))
    return "\n".join(lines[first:last]).replace(f"-P {tool}", f'-P "{HERE.as_posix()}/{tool}"')


def begin(path: Path, stage: str) -> list[str]:
    events = read(path)
    why = waits(events, stage)
    if why and not is_trial(path.parent):
        raise Stop(f"{why}. What the user has not approved, you show, and wait, or make more versions of it; see «While The User Is Away» in stage-gate.md")
    kind = next((words for _, _, what, words in events if what == "kind"), "woman")
    said = [(day, words) for day, name, what, words in events if name.split(":")[0] == stage.split(":")[0] and what == "rejected"]
    own = [words for _, name, what, words in events if name == stage and what == "rejected"]
    out = [f"######## {page}" + (f" «{title}»" if title else "") + "\n\n" + section(page, title) for page, title in pages(stage, kind)]
    _, _, tool, views = STAGES[stage.split(":")[0]]
    out.append("######## Now")
    if stage in outdated(events):
        out.append(f"{stage} was made before {', '.join(outdated(events)[stage])} changed: build it again from the new file first.")
    if MADE in STAGES[stage.split(":")[0]][1]:
        out.append("Write into the head of the build script: the approved file that it opens and what it measures there, the few values that it adds, and what "
                   "follows from both. An outline that you typed in from the picture is a fault, also when it looks like the picture.")
    if said:
        out.append("The user rejected this before. Each of these has to be gone in the next picture:\n" + "\n".join(f"- {day}: {words}" for day, words in said))
    if len(own) >= 2:
        out.append(f"{stage} was rejected {len(own)} times. Do not adjust it once more: go back to the last version that the user liked, or to the approved model of "
                   "this kind, and show two or three versions that differ from it in one thing each.")
    if tool:
        out.append(f"{tool} can measure or check it. The head of each script explains its options:\n" + "\n".join(map(calls, tool.split(", "))))
    out.append(f"Show: {views}. Put it below the approved model in the same frame, write down what is weaker, and repair that first.")
    write(path, stage, "begun", "")
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="stage.py", description=__doc__.split("\n")[0])
    parser.add_argument("folder", type=Path)
    parser.add_argument("what", nargs="?", choices=("new", "begin", "show", "verdict", "given", "follows", "whole"))
    parser.add_argument("words", nargs="*")
    args = parser.parse_args(argv)
    path, words, need = args.folder / RECORD, args.words, {"new": 1, "begin": 1, "show": 3, "verdict": 3, "whole": 1}
    if args.what in need and len(words) != need[args.what]:
        parser.error(f"{args.what} takes {need[args.what]} value{'s' if need[args.what] > 1 else ''}; the head of this script shows them")
    if args.what in ("given", "follows") and len(words) < 2:
        parser.error(f"{args.what} takes one stage or more, and {'where they come from' if args.what == 'given' else 'what you did or why it stays'}")
    for name in words[:1] if args.what in ("begin", "show", "verdict") else words[:-1] if args.what in ("given", "follows") else ():
        if name.split(":")[0] not in STAGES:
            parser.error(f"there is no stage {name}; known are {', '.join(STAGES)}")
    if args.what != "new" and not path.is_file():
        parser.error(f"{args.folder} has no {RECORD}; start it with: stage.py FOLDER new KIND")
    if args.what == "new":
        if path.is_file():
            parser.error(f"{path} exists already")
        if words[0] not in KINDS:
            parser.error(f"the kind is one of {', '.join(KINDS)}")
        write(path, "character", "kind", words[0])
    elif args.what == "begin":
        print("\n\n".join(begin(path, words[0])))
    elif args.what == "show":
        if not (args.folder / words[1]).is_file() and not Path(words[1]).is_file():
            parser.error(f"there is no picture {words[1]}")
        if len(words[2].split()) < 3:
            parser.error("say what is weaker than the model beside it, in a sentence; for nothing, say where you looked")
        write(path, words[0], "shown", f"{words[1]} ; weaker: {words[2]}")
        print("Send the user this picture, say what is still weaker, and wait. Only their words are a verdict.")
    elif args.what == "verdict":
        if words[1] not in ("approved", "rejected", "dropped"):
            parser.error("the verdict is approved, rejected, or dropped")
        if words[1] != "dropped" and state(read(path)).get(words[0]) not in ("shown", "approved", "rejected"):
            raise Stop(f"{words[0]} was not shown yet; a verdict needs a picture that the user saw")
        write(path, words[0], words[1], words[2])
    elif args.what == "given":
        for name in sorted(words[:-1], key=lambda n: list(STAGES).index(n.split(":")[0])):   # what others are made from comes first
            write(path, name, "approved", words[-1])
    elif args.what == "follows":
        now = state(read(path))
        for name in words[:-1]:
            if now.get(name) not in passes(read(path)):
                raise Stop(f"{name} has no approval that could go on; show it")
        for name in words[:-1]:
            write(path, name, "follows", words[-1])
    elif args.what == "whole":
        write(path, "all", "whole", words[0])
    if args.what != "begin":
        events = read(path)
        now = state(events)
        for stage in STAGES:
            pieces = {k: v for k, v in now.items() if k.split(":")[0] == stage}
            for name, what in (pieces or {stage: ""}).items():
                low = missing(events, name) if what != "approved" else []
                old = outdated(events).get(name)
                print(f"{name:20} {what or '-':10}" + (f" waits for {', '.join(low)}" if low else "") + (f" made before {', '.join(old)} changed" if old else ""))
    return 0


def run(argv: list[str] | None = None) -> int:
    try:
        return main(argv)
    except Stop as stop:
        print(f"STOP {stop}")
        return 2
    except SystemExit as stop:
        return 1 if stop.code else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(run())

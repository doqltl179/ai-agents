"""Keep the list of sample models that this user chose: which model to look at for which kind of work. Needs no Blender.

    python samples.py [--file LIST] list [--for KIND] [--sex woman|man]
    python samples.py [--file LIST] add --name NAME --for KIND [--for KIND ...] --sex woman|man|both --model FILE
        --use build|measure [--objects PATTERN ...] [--made-by PATH ...] [--note TEXT]
    python samples.py [--file LIST] change --name NAME [--new-name NAME] [any option of add]
    python samples.py [--file LIST] remove --name NAME

KIND is head, body, hair, clothes, paint, or proportions. --sex says for which characters the sample serves; list --sex
also shows those for both, which a head, a body, and paint, that is skin and eyes, cannot be. --use build means that the model may be copied from; measure, that it may only be measured and
compared. --objects names the objects that make up the sample in its file, with * for any text, the way --show of
render_views.py takes them; --made-by names the scripts or notes that made it. change alters only what is given and
prints the entry before and after.

The list is a personal setting and lies in the home folder of the user, in .agentkit/character-samples.json, so that it
holds for all their projects and gets into none of them; --file names another place. It holds paths, no models. The exit
code is 0, 1 when a path is gone or an entry is refused, and 2 when the list cannot be read or written or an option is
wrong.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

KINDS = ("head", "body", "hair", "clothes", "paint", "proportions")
OF_ONE_SEX = ("head", "body", "paint")
SEXES = ("woman", "man", "both")
SHOWN = {"both": "woman and man"}
USES = {"build": "build from it", "measure": "measure and compare only"}


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="samples.py")
    parser.add_argument("--file", type=Path, default=Path.home() / ".agentkit" / "character-samples.json")
    commands = parser.add_subparsers(dest="command", required=True)
    show = commands.add_parser("list")
    show.add_argument("--for", dest="kind", choices=KINDS)
    show.add_argument("--sex", choices=("woman", "man"))
    for command, needed in (("add", True), ("change", False)):
        entry = commands.add_parser(command)
        entry.add_argument("--name", required=True)
        entry.add_argument("--for", dest="kinds", action="append", required=needed, choices=KINDS)
        entry.add_argument("--sex", required=needed, choices=SEXES)
        entry.add_argument("--model", type=Path, required=needed)
        entry.add_argument("--use", required=needed, choices=tuple(USES))
        entry.add_argument("--objects", action="extend", nargs="*", metavar="PATTERN")
        entry.add_argument("--made-by", action="extend", type=Path, nargs="*", metavar="PATH")
        entry.add_argument("--note")
        if not needed:
            entry.add_argument("--new-name")
    remove = commands.add_parser("remove")
    remove.add_argument("--name", required=True)
    return parser.parse_args(argv)


def fault(sample: object) -> str | None:
    """What is wrong with one entry of the list, which the user may have edited by hand."""
    if not isinstance(sample, dict):
        return "is not an object"
    for key in ("name", "model"):
        if not isinstance(sample.get(key), str) or not sample[key]:
            return f"has no {key}"
    kinds = sample.get("for")
    if not isinstance(kinds, list) or not kinds or any(kind not in KINDS for kind in kinds):
        return f"needs a list of {', '.join(KINDS)} under \"for\""
    if sample.get("use") not in tuple(USES):   # a tuple, since a list written by hand cannot be looked up in a dict
        return f"needs {' or '.join(USES)} under \"use\""
    if sample.get("sex") not in SEXES:
        return f"needs {', '.join(SEXES[:-1])}, or {SEXES[-1]} under \"sex\""
    if sample["sex"] == "both" and set(kinds) & set(OF_ONE_SEX):
        return f"needs woman or man for {', '.join(OF_ONE_SEX)}; give other kinds that serve both an entry of their own"
    for key in ("objects", "made_by"):
        if not isinstance(sample.get(key, []), list) or not all(isinstance(v, str) for v in sample.get(key, [])):
            return f"needs a list of texts under \"{key}\""
    return None if isinstance(sample.get("note", ""), str) else "needs a text under \"note\""


def read(path: Path) -> list[dict]:
    """The samples; ValueError names what is wrong, so that a damaged list is never written over."""
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except ValueError as error:   # also text that is not UTF-8
        raise ValueError(f"{path} is damaged: {error}") from error
    samples = data.get("samples") if isinstance(data, dict) else None
    if not isinstance(samples, list):
        raise ValueError(f"{path} has no list \"samples\"")
    for number, sample in enumerate(samples, 1):
        wrong = fault(sample)
        if wrong:
            raise ValueError(f"{path}: sample {number} {wrong}")
        if any(other["name"] == sample["name"] for other in samples[:number - 1]):
            raise ValueError(f"{path}: two samples are called {sample['name']}")
    return samples


def write(path: Path, samples: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    draft = path.with_name(path.name + ".new")
    draft.write_text(json.dumps({"samples": samples}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(draft, path)


def gone(sample: dict) -> list[str]:
    return ([] if Path(sample["model"]).is_file() else [sample["model"]]) + [p for p in sample.get("made_by", []) if not Path(p).exists()]


def describe(sample: dict) -> str:
    missing = gone(sample)

    def place(path: str) -> str:
        return path + ("   MISSING" if path in missing else "")
    lines = [f"{sample['name']}: {', '.join(sample['for'])}, {SHOWN.get(sample['sex'], sample['sex'])}",
             f"  use      {USES[sample['use']]}",
             f"  model    {place(sample['model'])}"]
    if sample.get("objects"):
        lines.append("  objects  " + " ".join(f'"{pattern}"' for pattern in sample["objects"]))
    lines += [f"  made by  {place(path)}" for path in sample.get("made_by", [])]
    if sample.get("note"):
        lines.append(f"  note     {sample['note']}")
    return "\n".join(lines)


def run(args: argparse.Namespace) -> int:
    samples = read(args.file)
    if args.command == "list":
        found = [s for s in samples if args.kind in (None, *s["for"]) and (not args.sex or s["sex"] in (args.sex, "both"))]
        print("\n".join(describe(s) for s in found) or "no sample")
        return int(any(gone(s) for s in found))
    old = next((s for s in samples if s["name"] == args.name), None)
    if args.command == "add":
        if old:
            print(f"the name is taken; use change, or another name:\n{describe(old)}", file=sys.stderr)
            return 1
    elif not old:
        print(f"no sample is called {args.name}", file=sys.stderr)
        return 1
    if args.command == "remove":
        write(args.file, [s for s in samples if s is not old])
        print("removed " + describe(old))
        return 0
    new_name = getattr(args, "new_name", None)
    if new_name and new_name != args.name and any(s["name"] == new_name for s in samples):
        print(f"the name is taken: {new_name}", file=sys.stderr)
        return 1
    given = {"name": new_name or args.name, "for": args.kinds and list(dict.fromkeys(args.kinds)), "sex": args.sex,
             "use": args.use, "model": args.model and args.model.resolve().as_posix(), "objects": args.objects,
             "made_by": args.made_by if args.made_by is None else [p.resolve().as_posix() for p in args.made_by],
             "note": args.note}
    new = {**(old or {}), **{key: value for key, value in given.items() if value is not None}}
    if fault(new):   # such as an empty name, which would make the whole list unreadable
        print(f"the sample {fault(new)}", file=sys.stderr)
        return 1
    lost = [path for path in gone(new) if not old or path not in gone(old)]
    if lost:
        print(f"no such file: {', '.join(lost)}", file=sys.stderr)
        return 1
    write(args.file, [new if s is old else s for s in samples] if old else [*samples, new])
    if old:
        print("before " + describe(old))
    print(("after " if old else "added ") + describe(new))
    return 0


def main(argv: list[str]) -> int:
    args = parse_args(argv)
    try:
        return run(args)
    except (OSError, ValueError) as error:
        print(error, file=sys.stderr)
        return 2


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main(sys.argv[1:]))

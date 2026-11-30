#!/usr/bin/env python3
"""Compare the two locked Erhai trees without merging them."""

import argparse
import json
from pathlib import Path
import subprocess


def git(repo, *args, stdin=None):
    return subprocess.run(
        ["git", "-C", repo, *args], input=stdin, text=True,
        stdout=subprocess.PIPE, check=True,
    ).stdout


def audit(repo, pin):
    tip = pin["commit"]
    stable = pin["stable_base"]
    series_base = pin["patch_series_base"]
    for base in (stable, series_base):
        git(repo, "merge-base", "--is-ancestor", base, tip)

    series = f"{series_base}..{tip}"
    entries = git(
        repo, "log", "--first-parent", "--no-merges", "--reverse",
        "--format=%H%x09%s", series,
    )
    subjects = dict(line.split("\t", 1) for line in entries.splitlines())
    patch_ids = {}
    with subprocess.Popen(
        [
            "git", "-C", repo, "log", "--first-parent", "--no-merges",
            "--no-ext-diff", "--no-renames", "--format=commit %H", "-p", series,
        ],
        stdout=subprocess.PIPE,
    ) as patches:
        result = subprocess.run(
            ["git", "patch-id", "--stable"], stdin=patches.stdout,
            stdout=subprocess.PIPE, text=True, check=True,
        )
        if patches.wait():
            raise RuntimeError(f"could not read patch series {series}")
    for line in result.stdout.splitlines():
        patch_id, commit = line.split()
        patch_ids[commit] = patch_id

    files = git(repo, "diff", "--no-renames", "--name-status", stable, tip)
    return subjects, patch_ids, files


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repository", help="Git checkout with both histories")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    lock = json.loads((Path(__file__).resolve().parents[1] / "sources.lock").read_text())
    pins = {name: lock[f"{name}_kernel"] for name in ("ubuntu", "omarchy")}
    ubuntu = audit(args.repository, pins["ubuntu"])
    omarchy = audit(args.repository, pins["omarchy"])

    args.output.mkdir(parents=True, exist_ok=True)
    for name, data, other in (("ubuntu", ubuntu, omarchy), ("omarchy", omarchy, ubuntu)):
        subjects, ids, files = data
        peer_ids = {}
        for commit, patch_id in other[1].items():
            peer_ids.setdefault(patch_id, []).append(commit)
        rows = ["commit\tpatch_id\tstatus\tpeer_commits\tsubject"]
        for commit, subject in subjects.items():
            patch_id = ids.get(commit, "")
            peers = peer_ids.get(patch_id, [])
            status = "shared" if peers else "review" if patch_id else "no-patch-id"
            rows.append("\t".join((commit, patch_id, status, ",".join(peers), subject)))
        (args.output / f"{name}-series.tsv").write_text("\n".join(rows) + "\n")
        (args.output / f"{name}-paths.tsv").write_text(files)
        print(f"{name}: {len(subjects)} commits, "
              f"{sum(row.split(chr(9))[2] == 'shared' for row in rows[1:])} exact shared patches, "
              f"{len(files.splitlines())} changed paths against stable")


if __name__ == "__main__":
    main()

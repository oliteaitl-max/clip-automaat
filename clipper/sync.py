"""Veilig opslaan in git als meerdere runs tegelijk de status wijzigen.

Gebruik: python3 -m clipper.sync "commitbericht" pad1 pad2 ...
state/state.json wordt samengevoegd (done_slots en tellers van beide kanten),
log/posts.csv krijgt de regels van beide kanten. Andere paden: deze run wint.
Alleen standaard-Python.
"""
import json
import os
import subprocess
import sys


def git(*a, check=True, capture=False):
    r = subprocess.run(["git", *a], check=check, capture_output=capture, text=True)
    return r.stdout if capture else r.returncode


def merge_state(ours, theirs):
    out = dict(theirs)
    for k, v in ours.items():
        tv = theirs.get(k)
        if k == "done_slots":
            out[k] = list(dict.fromkeys((tv or []) + v))[-120:]
        elif isinstance(v, dict) and isinstance(tv, dict):
            m = dict(tv)
            for kk, vv in v.items():
                m[kk] = max(vv, tv.get(kk, vv)) if isinstance(vv, (int, float)) else vv
            out[k] = m
        elif isinstance(v, list) and isinstance(tv, list):
            out[k] = list(dict.fromkeys(tv + v))[-300:]
        else:
            out[k] = v
    return out


def main():
    msg, paths = sys.argv[1], sys.argv[2:]
    git("config", "user.name", "clip-automaat")
    git("config", "user.email", "41898282+github-actions[bot]@users.noreply.github.com")
    for attempt in range(5):
        git("fetch", "-q", "origin", "main")
        for p in paths:
            remote = subprocess.run(["git", "show", f"origin/main:{p}"], capture_output=True, text=True)
            if remote.returncode != 0:
                continue
            if p.endswith("state.json"):
                ours = json.load(open(p, encoding="utf-8"))
                merged = merge_state(ours, json.loads(remote.stdout))
                json.dump(merged, open(p, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
            elif p.endswith(".csv"):
                mine = open(p, encoding="utf-8").read().splitlines()
                theirs = remote.stdout.splitlines()
                rows = list(dict.fromkeys(theirs + mine))
                open(p, "w", encoding="utf-8").write("\n".join(rows) + "\n")
        git("reset", "-q", "origin/main")  # index = nieuwste stand; alleen onze paden toevoegen
        present = [p for p in paths if os.path.exists(p)]
        if present:
            git("add", "-A", "--", *present)
        if git("diff", "--cached", "--quiet", check=False) == 0:
            print("Niets op te slaan.")
            return
        git("commit", "-q", "-m", msg)
        if git("push", "-q", "origin", "HEAD:main", check=False) == 0:
            print("Opgeslagen.")
            return
        print(f"Push geweigerd, opnieuw ({attempt + 1})")
    sys.exit("Opslaan mislukt na 5 pogingen")


if __name__ == "__main__":
    main()

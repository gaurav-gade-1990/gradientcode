"""Build every problem into web/public/problems/<slug>.json plus index.json, and copy the harness.

    python3 scripts/build.py
"""

import json
import os
import shutil
import sys

from lib import CATEGORIES, ROOT, TRACKS, build_problem, problem_dirs, summary

OUT = os.path.join(ROOT, "web", "public", "problems")


def main():
    os.makedirs(OUT, exist_ok=True)
    for f in os.listdir(OUT):
        if f.endswith(".json"):
            os.remove(os.path.join(OUT, f))
    index = []
    skipped = []
    for path in problem_dirs():
        try:
            public, _ = build_problem(path)
        except Exception as e:  # a folder a writer is still filling in must not break `pnpm dev`
            skipped.append(os.path.basename(path))
            print("skip %s: %s: %s" % (os.path.basename(path), type(e).__name__, e), file=sys.stderr)
            continue
        slug = public["meta"]["slug"]
        with open(os.path.join(OUT, slug + ".json"), "w") as f:
            json.dump(public, f, separators=(",", ":"))
        index.append(summary(public["meta"]))
    plans_path = os.path.join(ROOT, "problems", "study-plans.json")
    plans = json.load(open(plans_path)) if os.path.exists(plans_path) else []
    with open(os.path.join(OUT, "index.json"), "w") as f:
        json.dump({"tracks": [{"key": k, "name": n} for k, n in TRACKS],
                   "categories": [{"key": k, "name": n, "track": t} for k, n, t in CATEGORIES],
                   "problems": index, "plans": plans}, f, indent=1)
    for name in ("harness.py", "gc_runtime.py"):
        shutil.copy(os.path.join(ROOT, "harness", name), os.path.join(ROOT, "web", "public", name))
    # Company interview research (problems/companies.json) is served beside the problems, minified.
    companies_path = os.path.join(ROOT, "problems", "companies.json")
    if os.path.exists(companies_path):
        built = {p["slug"] for p in index}
        companies = json.load(open(companies_path))
        for c in companies["companies"]:  # drop links to problems that did not build
            for q in c["questions"]:
                q["gc"] = [s for s in q["gc"] if s in built]
            c["topProblems"] = [s for s in c["topProblems"] if s in built]
        with open(os.path.join(ROOT, "web", "public", "companies.json"), "w") as f:
            json.dump(companies, f, separators=(",", ":"), ensure_ascii=False)
    # The daily prep plan (problems/daily-plan.json, from scripts/make_daily_plan.py), minified. A link to a problem
    # that did not build loses its link but keeps its text.
    plan_path = os.path.join(ROOT, "problems", "daily-plan.json")
    if os.path.exists(plan_path):
        built = {p["slug"] for p in index}
        plan = json.load(open(plan_path))
        for w in plan["weeks"]:
            for d in w["days"]:
                for it in d["items"]:
                    if it.get("gc", "").startswith("problems/") and it["gc"].split("/", 1)[1] not in built:
                        del it["gc"]
        with open(os.path.join(ROOT, "web", "public", "daily-plan.json"), "w") as f:
            json.dump(plan, f, separators=(",", ":"), ensure_ascii=False)
    # The study method guide (problems/study-method.md), served as is for the My Plan page.
    method = os.path.join(ROOT, "problems", "study-method.md")
    if os.path.exists(method):
        shutil.copy(method, os.path.join(ROOT, "web", "public", "study-method.md"))
    print("built %d problems -> %s%s" % (len(index), os.path.relpath(OUT, ROOT), " (skipped %d)" % len(skipped) if skipped else ""))


if __name__ == "__main__":
    main()

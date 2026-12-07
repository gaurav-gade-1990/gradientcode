"""Builds problems/daily-plan.json: the Austin 8-week prep plan, one entry per day, every item linked.

    python3 scripts/make_daily_plan.py [path to Styx's Web/data/tree.json]

The plan's reasoning lives in the "Austin $300K+ AI Role: 8-Week Daily Plan" doc. This script is its structured
twin: it fixes which GradientCode problem and which Styx chapter, family or case each day's blocks point at.
GradientCode slugs are checked against problems/; Styx ids are checked against tree.json when its path is given.

Weekday (2 hours): Recall 15 min (Styx) · Timed problem 50 min (GradientCode) · Depth 40 min (rotates) · Say it out loud 15 min.
Depth rotation: Mon design · Tue coding families · Wed second problem · Thu reliability niche · Fri stories and company.
Saturday: mock loop. Sunday: review, plus the week's job-search task (outside the 2 hours).
Item ids are stable (w1-mon-problem) so ticks survive regeneration.
"""
import datetime as dt
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
START = dt.date(2026, 12, 7)  # a Monday
DOC = "https://claude.ai/artifact/7azgMuPtxowaXAaWQgDmsj"

WEEKS = [
    # title, exit check, job-search task (Sunday), recall chapters Mon/Tue/Wed/Fri, Thursday niche (styx target, chapter, label),
    # niche GradientCode slugs, Monday case (styx target, web route, label) + GradientCode design slug, families Tue + Sun,
    # Saturday design slug, Friday company
    dict(title="ML warm-up", exit="6 of 6 solved; 1 story drafted",
         jobs="Rewrite your resume with reliability metrics, and send 10 referral asks",
         recall=[1, 4, 9, 31], niche=("module:m32", 4, "Evals and Golden Sets 101"),
         gc_niche=["retry-with-backoff", "circuit-breaker"],
         case=("unified:UF01", "#/unified/UF01", "UF01 Returns and Refunds Assistant"), design="returns-refunds-agent",
         fam=["M01", "M02"], fam_sun="M03", sat_design="lead-qualification-agent", company="oracle"),
    dict(title="LLM internals", exit="Attention written from memory in 20 minutes",
         jobs="Get 15 applications in by Dec 20",
         recall=[2, 3, 10, 11], niche=("module:m05", 12, "Eval harnesses, LLM judges and A/B tests"),
         gc_niche=["idempotent-tool-execution", "agent-loop-detection"],
         case=("unified:UF02", "#/unified/UF02", "UF02 Internal Knowledge Assistant"), design="internal-knowledge-slack-bot",
         fam=["M04", "M05"], fam_sun="M06", sat_design="meeting-notes-coworker", company="google"),
    dict(title="Inference and GPU", exit="Portfolio repo started",
         jobs="Light week: follow up on referrals and applications",
         recall=[7, 20, 21, 13], niche=("module:m34", 12, "Agent Fault Injection 101"),
         gc_niche=["durable-workflow-replay", "agent-fault-injection-matrix"],
         case=("unified:UF04", "#/unified/UF04", "UF04 Document Intake Pipeline"), design="document-intake-pipeline",
         fam=["M07", "M08"], fam_sun="M09", sat_design="global-voice-agent", company="nvidia"),
    dict(title="RAG and evaluation", exit="4 of 5 unseen Mediums in 30 minutes",
         jobs="Book recruiter calls for the week of Jan 5",
         recall=[4, 12, 19, 27], niche=("module:m34", 12, "Agent Fault Injection 101: the crash-point sweep"),
         gc_niche=["crash-point-sweep", "pass-at-k"],
         case=("unified:UF05", "#/unified/UF05", "UF05 Multi-Tenant Support Platform"), design="multi-tenant-support-platform",
         fam=["M10", "M11"], fam_sun="M12", sat_design="bank-kyc-agent", company="apple"),
    dict(title="Agents and FDE cases", exit="Design mock at 70% or more of the rubric",
         jobs="First screens, Tier 3 companies first",
         recall=[5, 6, 14, 15], niche=("module:m32", 4, "Evals and Golden Sets 101: trajectory evals"),
         gc_niche=["trajectory-eval-scorer", "llm-judge-position-swap"],
         case=("framework:dp01", "#/frameworks/dp01", "DP01 Tier-1 Support Resolution Agent"), design="mcp-tool-platform",
         fam=["M13", "M14"], fam_sun="M15", sat_design="llm-gateway-cost-controls", company="amazon"),
    dict(title="Production and classical ML", exit="At least 2 onsites booked",
         jobs="Tier 1 and Tier 2 screens; get onsites scheduled",
         recall=[8, 16, 18, 19], niche=("module:m11", 8, "Guardrails and prompt injection"),
         gc_niche=["red-team-suite-runner", "tool-permission-scopes"],
         case=("framework:dp03", "#/frameworks/dp03", "DP03 On-Call Incident Copilot"), design="code-review-agent",
         fam=["M16", "M17"], fam_sun="M18", sat_design="self-hosted-llm-serving", company="dell"),
    dict(title="Leadership and stories", exit="8 stories, each told in 2 minutes",
         jobs="Onsites: research each panel on its company page",
         recall=[9, 24, 26, 28], niche=("module:m34", 12, "Agent Fault Injection 101: fault injection as a release gate"),
         gc_niche=["agent-reliability-test-platform"],
         case=("unified:UF10", "#/unified/UF10", "UF10 Enterprise AI Coworker Platform"), design="shared-ai-coworker-platform",
         fam=["M19", "M20"], fam_sun="M21", sat_design="agent-eval-observability", company="ibm"),
    dict(title="Full-loop designs", exit="Offers in hand or final rounds booked",
         jobs="Onsites, then negotiate level and offers together",
         recall=[17, 22, 23, 30], niche=("module:m05", 12, "Eval harnesses, LLM judges and A/B tests"),
         gc_niche=[],
         case=("framework:dp05", "#/frameworks/dp05", "DP05 Claims Intake and Adjudication Agent"), design="healthcare-prior-auth",
         fam=["M22"], fam_sun=None, sat_design="agent-reliability-test-platform", company="visa"),
]
STORIES = [
    "an incident you prevented or fixed", "an eval that caught a regression", "a cost or latency trade-off made with data",
    "a conflict with a stakeholder", "a project you led end to end", "a failure and what changed after it",
    "influencing without authority", "your 60-second pitch: what you build, one number, the reliability harness",
]
# Design problems for Monday and Saturday when the week's Austin plan list has none left.
DESIGN_POOL = ["lead-qualification-agent", "meeting-notes-coworker", "mcp-tool-platform", "code-review-agent",
               "shared-ai-coworker-platform", "healthcare-prior-auth", "global-voice-agent",
               "hallucination-incident-response", "build-buy-fine-tune"]
# Reliability problems for Thursday when a niche pick is already in the Austin plan.
NICHE_ALT = ["saga-compensation", "agent-task-queue-leases", "shadow-deployment-diff", "slo-burn-rate-alerts",
             "api-idempotent-create", "signed-webhook-delivery"]
# Unseen problems for slots the week's Austin plan list doesn't fill.
FALLBACK = ["structured-output-repair", "streaming-tool-call-assembly", "tool-result-budgeting", "semantic-cache",
            "model-router", "supervisor-worker-routing", "agent-handoff-context", "memory-under-token-budget",
            "citation-hallucination-check", "tool-args-schema-validation", "gateway-failover-hedging", "policy-engine"]
# The Styx case that is the worked example for a GradientCode design problem.
CASE_FOR = {"returns-refunds-agent": "UF01 Returns and Refunds Assistant", "internal-knowledge-slack-bot": "UF02 Internal Knowledge Assistant",
            "lead-qualification-agent": "UF03 Lead Qualification Agent", "document-intake-pipeline": "UF04 Document Intake Pipeline",
            "multi-tenant-support-platform": "UF05 Multi-Tenant Support Platform", "shared-ai-coworker-platform": "UF10 Enterprise AI Coworker Platform",
            "healthcare-prior-auth": "DP05 Claims Intake and Adjudication Agent", "llm-gateway-cost-controls": "UF05 Multi-Tenant Support Platform"}
DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]


def main():
    problems = {p.name[5:]: json.loads((p / "meta.json").read_text()) for p in (ROOT / "problems").glob("[0-9]*-*")}
    plans = {p["id"]: p for p in json.loads((ROOT / "problems/study-plans.json").read_text())}
    austin = plans["austin-ai-company-prep"]["sections"]
    tree = json.loads(Path(sys.argv[1]).read_text()) if len(sys.argv) > 1 else None
    chapters = {c["n"]: c for c in tree["concepts"]} if tree else {}

    def gc(slug, block, minutes, note=""):
        assert slug in problems, f"unknown GradientCode slug {slug}"
        m = problems[slug]
        kind = "design" if m.get("type") == "design" or m["id"] >= 200 else "code"
        return dict(block=block, minutes=minutes, app="gradient", gc=f"problems/{slug}",
                    text=f"{m['id']}. {m['title']}" + (f": {note}" if note else ""),
                    meta=f"{m['difficulty']} · {kind}")

    def chapter(n, block, minutes, prefix):
        c = chapters.get(n)
        title = c["concept"] if c else f"Chapter {n}"
        mods = [i.get("target") for i in (c or {}).get("items", []) if isinstance(i, dict)]
        ids = [t for t in mods if t and len(t) == 3 and t[0] in "mcb" and t[1:].isdigit()]
        mod = next((t for pref in "mcb" for t in ids if t[0] == pref), None)  # card modules before beginner reads
        dps = [t for t in mods if t and t.startswith("dp")]
        target = f"module:{mod}" if mod else (f"framework:{dps[0]}" if dps else None)
        return dict(block=block, minutes=minutes, app="styx", text=f"{prefix}{title}",
                    styx=target, styxWeb=f"#/concept/{n}", meta=f"Styx chapter {n}")

    def family(key, block, minutes):
        return dict(block=block, minutes=minutes, app="styx", text=f"Python family {key}, plus 2 drills",
                    styx=f"family:{key}", styxWeb=f"#/families/{key}", meta="Styx coding round")

    austin_all = {s for sec in austin for s in sec["slugs"]}
    niche_all = {s for w in WEEKS for s in w["gc_niche"]}
    taken = set()

    def pick(cands):
        for c in cands:
            if c not in taken:
                assert c in problems, f"unknown GradientCode slug {c}"
                taken.add(c)
                return c
        raise SystemExit("ran out of problems")

    for w in WEEKS:  # niche picks that the Austin plan already covers get a reliability alternative
        w["gc_niche"] = [s if s not in austin_all else None for s in w["gc_niche"]]
    for w in WEEKS:
        taken.update(s for s in w["gc_niche"] if s)
    for w in WEEKS:
        w["gc_niche"] = [s or pick(NICHE_ALT) for s in w["gc_niche"]]
    taken.update(austin_all)
    # The curated unseen problems first, then every other Applied problem in id order.
    fallback = FALLBACK + [s for s, m in sorted(problems.items(), key=lambda kv: kv[1]["id"]) if 100 < m["id"] < 200]
    is_design = lambda s: problems[s]["id"] >= 200  # noqa: E731

    weeks = []
    for i, w in enumerate(WEEKS):
        n = i + 1
        designs = [s for s in austin[i]["slugs"] if is_design(s)]
        queue = [s for s in austin[i]["slugs"] if not is_design(s)]
        w["design"] = designs.pop(0) if designs else pick(DESIGN_POOL)
        w["sat_design"] = designs.pop(0) if designs else pick(DESIGN_POOL)
        if w["design"] in CASE_FOR:  # pair Monday's design with its own worked example when Styx has one
            label = CASE_FOR[w["design"]]
            cid = label.split()[0]
            w["case"] = (f"framework:{cid.lower()}", f"#/frameworks/{cid.lower()}", label) if cid.startswith("DP") \
                else (f"unified:{cid}", f"#/unified/{cid}", label)
        queue += designs  # any further designs take timed slots
        take = lambda: queue.pop(0) if queue else pick(fallback)  # noqa: E731
        timed = [take() for _ in range(5)]
        wed_second, sat_coding, sun_cold = take(), take(), take()
        days = []
        for d in range(7):
            date = START + dt.timedelta(days=7 * i + d)
            key = DAYS[d]
            items = []
            if d < 5:
                if d == 3:
                    mod, ch, label = w["niche"]
                    items.append(dict(block="Recall", minutes=15, app="styx", text=f"Recall: {label}", styx=mod,
                                      styxWeb=f"#/concept/{ch}", meta="Styx · the niche"))
                else:
                    items.append(chapter(w["recall"][[0, 1, 2, None, 3][d]], "Recall", 15, "Recall: "))
                items.append(gc(timed[d], "Timed problem", 50))
                if d == 0:
                    tgt, route, label = w["case"]
                    items.append(dict(block="Depth · design", minutes=15, app="styx", text=f"Worked example: case {label}",
                                      styx=tgt, styxWeb=route, meta="Styx design case"))
                    items.append(gc(w["design"], "Depth · design", 25, "35-minute answer, then score it against the rubric"))
                elif d == 1:
                    items += [family(f, "Depth · coding", 20 if len(w["fam"]) > 1 else 40) for f in w["fam"]]
                    if n == 8:
                        items.append(dict(block="Depth · coding", minutes=20, app="none",
                                          text="Redo your two weakest families from the scoreboard"))
                elif d == 2:
                    items.append(gc(wed_second, "Depth · second problem", 40))
                elif d == 3:
                    items += [gc(s, "Depth · reliability niche", 40 // max(len(w["gc_niche"]), 1)) for s in w["gc_niche"]]
                    if n in (3, 4):
                        items.append(dict(block="Depth · reliability niche", minutes=0, app="none",
                                          text="Portfolio repo: point the harness at a real tool-using agent and log results"))
                    if n == 8:
                        items.append(dict(block="Depth · reliability niche", minutes=40, app="none",
                                          text="Portfolio repo: final README with the results table"))
                elif d == 4:
                    items.append(dict(block="Depth · stories and company", minutes=20, app="none",
                                      text=f"Story {n}: {STORIES[n - 1]}. Draft it with a number and your role"))
                    items.append(dict(block="Depth · stories and company", minutes=20, app="gradient",
                                      gc=f"companies/{w['company']}", text=f"Company page: {w['company'].title() if w['company'] not in ('ibm', 'nvidia') else w['company'].upper()}",
                                      meta="Confirmed questions, Practise first list"))
                items.append(dict(block="Say it out loud", minutes=15, app="none",
                                  text="Explain today's problem in 2 minutes, record a voice memo, update the scoreboard"))
            elif d == 5:
                items.append(gc(sat_coding, "Mock loop", 45, "unseen, 45 minutes, talk the whole time"))
                items.append(gc(w["sat_design"], "Mock loop", 45, "unseen design, 45 minutes"))
                items.append(dict(block="Mock loop", minutes=30, app="none",
                                  text="Debrief: score both against the rubric and add misses to the redo list"))
            else:
                items.append(dict(block="Review", minutes=30, app="gradient", gc="profile",
                                  text="Redo every problem that needed a hint this week, cold", meta="Your solved list"))
                items.append(gc(sun_cold, "Review", 20, "cold, no hints"))
                if w["fam_sun"]:
                    items.append(family(w["fam_sun"], "Review", 10))
                items.append(dict(block="Review", minutes=0, app="none", text=f"Plan next week. Exit check: {w['exit']}"))
                items.append(dict(block="Job search (outside the 2 hours)", minutes=0, app="styx", text=w["jobs"],
                                  styx="jobs:ai", styxWeb="#/jobs", meta="Styx jobs board"))
            for j, it in enumerate(items):
                it["id"] = f"w{n}-{key}-{j + 1}"
                for k in [k for k, v in it.items() if v is None]:
                    del it[k]
            days.append(dict(date=date.isoformat(), dow=key, kind="weekday" if d < 5 else ("mock" if d == 5 else "review"),
                             label=f"{date.strftime('%a %b')} {date.day}", items=items))
        end = START + dt.timedelta(days=7 * i + 6)
        weeks.append(dict(n=n, title=w["title"], dates=f"{(START + dt.timedelta(days=7 * i)).strftime('%b')} {(START + dt.timedelta(days=7 * i)).day} – {end.strftime('%b')} {end.day}",
                          exit=w["exit"], jobs=w["jobs"], days=days))

    for w in WEEKS:  # check Styx ids exist when the tree is available
        if tree:
            for n_ in w["recall"] + [w["niche"][1]]:
                assert n_ in chapters, f"unknown Styx chapter {n_}"
            case_keys = {c["key"] for c in tree["cases"]}
            assert w["case"][2].split()[0] in case_keys, w["case"]
    out = dict(id="austin-8-week", title="Austin $300K+ AI Role: 8-Week Daily Plan", start=START.isoformat(),
               end=(START + dt.timedelta(days=55)).isoformat(), doc=DOC, weeks=weeks)
    (ROOT / "problems/daily-plan.json").write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")
    n_items = sum(len(d["items"]) for w in weeks for d in w["days"])
    print(f"daily plan: {len(weeks)} weeks, {sum(len(w['days']) for w in weeks)} days, {n_items} items")


if __name__ == "__main__":
    main()

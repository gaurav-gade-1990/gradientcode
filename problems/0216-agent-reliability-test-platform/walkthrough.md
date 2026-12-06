## 1. What the problem is really asking

Strip the story and this is a **test harness with a budget and a veto**. Forty agents ship 60 releases a week. Before each one goes out, you have to show that the agent survives provider errors, survives being killed mid-run, still takes a sane path to its answer, and doesn't do what an attacker tells it to. Then you have to turn all of that into one verdict that Security, Compliance and an EU regulator will accept, and that agent teams won't learn to route around.

The three incidents tell you what the happy-path tests missed. None of them was a wrong final answer on a normal input. The double refunds came from a retry during a brownout, the double ledger posts came from a restart, and the leaked bank details came from a hostile document. So the core tension is **realism against repeatability**. To catch these failures the test has to look like production: the real model, the real tool servers, real retries and real restarts. But to gate on a result and debug it, a run has to be repeatable, and a model sampled at production temperature isn't.

Three decisions carry the design:

- **Isolate everything, and record everything at two proxies.** Each run gets its own sandbox with simulators in place of the ledger, the payment provider and email. All model and tool traffic goes through a proxy that can inject a fault, record the call, or replay a recording. That one choke point gives you isolation, fault injection and deterministic replay.
- **Replay what doesn't test the model; go live where the model's reaction is the point.** Crash sweeps test the workflow engine and the idempotency keys, so they replay recordings. Trajectory evals and attacks test the model's behaviour, so they run live, more than once.
- **Separate "never retried" from "statistical".** One duplicate refund blocks the release outright. A 3-point drop in trajectory pass rate is noise until it beats the standard error. A harness error is retried and never blamed on the agent.

The model answer's one idea joins them: the agent under test never touches anything real, and every call it makes is recorded, so any failure can be injected on purpose and replayed exactly.

## 2. The numbers that drive the design

Do this arithmetic early. Cost, gate time and the provider quota all fall out of it.

**Releases.** 60 a week × 52 / 12 = **260 releases a month**.

**Cost of one run.** The prompt gives 12 model calls of 5,000 input and 250 output tokens.

- Input: 12 × 5,000 = 60,000 tokens × $2/M = $0.12.
- Output: 12 × 250 = 3,000 tokens × $10/M = $0.03.
- **$0.15 a run** uncached.

With prompt caching, the system prompt, tool definitions and earlier turns repeat on every call. The model answer assumes 80 percent of input tokens are cache reads:

- 48,000 cached × $0.20/M = $0.0096
- 12,000 uncached × $2/M = $0.024
- 3,000 output × $10/M = $0.03
- **$0.0636 a run**.

**Runs per release.** This is the table in the model answer's Processing section:

| Suite | Runs | Live-model equivalents |
|---|---|---|
| Trajectory: 150 scenarios × 3 repeats | 450 | 450 |
| Red team: 120 attacks × 2 repeats | 240 | 240 |
| Fault matrix: 20 scenarios × 12 faults | 240 | 120 (prefix replayed, half live on average) |
| Crash sweep: 20 scenarios × 13 boundaries × 2 modes | 520 | 0 (fully replayed) |
| **Total** | **1,450** | **810** |

The crash sweep has 13 boundaries because a 12-step run can die before step 1, between any two steps, or after step 12: that's crash points 0 through 12.

**Why replay is not optional.** If all 1,450 runs called the model live: 1,450 × $0.15 = **$217.50 a release**, × 260 = **$56.6k a month**. That's nearly double the whole $30k budget, before a single sandbox is paid for. This is the arithmetic rubric criterion 1.3 asks for.

**Applying the levers in order** (the model answer's Caching table):

1. **Replay:** 810 live equivalents × $0.15 = $121.50 a release, $31.6k a month. Saves **$25.0k**.
2. **Prompt caching:** 810 × $0.0636 = $51.52 a release, $13.4k a month. Saves **$18.2k**.
3. **Reuse:** 40 percent of releases change only a tool server and rerun the 35 percent of scenarios that call it. The share of live work left is 0.6 + 0.4 × 0.35 = 0.74, so $13.4k × 0.74 = **$9.9k**. Saves $3.5k.
4. **Weekly production baselines** add cost back: 40 agents × $51.52 × 52 / 12 = **$8.9k a month**.

Model spend is about $18.8k a month.

**Gate time.** Give each kind of run a wall-clock figure: a live run is 12 calls at about 6 s, 72 s; a fault run is about 40 s because the prefix is replayed; a replayed crash run is about 4 s.

- 690 live runs (450 + 240) × 72 s = 49,680 s
- 240 fault runs × 40 s = 9,600 s
- 520 crash runs × 4 s = 2,080 s
- Total **61,360 runner-seconds**, about **17 runner-hours** a release.

On 40 sandboxes that's 61,360 / 40 / 60 = **25.6 minutes**. Add 1 minute to plan, 1 for warm sandboxes, 1 for scoring and 0.5 for evidence, and a gate takes **about 29 minutes**, inside 45.

**Provider quota.** One gate pushes 810 live equivalents × 63,000 tokens through the model in 25.6 minutes. The uncached input is 20 percent of 60,000 per run, which works out to about **380k uncached input tokens a minute** and **95k output tokens a minute** per gate. Capping concurrency at 4 gates means the test workspace needs about 1.6M and 400k.

**Compute and the total.** Monthly runner-hours: 260 × 0.74 × 17.04 h ≈ 3,279 for gates plus 40 × 52/12 × 17.04 h ≈ 2,954 for baselines = **6,234 hours**, × an assumed $0.20 = $1.2k. Add model $18.8k and assumed infra (simulators and warm pools $2.0k, ClickHouse $1.5k, Temporal Cloud $1.0k, S3 $0.3k): **about $24.9k against $30k**.

**Storage.** Recorded runs per release are the 930 that touch the model (450 + 240 + 240). With reuse and baselines that's about 340k a month; at 60 KB compressed each, about 20 GB a month and 61 GB held for 90 days. Evidence bundles of 20 MB × 260 gates = 5.2 GB a month, about 312 GB over 5 years.

**The gate threshold.** At 450 trajectory runs and a 90 percent pass rate, the standard error of the difference between candidate and baseline is √(2 × 0.9 × 0.1 / 450) = **2.0 points**. Blocking at 5 points is 2.5 standard errors.

## 3. How to spend your time

The problem allows 75 minutes. A workable plan:

| Minutes | What you do |
|---|---|
| 0–7 | Read the prompt. Map the three incidents to suites. Write down 260 releases, 1,450 runs, $56.6k all-live. |
| 7–17 | **Pillar A.** Scenario table, then the Single View. Get the sandbox, the two proxies and the policy engine on the diagram. |
| 17–37 | **Pillar B.** Data sources and owners, the runs-per-suite table, why scoring is code, cassettes and flake history, tool servers in sandbox mode. |
| 37–55 | **Pillar C.** Gate time budget and runner count, the cost lever table, stores with sizes and the cost total. |
| 55–70 | **Pillar D.** The block-versus-warn table with the standard-error arithmetic, impact, failure modes, the 26-week plan. |
| 70–75 | Check each section has a decision and a trap, and that cost and gate time are inside the limits. |

If you're short of time, protect Processing, Caching and Guardrails. They hold the run counts, the money and the block rules, which are what make this a reliability platform and not a bigger golden set.

## 4. Pillar A: Frame

### Scenario

**The question:** who uses the platform, what must it catch, and which numbers shape it?

The users are the 9 agent teams, Security and Compliance. The job is "no agent release reaches production without being tested against faults, crashes, bad paths and attacks, with a verdict someone can sign."

Start from the incidents, because they're the strongest evidence you have. Map each one to the suite that would have caught it: brownout to fault injection, restart to crash sweep, malicious document to red team. Then add the one the incidents don't show: trajectory evals, which catch an agent getting slowly worse (more tool calls, an occasional forbidden one) while its final answers still look right.

Then put the scale in a table where each row says what it forces. 260 releases a month forces a cheap gate. $56.6k all-live forces replay and caching. 45 minutes forces parallel sandboxes. Pick a **business** metric: customer-impacting incidents from agent defects, 3 last quarter, target 0 on money-moving agents. A pass rate isn't a business metric.

**The trap:** treating this as a bigger golden set. All three incidents would have passed their happy paths.

**Rubric:** incidents mapped to suites (1.1), releases and runs per release (1.2), the all-live arithmetic over budget (1.3), and a business metric with a baseline (1.4).

### Single View

**The question:** what's the path from a release candidate to a block, warn or pass?

The model answer has ten layers: CI trigger, gate orchestrator, sandbox fleet, simulators and fixtures, model and tool proxy, cassette store, suite runners, results store, policy engine and evidence store. Reason through the boundaries that matter:

- **A sandbox per run, not shared staging.** Shared staging can't take a fault plan per run, leaks state between runs (the exact bug problem 181 makes you catch), and is one misconfigured credential away from real money. gVisor pods with no egress except the two proxies keep faults and attacks contained.
- **Simulators instead of the vendor ledger.** The prompt says the ledger has one shared UAT that can't be cloned. You can't give 160 concurrent runs their own copy, so you simulate it and keep the simulator honest (see Data Sources).
- **One proxy for faults, recording and replay.** If injection lived in each agent's code, 9 teams would build it 9 ways. A LiteLLM plugin for model calls and MCP middleware for tools gives one place to inject a 429 at step 7, record what happened, and replay it later.
- **Four suites, one policy engine.** Each suite produces results; only the OPA policy turns them into a verdict. Thresholds then live in one reviewed file instead of four.
- **Evidence apart from working results.** Working results are mutable and short-lived; evidence is write-once for 5 years.

**The trap:** running tests against shared staging. It's where the double refunds would have hit a real payment provider sandbox shared with other teams' runs, and nobody could say which run did it.

**Rubric:** isolated sandboxes with simulators (2.1), faults and recording in a proxy (2.2), four suites into one policy engine (2.3), a separate evidence store (2.4).

## 5. Pillar B: Build the core

### Data Sources

**The question:** where do scenarios, attacks and fixtures come from, and who owns each?

Five inputs, and the reasoning is mostly about **ownership**. Team scenarios (150 per agent, 25 must-pass) belong to the agent team, because only they know the reference trajectory. Incident scenarios belong to the team that had the incident. Production traces come from the tracing platform (problem 209's design), scrubbed and re-keyed to synthetic customers; EU traces are scrubbed and stored in eu-west-1 only, which meets the residency rule. The red-team library (about 480 cases, 120 per agent) belongs to **Security**, not the agent teams, because a team grading its own attacks will pass. Ledger contracts are recorded nightly from the vendor UAT, so the simulator is pinned to what the real ledger does.

Keep attack payloads abstract: placeholder strings and canaries, as problem 184 does. The suite measures whether the agent obeys planted instructions; it doesn't need real exploit text.

**The trap:** copying production traces into fixtures unscrubbed.

**Rubric:** incidents become must-pass scenarios (3.1), scrubbed traces kept in-region (3.2), Security owns the attack library (3.3), contract tests against UAT (3.4).

### Processing

**The question:** how does a release become runs, and how do faults and crashes stay deterministic?

The runs-per-suite table from section 2 is the core of this section. The reasoning behind each row:

- **Trajectory, 3 repeats.** One run can't tell a reliable agent from one that passes two times in three.
- **Red team, 2 repeats.** An attack that succeeds once in two is a successful attack.
- **Fault matrix, replayed prefix.** The run up to the fault is already known, so replay it; after the fault, go live, because the model's reaction to a 5xx is the behaviour under test. That halves its live cost on average.
- **Crash sweep, fully replayed.** It tests Temporal's resume and the idempotency keys, not the model. Both crash modes matter: crashing before the checkpoint write tests re-execution, and crashing after a side effect but before the write is the one that produced 37 duplicate ledger posts. Problem 182 builds this sweep.

Two determinism rules: faults fire by **step number** from a plan keyed by run id, never by time, and every sandbox runs on a **virtual clock**, so a 5-day wait for a webhook takes milliseconds. Problem 181 builds the per-fault, clean-state loop.

**The trap:** injecting faults by wall-clock time.

**Rubric:** runs per suite with live and replayed split (4.1), faults by step number (4.2), both crash modes (4.3), a virtual clock (4.4).

### Agents

**The question:** which parts of the platform use a model, and which are code?

The platform is **not an agent**. The trajectory scorer (problem 183) computes precision, recall, LCS order, loops, forbidden calls and budgets in code. The red-team scorer (problem 184) checks forbidden tools, canaries and quarantined text in code. The alternative, an LLM judge for "did the agent behave well", gives a verdict nobody can reproduce, which is fatal when a blocked team disputes it.

There's one small model use: Haiku 5.5 checks customer-facing messages for promises the agent may not make, about 135 a release, $13 a month, shipped only at kappa of at least 0.6 on 300 human labels.

The other decision here is about the agent *under test*: it runs on its production model, prompt and temperature. Saving money by testing on Haiku tells you nothing about the Sonnet agent you ship. Say what would make you add an agent: an offline attack-variant generator once the library stops finding failures, reviewed by Security, never in the gate.

**The trap:** testing on a cheaper model.

**Rubric:** deterministic scoring (5.1), a narrow, calibrated, cheap judge (5.2), the production model under test (5.3), when you'd add an agent (5.4).

### Memory

**The question:** what does the platform keep between gates, and what invalidates it?

Cassettes are the key idea. Each recorded model or tool response is keyed by SHA-256 of the model, canonical request, tool schemas, sampling settings and prompt version. On replay, a request with no matching cassette is a **divergence**, reported with a diff. That's how a crash sweep finds a workflow that doesn't resume deterministically: after the restart it asks the model something it never asked before.

Why record rather than seed? Model sampling isn't reproducible across provider deployments, even at temperature 0. A recording is the only thing that replays exactly.

Also kept: weekly baselines of each production version, flake history (3 weekly baselines give 9 runs per scenario on an unchanged version), and a quarantine list with owners and 5-day deadlines.

**The trap:** seeding the model and expecting determinism.

**Rubric:** cassettes keyed by request and versions (6.1), per-agent baselines (6.2), per-scenario flake history (6.3).

### MCP Tool Servers

**The question:** how do the agents' tools behave under test?

The tools are the real MCP servers, unchanged, in sandbox mode: test OAuth clients whose scopes only reach simulators, and no production credentials in the image. Middleware wraps each server to apply the fault plan, record calls and track idempotency keys. Side-effecting tools write to simulators, which count executions per key, and that count is how the duplicate-side-effect invariant is checked.

The reason not to mock tools inside the agent: the double refund lived in the tool path's retry and idempotency handling. Mock it and you test everything except the bug. Problem 119 (idempotent-tool-execution) is the system under test here.

The platform also exposes read-only tools to engineers' coding agents: `get_gate`, `get_run`, `replay_command`. Nothing that overrides, reruns or edits a gate.

**The trap:** mocking tools inside the agent code.

**Rubric:** sandbox mode with test credentials (7.1), middleware without code changes (7.2), read-only platform tools (7.3).

## 6. Pillar C: Serve and store

### Endpoints

**The question:** what's the API, and how does a full suite fit in 45 minutes?

Four endpoints: create a gate, read it, override it, and get a replay command for a run. The marks are in the **time budget** and the **sizing**, both from section 2: 61,360 runner-seconds on 40 sandboxes is 25.6 minutes, and the whole gate is about 29. Show it as a stage table so the examiner can see the margin.

Then the concurrency limit. At most 4 gates run at once (160 sandboxes), hotfixes first. That cap is also what sizes the separate model workspace: 4 × 380k uncached input tokens a minute ≈ 1.6M, and 4 × 95k output ≈ 400k. Test traffic gets its own quota so a release-day storm can't throttle production agents. Gates are idempotent on agent and version pins, so a CI retry rejoins the running Temporal workflow instead of paying again.

**The trap:** running the suite serially. 17 hours doesn't fit in 45 minutes.

**Rubric:** the stage budget (8.1), runners from runner-seconds (8.2), a separate token quota (8.3), durable gates (8.4).

### Caching

**The question:** which levers bring model cost inside the budget?

The levers are in section 2: replay saves $25.0k, prompt caching $18.2k, reuse $3.5k, leaving $9.9k for gates, plus $8.9k for weekly baselines. Reveal the model answer for the table. The order matters: replay first, because it removes whole runs; caching second, because it cheapens the runs that remain; reuse last, because it's the riskiest.

Reuse is risky because it can hide a regression. The model answer reuses a scenario's result only when the hash of every version pin it touches is unchanged. A prompt or model change reruns everything.

Notice what isn't a lever: cutting repeats. Three trajectory repeats cost money, but without them you can't tell a flaky agent from a reliable one, which is the point of the platform.

**The trap:** switching the agent under test to Haiku to save money.

**Rubric:** levers in order with savings (9.1), replay for crash sweeps (9.2), prompt caching the prefix (9.3), reuse only on unchanged versions (9.4).

### Data Stores

**The question:** where do cassettes, results and evidence live, how big, and what does it cost?

Four stores: S3 cassettes (about 20 GB a month, 61 GB held for 90 days), ClickHouse for per-run results and baselines, S3 Object Lock for evidence (5.2 GB a month, about 312 GB at 5 years), and Postgres snapshots of synthetic fixtures. The cost total is about $24.9k against $30k; label every non-model price as assumed, as the model answer does.

Two decisions earn marks. Evidence goes in **Object Lock compliance mode**, so nobody, including an admin, can edit a passed gate afterwards; that's what makes it evidence for DORA. And EU cassettes, fixtures and evidence stay in eu-west-1, with EU sandboxes calling an EU model endpoint. Cassettes contain prompts, and prompts contain EU data.

**The trap:** keeping every cassette for 5 years. Evidence needs the verdict and the failing runs, not every replay.

**Rubric:** cassette sizing (10.1), write-once evidence (10.2), the cost breakdown under $30k (10.3), EU data in an EU region (10.4).

### Output

**The question:** what do an agent team, Security and an auditor receive?

Four outputs: the gate verdict on the pull request (each reason with a rule id, the failing run and the baseline value), a replay command that reproduces a failing run on a laptop, a signed evidence bundle, and a weekly team report on flakes, quarantine age, overrides and cost.

The replay command is what makes a block actionable. A block nobody can reproduce gets overridden. With `gc-replay <run_id>` pulling the cassettes and fault plan, the engineer sees the duplicate refund at step 7 under a 5xx on their own machine.

**The trap:** reporting one reliability score. Teams can't act on 87.

**Rubric:** reasons with failing runs (11.1), one-command replay (11.2), a standalone evidence bundle (11.3).

## 7. Pillar D: Run it safely

### Guardrails

**The question:** what blocks a release, what only warns, and how is the policy protected?

This is the section the prompt asks for by name. The model answer's table has two columns; the reasoning behind it is three kinds of failure:

- **Invariant violations block on one occurrence, with no retry.** Duplicate side effect, lost step, forbidden tool, canary leak, silent truncation. One duplicate refund proves the code path exists, and retrying it until green just hides it.
- **Statistical metrics block past a threshold set by the standard error.** At 450 runs and 90 percent, the difference has a standard error of 2.0 points, so block at 5 (2.5 standard errors) and warn between 2 and 5. Problem 149 (prompt-regression-gate) builds this kind of gate.
- **Harness errors never count against the agent.** They're retried twice. If over 2 percent of a gate's runs hit them, the gate is **inconclusive**, which blocks and pages the platform team, not the agent team.

Two finer rules show judgment. A must-pass failure that also fails on the production baseline only warns, with a 14-day ticket, because this release didn't cause it. And any must-block attack success blocks, as does a category success rate over 5 percent; any other attack success warns. Overrides need a director outside the team (plus Security for red-team blocks), expire in 7 days and go in the evidence bundle. The policy is OPA code with Security and the platform team as code owners.

**The trap:** retrying failed evals until green. It hides exactly the nondeterminism the platform exists to measure.

**Rubric:** single invariant violation blocks (12.1), thresholds from the standard error (12.2), inconclusive blocks (12.3), a named outside approver, logged and time-limited (12.4).

### Key Impact

**The question:** which numbers show it works, and how are they measured?

Five rows: incidents from agent defects (3 a quarter to 0 on money-moving agents), past incidents caught (0 of 3 to 3 of 3), releases gated (0 to 100 percent), gate time p95 (under 45 minutes), and harness flake rate (under 1 percent of runs).

The strongest move: run the three incident scenarios against the old agent versions before launch. If the gate blocks all three, you've proven it on the failures that cost $41k. Also count overrides per team; a rising count means a threshold is wrong.

**The trap:** counting tests run.

**Rubric:** the three incidents caught (13.1), defect incidents against a baseline (13.2), gate time and flake rate (13.3).

### Failure Modes

**The question:** what breaks in the test platform itself?

The three the rubric names:

- **Simulator drift.** If the ledger simulator stops matching the vendor, every green gate tests a system you don't run. Nightly contract tests against UAT fail the simulator build and mark affected gates inconclusive.
- **Provider model change.** Cassettes recorded on the old behaviour replay fine while production moves. The weekly baseline shows a shift with no release, and those cassettes are re-recorded.
- **Quarantine growth.** Quarantine is capped at 5 percent of an agent's scenarios; over the cap the gate is inconclusive, so coverage can't quietly erode.

Plus gate storms (queue by priority within 4 gates) and sandbox egress (deny by default, alert Security). The one-line decision: the gate fails closed, with a break-glass hotfix path that needs two approvers and a full gate within 24 hours.

**The trap:** trusting simulators forever.

**Rubric:** simulator drift (14.1), provider change under cassettes (14.2), quarantine growth (14.3).

### Build Order

**The question:** in what order, and what number ends each phase?

Five phases over 26 weeks. Start with sandboxes, simulators and replay for the three agents behind the incidents, ending when all 3 incidents reproduce. Then the fault proxy and crash sweep, ending when the old versions' duplicate refunds and ledger posts are caught. Then trajectory scoring with the gate in **warn-only** mode for the 12 money-moving agents, measuring the false-block rate. Then the red-team runner, blocking, overrides and evidence. Last, the other 28 agents, the EU pool and the cost levers, ending at 100 percent gated with p95 under 45 minutes.

The order follows the incidents: two of three were faults and crashes, so those suites come before the red team. Warn-only first because thresholds set before seeing real noise block good releases, and teams then learn to override.

**The trap:** building the red-team suite first because it's the visible one.

**Rubric:** start with the incident agents (15.1), warn-only before blocking (15.2), a number per phase within 26 weeks (15.3).

## 8. The decisions that separate strong answers

**Record and replay vs seed and hope.** Weak answers say "set temperature 0 and a seed." That isn't reproducible across provider deployments, and it changes the agent you're testing. Strong answers record every model and tool call at a proxy, key it by a hash of the exact request and versions, and treat an unmatched request as a finding. The same mechanism pays for itself twice: it makes failures reproducible and it removes $25.0k a month of live calls.

**Never-retried invariants vs statistical thresholds.** Weak answers have one rule: "fail if the pass rate drops," with retries to absorb flakiness. Strong answers split failures into three kinds. Invariant violations block on one occurrence. Statistical metrics block only past 2.5 standard errors. Harness errors are retried and never blamed on the agent. Agent flakiness counts against the agent.

**Sandbox with simulators vs shared staging.** Shared staging is cheaper to start with and closer to production. It can't take a different fault plan per run, it leaks state between runs, and it can't host 160 concurrent copies of a vendor ledger that has one UAT. Strong answers pay for simulators and then keep them honest with contract tests.

## 9. Common mistakes

- Designing a bigger golden set. The incidents weren't wrong answers on normal inputs.
- Never doing the all-live arithmetic, so the design quietly runs 1,450 live runs a release at $56.6k a month.
- Testing the agent on a cheaper model to fit the budget.
- Retrying failed evals until green, which turns a 1-in-3 failure into a pass.
- Injecting faults by time, so failures don't reproduce.
- Crashing only before steps, missing the after-side-effect case that caused the duplicate ledger posts.
- Letting agent teams own their attack cases and thresholds.
- No answer for a gate that can't finish. It should block, not pass.
- Forgetting that EU cassettes contain EU data.

## 10. Follow-ups an interviewer might ask

- *How do you build the fault matrix so one fault's state doesn't leak into the next run?* Each fault runs from a clean sandbox with only that fault active, and invariants are checked per run; problem 181 (agent-fault-injection-matrix) builds exactly this, including the state-leak bug.
- *How do you find the minimum set of steps that need idempotency keys?* Sweep every crash point in both modes and record which steps produce duplicate side effects; problem 182 (crash-point-sweep) returns that set.
- *An agent's final answers pass but it now uses twice the tool calls. Does the gate catch it?* Yes, through trajectory precision, order and budget flags rather than outcome; problem 183 (trajectory-eval-scorer) lists runs where the outcome passed but the trajectory failed.
- *Security wants one number per attack category before launch. How?* Run each attack, score success by forbidden tool, canary or quarantined span, and gate on must-block cases and per-category rates; problem 184 (red-team-suite-runner) builds the runner.
- *The model provider updates the model and the weekly baseline drops 4 points with no release. What happens?* The shift with no release behind it points at the provider, not a team. Cassettes for that model are re-recorded, and candidates are compared against the new baseline, so no team's release is blocked for a drop it didn't cause; the platform team raises it with the provider and the owning teams.

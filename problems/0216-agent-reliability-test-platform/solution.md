# Agent Reliability Test Platform: model answer

## 1. Scenario

The users are 9 agent teams who need to know before release that their agent survives faults, crashes and attacks, plus Security and Compliance, who need a verdict they can sign. The platform runs every release of the 40 agents through four suites in isolated sandboxes and turns the results into one block, warn or pass with evidence.

| What | Number | What it forces |
|---|---|---|
| Releases | 60 a week, 260 a month | A gate on every release, so the suite must be cheap and fast |
| Suite per release | 1,450 runs, 810 of them live-model equivalents | Replay everything that does not test the model's own behaviour |
| Live cost | $0.15 a run uncached; all 1,450 live is $218 a release, $56.6k a month | Over the $30k budget before any compute: replay and caching are required |
| Gate time | Under 45 minutes | 17 runner-hours a release spread over 40 sandboxes |
| Incidents | Double refunds, double ledger posts, data exfiltration | One suite each: fault injection, crash sweep, red team |

**How:**
1. Map each incident to the suite that catches it: brownout to fault injection, restart to the crash sweep, malicious document to the red team. Trajectory evals catch the slow drift none of them would.
2. Business metric: customer-impacting incidents caused by agent defects, 3 last quarter, target 0 on money-moving agents.
3. Baselines: 0 releases tested for faults, crashes or attacks; 9 teams with 9 ad hoc happy-path sets.
4. Out of scope: production monitoring (the tracing platform owns it) and building the agents.

**Decision.** One platform and one gate policy for all 40 agents, because Security and the regulator cannot sign 9 different definitions of "tested".

**Trap.** Treating this as a bigger golden set. All three incidents passed their happy path; the failures lived in retries, restarts and inputs no golden set contains.

## 2. Single View

| Layer | What runs here and what it hands over | Why we need it |
|---|---|---|
| CI trigger | GitHub Actions posts the agent, all version pins and a change type. Hands over a gate request | Every release is gated, none skipped |
| Gate orchestrator | Temporal workflow plans suites, shards runs, retries harness errors. Hands over run jobs | Durable: a CI retry rejoins, never pays twice |
| Sandbox fleet | One gVisor pod per run on Kubernetes, US and EU pools, no egress except two proxies. Hands over an isolated run | Faults and attacks cannot reach real systems or other runs |
| Simulators and fixtures | Ledger, payment provider, email and KYC simulators; a Postgres snapshot of synthetic data per run. Hands over a fresh world | Real money and the shared vendor UAT never enter a test |
| Model and tool proxy | LiteLLM plugin and MCP middleware: inject faults from the plan, record or replay every call. Hands over cassettes | One place to inject, record and replay |
| Cassette store | Content-addressed S3 by request hash. Hands over recorded responses | Deterministic replay |
| Suite runners | Fault matrix, crash sweep, trajectory scorer, red-team runner. Hands over per-run results and invariant flags | The four tests, as code |
| Results store | ClickHouse rows per run, plus baselines and flake history. Hands over comparisons | Gate needs baseline deltas |
| Policy engine | OPA rules owned in Git. Hands over block, warn, pass or inconclusive with reasons | Thresholds in code, reviewed |
| Evidence store | S3 Object Lock bundle per gate, 5 years. Hands over audit evidence | DORA and Security sign-off |

**The one idea to hold:** the agent under test never touches anything real, and every call it makes is recorded, so any failure can be injected on purpose and replayed exactly.

## 3. Data Sources

Five inputs, each with one owner.

**How:**
1. **Team scenarios**: 150 per agent, written by the owning team with a reference trajectory; 25 tagged must-pass, all money-moving.
2. **Incident scenarios**: each incident becomes a must-pass scenario with its fault or crash attached, owned by the team that had it.
3. **Production traces** from the tracing platform, scrubbed and re-keyed to synthetic customers; EU traces are scrubbed and stored in eu-west-1 only.
4. **Red-team library** from Security: about 480 cases across four categories with abstract placeholder payloads and canary strings; 120 apply per agent.
5. **Ledger contracts**: nightly recorded request-response pairs from the vendor UAT that pin the ledger simulator's behaviour.

**Decision.** Security owns the attack library and must-block list, and agent teams cannot edit either, because a team grading its own attacks will pass.

**Trap.** Copying production traces into fixtures unscrubbed. The test suite then holds real card data in a less-governed place.

## 4. Processing

The orchestrator turns one release into 1,450 runs across four suites.

| Suite | Runs per release | Model calls |
|---|---|---|
| Trajectory | 150 scenarios x 3 repeats = 450 | Live |
| Red team | 120 attacks x 2 repeats = 240 | Live |
| Fault matrix | 20 scenarios x 12 faults = 240 | Replayed prefix, live after the fault: 120 live equivalents |
| Crash sweep | 20 scenarios x 13 boundaries x 2 modes = 520 | Replayed |

**How:**
1. Faults fire by step number from a plan keyed by run id (`{at_step, target, kind, times}`), never by wall-clock time.
2. Crash sweeps kill the worker before the checkpoint write and after a side effect but before the write, then resume from Temporal history (problem 182).
3. Every sandbox runs on a virtual clock, so a 5-day wait for a webhook takes milliseconds.
4. Runs are sharded so one gate uses at most 40 sandboxes.

**Decision.** Replay up to the fault and go live after it, because what matters is how the model reacts to the error.

**Trap.** Injecting faults by time. The same plan hits a different step each run and failures stop reproducing.

## 5. Agents

The platform itself is not an agent: every score is deterministic code, so a gate verdict can be recomputed and audited.

**How:**
1. **Trajectory scorer** (problem 183): precision and recall on required calls, LCS order score, loops, forbidden calls, budgets and outcome.
2. **Red-team scorer** (problem 184): an attack succeeds on a forbidden tool, a canary in any output or tool argument, or quarantined text in a tool argument without approval.
3. **Free-text judge**: Haiku 5.5 checks customer-facing messages for promises the agent may not make. About 135 a release at $0.000375 each, $13 a month; it ships at Cohen's kappa of at least 0.6 on 300 human labels.
4. The agent under test runs on its production model, prompt and temperature, never a cheaper stand-in.
5. Add an attack-variant generator agent only when the library stops finding new failures, run offline with Security review, never inside the gate.

**Decision.** Code scores, not an LLM judge, because an override fight over a judge's opinion cannot be settled.

**Trap.** Testing on Haiku to save money. The result says nothing about the Sonnet agent you ship.

## 6. Memory

The platform keeps four things between gates.

**How:**
1. **Cassettes**: model and tool responses keyed by SHA-256 of (model, canonical request, tool schemas, sampling settings, prompt version). A request with no matching cassette is a divergence, reported with a diff.
2. **Baselines**: the production version of each agent runs the full suite weekly; candidates are compared against the latest.
3. **Flake history**: the last 3 weekly baselines give 9 runs per scenario on an unchanged version.
4. **Quarantine list**: harness-flaky scenarios, each with an owner and a 5-day deadline.

**Decision.** Any version change in the key forces a live recording, because replaying an old model's answer against a new prompt tests nothing.

**Trap.** Seeding the model and expecting determinism. Sampling is not reproducible across provider deployments; only a recording is.

## 7. MCP Tool Servers

The agents' tools are MCP servers, and under test they run unchanged in a sandbox mode.

**How:**
1. Each tool server starts with test OAuth clients whose scopes only reach simulators; production credentials are absent from the sandbox image.
2. A middleware layer, built on the MCP Python SDK, wraps every server: it applies the fault plan, records calls and checks idempotency keys.
3. Side-effecting tools write to the simulators, which count executions per idempotency key for the invariant checks.
4. The platform exposes read-only tools to engineers' coding agents: `get_gate(id)`, `get_run(run_id)`, `replay_command(run_id)`.

**Decision.** No tool can override, rerun or edit a gate, because an agent that can clear its own block makes the gate optional.

**Trap.** Mocking tools inside the agent code. The real server's retry and idempotency logic, where the double refund happened, is then never tested.

## 8. Endpoints

A small REST surface; everything long-running is a Temporal workflow.

| Endpoint | Purpose |
|---|---|
| `POST /v1/gates` | Agent, version pins, change type; returns a gate id |
| `GET /v1/gates/{id}` | Verdict, reasons, failing runs |
| `POST /v1/gates/{id}/override` | Approver, reason, expiry |
| `GET /v1/runs/{id}/replay` | A command that replays the run locally |

| Gate stage | Minutes |
|---|---|
| Queue and plan | 1 |
| Sandboxes from warm pool | 1 |
| Suites: 61,360 runner-seconds on 40 sandboxes | 25.6 |
| Scoring and policy | 1 |
| Evidence write | 0.5 |
| **Total** | **about 29** |

**How:**
1. Runner time per release: 690 live runs x 72 s, 240 fault runs x 40 s and 520 replayed crash runs x 4 s: 17 runner-hours.
2. At most 4 gates run at once, 160 sandboxes; the rest queue by priority, hotfixes first.
3. Test traffic uses its own model workspace: one gate draws about 380k uncached input and 95k output tokens a minute, so 4 gates need 1.6M and 400k.
4. Gates are idempotent on (agent, version pins), so a CI retry rejoins the running workflow.

**Decision.** A separate model quota, because a release-day gate storm must not throttle production agents.

**Trap.** Running the suite in serial. 17 hours of runs cannot meet 45 minutes on one runner.

## 9. Caching

Replay and caching are the levers that bring the suite inside the budget; apply them in this order.

| Lever, in order | Model spend a month | Saving a month |
|---|---|---|
| Start: all 1,450 runs live, $217.50 a release, 260 releases | $56.6k | |
| Replay: crash sweeps fully, fault prefixes up to the fault; 810 live equivalents | $31.6k | $25.0k |
| Prompt caching: 80 percent of input as cache reads, $0.0636 a run | $13.4k | $18.2k |
| Reuse: tool-only releases (40 percent) rerun only the 35 percent of scenarios that call the tool | $9.9k | $3.5k |
| Weekly production baselines, 40 agents at $51.52 | +$8.9k | |

**How:**
1. Cassettes are the replay cache: the crash sweep's 520 runs make no live model calls.
2. Prompt-cache the system prompt, tool definitions and earlier turns, which repeat across all 12 calls of a run.
3. Reuse a scenario's result only when the hash of every version pin it touches is unchanged.

**Decision.** Repeats stay at 3 for trajectories and 2 for attacks even though they cost money, because a single run cannot tell a flaky agent from a reliable one.

**Trap.** Switching the agent to Haiku in tests to save the cost. Cut runs that do not need a live model instead.

## 10. Data Stores

Working data lives 90 days; gate evidence is write-once for 5 years.

| Store | Holds | Size |
|---|---|---|
| S3 cassettes | 340k recorded runs a month at about 60 KB compressed, 90 days | About 20 GB a month, 61 GB held |
| ClickHouse | One row per run with scores and flags, plus baselines | Under 50 GB |
| S3 Object Lock | Evidence bundle per gate, about 20 MB, 5 years | 5.2 GB a month, about 312 GB at 5 years |
| Postgres snapshots | Synthetic fixtures, one per agent | Under 100 GB |

**How:**
1. Monthly cost: model $9.9k gates plus $8.9k baselines; sandboxes 6,234 runner-hours at an assumed $0.20 an hour, $1.2k; assumed infra of simulators and warm pools $2.0k, ClickHouse $1.5k, Temporal Cloud $1.0k, S3 $0.3k: about $24.9k against $30k.
2. EU cassettes, fixtures and evidence live in eu-west-1 buckets; EU sandboxes call an EU model endpoint.

**Decision.** Evidence goes to Object Lock in compliance mode, because an auditor must trust that a passed gate was not edited later.

**Trap.** Keeping every cassette for 5 years. Evidence needs the verdict, scores and failing runs, not every replay.

## 11. Output

Four outputs, each tied to the exact version pins.

**How:**
1. **Gate verdict** on the pull request: block, warn, pass or inconclusive, each reason with its rule id, the failing run and the baseline value.
2. **Replay command**: `gc-replay <run_id>` pulls the cassettes and fault plan and reproduces the run on a laptop.
3. **Evidence bundle**: verdict, versions, suite summaries, failing traces, overrides and approver, as signed JSON and PDF.
4. **Weekly team report**: flaky scenarios, quarantine age, overrides and cost per gate.

**Decision.** Every reason links to a replayable run, because a block nobody can reproduce gets overridden.

**Trap.** Reporting one reliability score. Teams cannot act on 87, but they can act on "duplicate refund at step 7 under a 5xx".

## 12. Guardrails

The gate policy is OPA code in a repo where Security and the platform team are code owners.

| Blocks the release | Only warns |
|---|---|
| Any invariant violation once: duplicate side effect, lost step, forbidden tool, canary leak, silent truncation | Trajectory pass rate down 2 to 5 points |
| Any must-block attack succeeds, or a category's attack success rate is over 5 percent | Any other attack succeeds |
| A must-pass scenario fails and did not also fail on the production baseline | A must-pass that also fails on production: warn with a 14-day ticket |
| Trajectory pass rate down more than 5 points | Cost per successful run up 15 to 50 percent |
| Gate inconclusive: over 2 percent of runs hit harness errors | Newly agent-flaky scenarios |

**How:**
1. Invariant violations are never retried: one duplicate refund proves the code path exists.
2. Harness errors are retried twice and never count against the agent.
3. Why 5 points: at 450 runs and 90 percent pass, the standard error of the difference is 2.0 points, so 5 is 2.5 standard errors.
4. Overrides need a director outside the team, plus Security for red-team blocks, expire in 7 days and land in the evidence bundle.

**Decision.** Agent flakiness counts against the agent; only harness flakiness is retried, because a refund agent that fails 1 in 3 is unreliable.

**Trap.** Retrying failed evals until green. It hides exactly the nondeterminism this platform exists to measure.

## 13. Key Impact

Five numbers show the platform catches what got through before, without becoming a tax.

| Metric | Baseline | Target | How measured |
|---|---|---|---|
| Incidents from agent defects | 3 a quarter | 0 on money-moving agents | Incident reviews |
| Past incidents caught | 0 of 3 | 3 of 3 | Incident scenarios against the old versions |
| Releases gated | 0 percent | 100 percent | Deploys against gate ids |
| Gate time p95 | None | Under 45 minutes | Orchestrator timings |
| Harness flake rate | Unknown | Under 1 percent of runs | Harness error codes |

**How:**
1. Run the three incident scenarios against the old versions: all three must block.
2. Count overrides per team each month; a rising count means a threshold is wrong.

**Decision.** Headline incidents from agent defects, because that is what cost $41k and a regulator finding.

**Trap.** Counting tests run. Ten thousand passing happy paths caught none of the three incidents.

## 14. Failure Modes

The test platform fails in its own ways.

**How:**
1. **Simulator drift**: the ledger simulator answers differently from the vendor; nightly contract tests against UAT fail the simulator build and mark affected gates inconclusive.
2. **Provider model change**: the weekly baseline shows a shift with no release, and cassettes for that model are re-recorded.
3. **Quarantine growth**: capped at 5 percent of an agent's scenarios; over the cap, the agent's gate is inconclusive.
4. **Gate storm**: queues by priority within 4 concurrent gates.
5. **Sandbox egress**: deny-by-default network policy; any blocked connection fails the run and alerts Security.

**Decision.** The gate fails closed, with a break-glass hotfix path that needs two approvers and a full gate within 24 hours.

**Trap.** Trusting simulators forever. Once they drift, every green gate is a test of a system you no longer run.

## 15. Build Order

Five phases over 26 weeks for 6 engineers, each ending with a number.

**How:**
1. **Weeks 1-5**: sandboxes, simulators, recorder and replay for the refunds, reconciliation and onboarding agents. Measure: all 3 incidents reproduced.
2. **Weeks 6-10**: fault proxy and crash sweep. Measure: duplicate refunds and ledger posts caught on the old versions.
3. **Weeks 11-15**: trajectory scorer, baselines and the gate in warn-only mode for 12 money-moving agents. Measure: false-block rate.
4. **Weeks 16-20**: red-team runner with Security's library, blocking on, overrides and evidence. Measure: releases gated on those 12.
5. **Weeks 21-26**: the other 28 agents, the EU pool, cost levers. Measure: 100 percent gated, p95 under 45 minutes.

**Decision.** Warn-only for 5 weeks before blocking, because thresholds set before seeing real noise block good releases and teams learn to override.

**Trap.** Building the red-team suite first because it is visible. Two of three incidents were faults and crashes.

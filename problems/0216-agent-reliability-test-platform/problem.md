### Context

A payments company with a US entity and an EU entity (an e-money institution in Dublin) runs 40 long-running agents built by 9 teams: disputes, refunds, reconciliation, collections, merchant onboarding, KYC refresh, payouts and more. A run can last from minutes to 5 days, because agents wait on webhooks and human approvals, and every agent runs as a durable workflow. Last quarter three incidents got through: during a provider brownout the refunds agent double-refunded 212 customers ($41,000); a deploy restarted the reconciliation agent mid-run and it posted 37 ledger adjustments twice; and a pen tester's merchant document got the onboarding agent to email a merchant's bank details to an outside address. Each team tests only its happy path before release. The CTO wants one pre-release reliability platform that every agent passes through, and the EU regulator expects evidence of resilience testing under DORA.

### Requirements

- Fault injection: model 429s, 5xx errors and timeouts, and tool errors, injected at a chosen step of a run.
- Crash-resume sweeps: kill a run at every step boundary, both before the checkpoint is written and after a side effect but before the checkpoint, then resume it.
- Trajectory evals: score the tool calls, their order, forbidden calls and budgets, not only the final answer.
- A red-team suite by category (prompt injection, data exfiltration, privilege escalation, harmful action) with a must-block list from Security.
- One release gate per agent release that combines all four, says block, warn or pass with reasons, and allows a logged override.
- Tests never touch production money movement, production data or real customers. The core ledger is a vendor system with one shared UAT environment that cannot be cloned.

### Scale and constraints

- 40 agents (28 US, 12 EU); 60 releases a week across them (prompt, model, tool or code changes).
- A typical run has 12 steps: 12 model calls averaging 5,000 input and 250 output tokens, and 6 tool calls, 2 of them with side effects.
- Agents run on Sonnet 5.5 ($2 input, $10 output, $0.20 cache reads per million tokens); Haiku 5.5 costs $0.10 and $0.50.
- A full release suite must finish in under 45 minutes.
- Budget: $30,000 a month all in, model spend and test compute. Team: 6 platform engineers for 6 months.
- EU agents' test data and runs stay in the EU. Gate evidence is kept 5 years, by the compliance team's rule.

### What a strong answer covers

- How a test run is isolated so that faults, crashes and attacks cannot reach real systems or leak between runs.
- How a run is replayed deterministically when the model itself is not deterministic.
- Which failures are retried and which are never retried, and how a flaky eval is told apart from a flaky agent.
- The monthly cost of the suite and its wall-clock time, with the arithmetic.
- Who owns scenarios, attacks, thresholds and overrides.
- Exactly what blocks a release and what only warns.

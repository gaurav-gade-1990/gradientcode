import { Link } from "react-router";
import { PageShell } from "../components/Nav";
import { useCompanies, useProgress } from "../lib/hooks";
import type { Company, GreenCardEdge } from "../lib/types";

export const EDGE_LABEL: Record<GreenCardEdge, string> = {
  strong: "Green card: strong edge",
  some: "Green card: some edge",
  none: "Green card: no edge",
};
export const EDGE_CLASS: Record<GreenCardEdge, string> = {
  strong: "bg-gc-green/15 text-gc-green",
  some: "bg-fill3 text-label",
  none: "bg-fill3 text-muted",
};

export function TierPill({ tier }: { tier: Company["tier"] }) {
  return (
    <span className={`inline-flex h-6 items-center rounded-full px-2.5 text-[12px] font-medium ${tier === 1 ? "bg-accent/15 text-accent" : "bg-fill3 text-label"}`}>
      Tier {tier}
    </span>
  );
}

export function EdgePill({ edge }: { edge: GreenCardEdge }) {
  return <span className={`inline-flex h-6 items-center rounded-full px-2.5 text-[12px] font-medium ${EDGE_CLASS[edge]}`}>{EDGE_LABEL[edge]}</span>;
}

/** One thin bar per round, its height the share of the company's reported questions. */
function RoundBars({ c, rounds }: { c: Company; rounds: string[] }) {
  const peak = Math.max(1, ...Object.values(c.roundCounts));
  return (
    <div className="flex h-8 items-end gap-1" aria-hidden>
      {rounds.map((r) => (
        <div key={r} className="w-2.5 rounded-sm bg-fill2" style={{ height: "100%" }} title={`${r}: ${c.roundCounts[r] ?? 0}`}>
          <div className="w-full rounded-sm bg-accent" style={{ height: `${((c.roundCounts[r] ?? 0) / peak) * 100}%`, marginTop: `${100 - ((c.roundCounts[r] ?? 0) / peak) * 100}%` }} />
        </div>
      ))}
    </div>
  );
}

export default function Companies() {
  const { companies, error } = useCompanies();
  const { solved } = useProgress();
  const list = [...(companies?.companies ?? [])].sort((a, b) => a.tier - b.tier);
  return (
    <PageShell>
      <h1 className="mb-1 text-[24px] font-semibold text-strong">Companies</h1>
      <p className="mb-6 max-w-[760px] text-[14px] text-muted">
        Reported interview questions for senior AI and forward-deployed engineer roles at {list.length || 12} companies, weighted toward Austin,
        each linked to the problems that practise it.{companies ? ` Research as of ${companies.asOf}.` : ""}
      </p>
      {error && <p className="text-gc-red">{error}</p>}
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
        {list.map((c) => {
          const verified = c.questions.filter((q) => q.verified).length;
          const done = c.topProblems.filter((s) => solved[s]).length;
          return (
            <Link key={c.id} to={`/companies/${c.id}`} className="group flex flex-col rounded-xl bg-layer1 p-5 transition-colors hover:bg-layer3" data-testid="company-card">
              <div className="mb-2 flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <div className="text-[16px] font-semibold text-strong group-hover:text-accent">{c.name}</div>
                  <div className="text-[13px] text-muted">
                    {c.questions.length} questions · {verified} confirmed
                  </div>
                </div>
                <RoundBars c={c} rounds={companies?.rounds ?? []} />
              </div>
              <div className="mb-3 flex flex-wrap gap-1.5">
                <TierPill tier={c.tier} />
                <EdgePill edge={c.gc} />
              </div>
              <p className="mb-4 flex-1 text-[14px] leading-[22px] text-label">{c.fit}</p>
              <div className="flex items-center gap-3">
                <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-fill2">
                  <div className="h-full rounded-full bg-gc-green" style={{ width: `${c.topProblems.length ? (done / c.topProblems.length) * 100 : 0}%` }} />
                </div>
                <span className="text-[12px] text-muted">
                  {done}/{c.topProblems.length} key problems
                </span>
              </div>
            </Link>
          );
        })}
      </div>
    </PageShell>
  );
}

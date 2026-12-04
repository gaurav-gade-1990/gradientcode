import { useMemo, useState } from "react";
import { Link, useParams } from "react-router";
import { IconCheck, IconChevronLeft } from "../components/Icons";
import { Markdown } from "../components/Markdown";
import { PageShell } from "../components/Nav";
import { Pill, diffText } from "../components/ui";
import { useCompanies, useIndex, useProgress } from "../lib/hooks";
import type { CompanyQuestion, ProblemSummary } from "../lib/types";
import { EdgePill, TierPill } from "./Companies";

const FREQ_CLASS: Record<CompanyQuestion["frequency"], string> = {
  "widely reported": "text-gc-green",
  "several reports": "text-label",
  "reported once": "text-muted",
};

function ProblemLink({ p, solved }: { p: ProblemSummary; solved: boolean }) {
  return (
    <Link
      to={`/problems/${p.slug}`}
      className="inline-flex h-6 items-center gap-1 rounded-full bg-fill3 px-2.5 text-[12px] text-strong hover:bg-fill2"
      data-testid="practice-link"
    >
      {solved && <IconCheck size={12} className="text-gc-green" />}
      {p.title}
    </Link>
  );
}

export default function CompanyPage() {
  const { id } = useParams();
  const { companies } = useCompanies();
  const { index } = useIndex();
  const { solved } = useProgress();
  const [round, setRound] = useState<string>("all");
  const [confirmedOnly, setConfirmedOnly] = useState(false);
  const bySlug = useMemo(() => new Map((index?.problems ?? []).map((p) => [p.slug, p])), [index]);

  if (!companies) return <PageShell>{null}</PageShell>;
  const c = companies.companies.find((x) => x.id === id);
  if (!c)
    return (
      <PageShell>
        <p className="text-muted">
          No company named "{id}". <Link to="/companies" className="text-gc-blue">All companies</Link>
        </p>
      </PageShell>
    );

  const rounds = companies.rounds.filter((r) => c.roundCounts[r]);
  const shown = c.questions.filter((q) => (round === "all" || q.round === round) && (!confirmedOnly || q.verified));
  const grouped = rounds.map((r) => ({ round: r, qs: shown.filter((q) => q.round === r) })).filter((g) => g.qs.length);
  const top = c.topProblems.map((s) => bySlug.get(s)).filter((p): p is ProblemSummary => !!p);

  return (
    <PageShell>
      <Link to="/companies" className="mb-4 inline-flex items-center gap-1 text-[13px] text-muted hover:text-strong">
        <IconChevronLeft size={14} /> Companies
      </Link>
      <div className="flex flex-col gap-6 lg:flex-row">
        <div className="min-w-0 flex-1">
          <h1 className="mb-2 text-[26px] font-semibold text-strong" data-testid="company-title">
            {c.name}
          </h1>
          <div className="mb-3 flex flex-wrap gap-1.5">
            <TierPill tier={c.tier} />
            <EdgePill edge={c.gc} />
          </div>
          <p className="mb-1 text-[14px] text-label">{c.austin}</p>
          <p className="mb-6 max-w-[760px] text-[14px] leading-[22px] text-strong">{c.fit}</p>

          <section className="mb-6 rounded-lg bg-layer1 p-4">
            <h2 className="mb-3 text-[15px] font-semibold text-strong">Interview loop</h2>
            <ol className="list-decimal space-y-1.5 pl-5 text-[14px] leading-[22px] text-label">
              {c.loop.map((s, i) => (
                <li key={i}>{s}</li>
              ))}
            </ol>
            <h3 className="mb-2 mt-4 text-[14px] font-semibold text-strong">What they probe hardest</h3>
            <ul className="list-disc space-y-1.5 pl-5 text-[14px] leading-[22px] text-label">
              {c.emphasis.map((s, i) => (
                <li key={i}>{s}</li>
              ))}
            </ul>
          </section>

          <div className="mb-3 flex flex-wrap items-center gap-2" data-testid="round-filter">
            <Pill active={round === "all"} onClick={() => setRound("all")}>
              All rounds · {c.questions.length}
            </Pill>
            {rounds.map((r) => (
              <Pill key={r} active={round === r} onClick={() => setRound(r)}>
                {r} · {c.roundCounts[r]}
              </Pill>
            ))}
            <label className="ml-auto flex cursor-pointer items-center gap-2 text-[13px] text-label">
              <input type="checkbox" checked={confirmedOnly} onChange={(e) => setConfirmedOnly(e.target.checked)} />
              Confirmed only
            </label>
          </div>

          {grouped.map((g) => (
            <section key={g.round} className="mb-5 overflow-hidden rounded-lg bg-layer1" data-testid="question-group">
              <div className="flex items-center justify-between border-b border-divider px-4 py-3">
                <h2 className="text-[15px] font-semibold text-strong">{g.round}</h2>
                <span className="text-[12px] text-muted">{g.qs.length}</span>
              </div>
              <ul>
                {g.qs.map((q, i) => (
                  <li key={i} className={`px-4 py-3 ${i % 2 === 0 ? "bg-fill4" : ""}`} data-testid="question">
                    <div className="text-[14px] leading-[22px] text-strong">
                      <Markdown>{q.text}</Markdown>
                    </div>
                    <div className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-[12px]">
                      <span className={FREQ_CLASS[q.frequency]}>{q.frequency}</span>
                      {!q.verified && <span className="rounded bg-fill3 px-1.5 text-medium">unverified</span>}
                      {q.sourceUrl ? (
                        <a href={q.sourceUrl} target="_blank" rel="noreferrer" className="text-gc-blue hover:underline">
                          {q.sourceLabel}
                        </a>
                      ) : (
                        q.sourceLabel && <span className="text-muted">{q.sourceLabel}</span>
                      )}
                      {q.topics.map((t) => (
                        <span key={t} className="text-muted">
                          #{t}
                        </span>
                      ))}
                    </div>
                    {(q.gc.length > 0 || q.styx.length > 0) && (
                      <div className="mt-2 flex flex-wrap items-center gap-1.5">
                        <span className="text-[12px] text-muted">Practise:</span>
                        {q.gc.map((s) => {
                          const p = bySlug.get(s);
                          return p ? <ProblemLink key={s} p={p} solved={!!solved[s]} /> : null;
                        })}
                        {q.styx.map((s) => (
                          <span key={s} className="inline-flex h-6 items-center rounded-full border border-line px-2.5 text-[12px] text-label" title="Study this in the Styx app">
                            {s}
                          </span>
                        ))}
                      </div>
                    )}
                  </li>
                ))}
              </ul>
            </section>
          ))}
          {grouped.length === 0 && <p className="text-muted">No questions match this filter.</p>}
        </div>

        <aside className="w-full shrink-0 space-y-4 lg:w-[320px]">
          <section className="rounded-lg bg-layer1 p-4">
            <h2 className="mb-3 text-[15px] font-semibold text-strong">Practise first</h2>
            <ul className="space-y-1">
              {top.map((p) => (
                <li key={p.slug}>
                  <Link to={`/problems/${p.slug}`} className="flex items-center gap-2 rounded px-1 py-1 text-[13px] hover:bg-fill3">
                    <span className="flex w-4 justify-center">
                      {solved[p.slug] ? <IconCheck size={14} className="text-gc-green" /> : <span className="h-3 w-3 rounded-full border border-line" />}
                    </span>
                    <span className="flex-1 truncate text-strong">{p.title}</span>
                    <span className={`text-[12px] ${diffText[p.difficulty]}`}>{p.difficulty === "Medium" ? "Med." : p.difficulty}</span>
                  </Link>
                </li>
              ))}
            </ul>
            <Link to="/study-plans/austin-ai-company-prep" className="mt-3 block text-[13px] text-gc-blue hover:underline">
              8-week Austin AI company prep plan
            </Link>
          </section>
          <section className="rounded-lg bg-layer1 p-4">
            <h2 className="mb-3 text-[15px] font-semibold text-strong">Roles and pay</h2>
            <ul className="space-y-3">
              {c.roles.map((r, i) => (
                <li key={i} className="text-[13px] leading-[19px]">
                  <div className="font-medium text-strong">{r.title}</div>
                  <div className="text-label">
                    {r.location} · {r.pay}
                  </div>
                  <div className="text-muted">{r.status}</div>
                </li>
              ))}
            </ul>
            <p className="mt-3 text-[13px] leading-[19px] text-label">{c.comp}</p>
          </section>
          <section className="rounded-lg bg-layer1 p-4">
            <h2 className="mb-2 text-[15px] font-semibold text-strong">Work authorization</h2>
            <p className="text-[13px] leading-[19px] text-label">{c.gcNote}</p>
          </section>
        </aside>
      </div>
    </PageShell>
  );
}

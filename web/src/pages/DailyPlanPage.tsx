import { useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router";
import { IconCheck } from "../components/Icons";
import { PageShell } from "../components/Nav";
import { useDailyPlan, useProgress } from "../lib/hooks";
import { styxHref } from "../lib/links";
import { getPlanDone, PROGRESS_EVENT, setPlanDone } from "../lib/storage";
import type { DailyPlan, PlanDay, PlanItem } from "../lib/types";

/** Today's date as YYYY-MM-DD in the reader's own time zone. */
function localToday(): string {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

/** The plan day to open on: today, or the first day before the plan starts, or the last day after it ends. */
function todayIn(plan: DailyPlan, today: string): { week: number; day: PlanDay; when: "before" | "during" | "after" } {
  const days = plan.weeks.flatMap((w) => w.days.map((d) => ({ week: w.n, day: d })));
  if (today < plan.start) return { ...days[0], when: "before" };
  if (today > plan.end) return { ...days[days.length - 1], when: "after" };
  return { ...days.find((x) => x.day.date === today)!, when: "during" };
}

function usePlanDone() {
  const [done, setDone] = useState(getPlanDone);
  useEffect(() => {
    const h = () => setDone(getPlanDone());
    window.addEventListener(PROGRESS_EVENT, h);
    window.addEventListener("storage", h);
    return () => {
      window.removeEventListener(PROGRESS_EVENT, h);
      window.removeEventListener("storage", h);
    };
  }, []);
  return done;
}

/** A problem item counts as done once the problem is solved; any item can also be ticked by hand. */
function isDone(it: PlanItem, done: Record<string, number>, solved: Record<string, number>): boolean {
  if (done[it.id]) return true;
  return !!it.gc?.startsWith("problems/") && !!solved[it.gc.slice("problems/".length)];
}

const APP_BADGE: Record<PlanItem["app"], string> = {
  gradient: "bg-accent/15 text-accent",
  styx: "bg-gc-blue/15 text-gc-blue",
  none: "bg-fill3 text-muted",
};
const APP_NAME: Record<PlanItem["app"], string> = { gradient: "GradientCode", styx: "Styx", none: "Offline" };

function ItemRow({ it, checked }: { it: PlanItem; checked: boolean }) {
  const label = <span className={checked ? "text-muted line-through decoration-1" : "text-strong"}>{it.text}</span>;
  const styx = it.app === "styx" ? styxHref(it.styxWeb) : null;
  return (
    <li className="flex items-start gap-3 px-4 py-2.5" data-testid="plan-item">
      <button
        type="button"
        role="checkbox"
        aria-checked={checked}
        aria-label={`Done: ${it.text}`}
        onClick={() => setPlanDone(it.id, !checked)}
        className={`mt-0.5 flex h-[18px] w-[18px] shrink-0 items-center justify-center rounded border ${checked ? "border-gc-green bg-gc-green text-white" : "border-line hover:border-label"}`}
      >
        {checked && <IconCheck size={13} />}
      </button>
      <div className="min-w-0 flex-1 text-[14px] leading-[20px]">
        {it.gc ? (
          <Link to={`/${it.gc}`} className="hover:underline" data-testid="plan-link">
            {label}
          </Link>
        ) : styx ? (
          <a href={styx} target="_blank" rel="noreferrer" className="hover:underline" data-testid="plan-link">
            {label} <span className="text-[12px] text-muted">↗</span>
          </a>
        ) : (
          label
        )}
        {it.meta && <div className="text-[12px] text-muted">{it.meta}</div>}
      </div>
      <span className={`hidden h-5 shrink-0 items-center rounded-full px-2 text-[11px] font-medium sm:inline-flex ${APP_BADGE[it.app]}`}>{APP_NAME[it.app]}</span>
      <span className="w-12 shrink-0 text-right text-[12px] text-muted">{it.minutes ? `${it.minutes} min` : ""}</span>
    </li>
  );
}

function DayCard({ day, highlight, top, done, solved }: { day: PlanDay; highlight?: boolean; top?: boolean; done: Record<string, number>; solved: Record<string, number> }) {
  const blocks: { name: string; items: PlanItem[] }[] = [];
  for (const it of day.items) {
    const last = blocks[blocks.length - 1];
    if (last && last.name === it.block) last.items.push(it);
    else blocks.push({ name: it.block, items: [it] });
  }
  const n = day.items.filter((it) => isDone(it, done, solved)).length;
  const kind = day.kind === "mock" ? "Mock loop" : day.kind === "review" ? "Review and job search" : "2 focused hours";
  return (
    <section
      id={top ? undefined : day.date}
      className={`mb-4 overflow-hidden rounded-lg bg-layer1 ${highlight ? "ring-2 ring-accent" : ""}`}
      data-testid={top ? "plan-today" : "plan-day"}
    >
      <div className="flex items-center justify-between border-b border-divider px-4 py-3">
        <h3 className="text-[15px] font-semibold text-strong">
          {day.label}
          <span className="ml-2 text-[12px] font-normal text-muted">{kind}</span>
        </h3>
        <span className={`text-[12px] ${n === day.items.length ? "text-gc-green" : "text-muted"}`}>
          {n}/{day.items.length}
        </span>
      </div>
      {blocks.map((b) => (
        <div key={b.name}>
          <div className="bg-fill4 px-4 pt-2 pb-1 text-[11px] font-medium tracking-wide text-muted uppercase">{b.name}</div>
          <ul>
            {b.items.map((it) => (
              <ItemRow key={it.id} it={it} checked={isDone(it, done, solved)} />
            ))}
          </ul>
        </div>
      ))}
    </section>
  );
}

export default function DailyPlanPage() {
  const { plan, error } = useDailyPlan();
  const { solved } = useProgress();
  const done = usePlanDone();
  const [params, setParams] = useSearchParams();
  const today = useMemo(() => (plan ? todayIn(plan, localToday()) : null), [plan]);
  if (error) return <PageShell><p className="text-muted">Could not load the plan: {error}</p></PageShell>;
  if (!plan || !today) return <PageShell>{null}</PageShell>;

  const weekN = Math.min(plan.weeks.length, Math.max(1, Number(params.get("week")) || today.week));
  const week = plan.weeks[weekN - 1];
  const all = plan.weeks.flatMap((w) => w.days.flatMap((d) => d.items));
  const total = all.filter((it) => isDone(it, done, solved)).length;
  const weekItems = week.days.flatMap((d) => d.items);
  const weekDone = weekItems.filter((it) => isDone(it, done, solved)).length;

  return (
    <PageShell>
      <div className="mb-5 flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-[24px] font-semibold text-strong" data-testid="daily-plan-title">
            {plan.title}
          </h1>
          <p className="max-w-[720px] text-[14px] text-muted">
            Four blocks a day: Styx recall, a timed GradientCode problem, a rotating depth block, and saying it out loud. Saturday is a mock
            loop; Sunday is review plus the job search. The reasoning behind it is in the{" "}
            <a href={plan.doc} target="_blank" rel="noreferrer" className="text-gc-blue hover:underline">
              plan doc
            </a>
            .
          </p>
          <Link
            to="/plan/method"
            className="mt-3 inline-flex h-8 items-center rounded-lg bg-fill3 px-3 text-[13px] font-medium text-strong hover:bg-fill2"
            data-testid="method-link"
          >
            How to study: the method and template →
          </Link>
        </div>
        <div className="text-right">
          <div className="text-[22px] font-semibold text-strong">
            {total}/{all.length}
          </div>
          <div className="text-[12px] text-muted">items done</div>
        </div>
      </div>

      <h2 className="mb-2 text-[13px] font-medium tracking-wide text-muted uppercase">
        {today.when === "before" ? "Starts Monday" : today.when === "after" ? "Plan finished: the last day" : `Today · week ${today.week}`}
      </h2>
      <DayCard day={today.day} highlight top done={done} solved={solved} />

      <div className="mt-8 mb-3 flex flex-wrap gap-2" role="tablist" aria-label="Weeks">
        {plan.weeks.map((w) => (
          <button
            key={w.n}
            role="tab"
            aria-selected={w.n === weekN}
            onClick={() => setParams({ week: String(w.n) }, { replace: true })}
            className={`h-8 rounded-full px-3 text-[13px] ${w.n === weekN ? "bg-strong text-page" : "bg-fill3 text-label hover:bg-fill2"}`}
            data-testid="plan-week-tab"
          >
            Week {w.n}
          </button>
        ))}
      </div>
      <div className="mb-4 rounded-lg bg-layer1 px-4 py-3" data-testid="plan-week">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h2 className="text-[17px] font-semibold text-strong">
            Week {week.n} · {week.title} <span className="text-[13px] font-normal text-muted">{week.dates}</span>
          </h2>
          <span className="text-[12px] text-muted">
            {weekDone}/{weekItems.length} done
          </span>
        </div>
        <p className="mt-1 text-[13px] text-label">
          <span className="text-muted">Exit check:</span> {week.exit}
        </p>
        <p className="text-[13px] text-label">
          <span className="text-muted">Job search:</span> {week.jobs}
        </p>
      </div>
      {week.days.map((d) => (
        <DayCard key={d.date} day={d} highlight={d.date === today.day.date && today.when === "during"} done={done} solved={solved} />
      ))}
    </PageShell>
  );
}

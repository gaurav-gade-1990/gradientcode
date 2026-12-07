import { useEffect, useState } from "react";
import { Link } from "react-router";
import { IconChevronLeft } from "../components/Icons";
import { Markdown } from "../components/Markdown";
import { PageShell } from "../components/Nav";
import { loadStudyMethod, methodTemplate } from "../lib/data";

/** How to study: the seven-step method, the blank template, and a worked example. */
export default function StudyMethodPage() {
  const [md, setMd] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [copied, setCopied] = useState(false);
  useEffect(() => {
    loadStudyMethod().then(setMd, (e) => setError(String(e.message ?? e)));
  }, []);
  const copy = async () => {
    if (!md) return;
    await navigator.clipboard.writeText(methodTemplate(md));
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };
  return (
    <PageShell>
      <div className="mb-4 flex items-center justify-between gap-4">
        <Link to="/plan" className="inline-flex items-center gap-1 text-[13px] text-muted hover:text-strong">
          <IconChevronLeft size={14} /> My Plan
        </Link>
        <button
          type="button"
          onClick={copy}
          disabled={!md}
          className="h-8 rounded-lg bg-gc-green px-3 text-[13px] font-medium text-white hover:bg-gc-green-hover disabled:opacity-50"
          data-testid="copy-template"
        >
          {copied ? "Copied" : "Copy blank template"}
        </button>
      </div>
      <h1 className="mb-1 text-[24px] font-semibold text-strong">How to study</h1>
      <p className="mb-5 text-[14px] text-muted">Read once, recall many times. The method, a blank template to copy, and a worked example.</p>
      {error && <p className="text-muted">Could not load the guide: {error}</p>}
      {md && (
        <article className="max-w-[860px] rounded-lg bg-layer1 px-6 py-5" data-testid="study-method">
          <Markdown prose>{md}</Markdown>
        </article>
      )}
    </PageShell>
  );
}

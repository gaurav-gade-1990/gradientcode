// Builds the content bundle the iOS app ships with, from the same built JSON the site serves.
// Markdown is rendered to HTML here, with the site's own <Markdown> component, so the app shows exactly what the site shows.
//
//   pnpm ios-content        (runs scripts/build.py first, then this)
//
// Output: ../ios/GradientCode/Content/ (git-ignored; regenerated on every run).
import { copyFileSync, mkdirSync, readFileSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { join, resolve } from "node:path";
import { renderToStaticMarkup } from "react-dom/server";
import { Markdown } from "../src/components/Markdown";

const WEB = process.cwd(); // `pnpm ios-content` runs from web/
const PUBLIC = join(WEB, "public");
const OUT = resolve(WEB, "../ios/GradientCode/Content");

const html = (md: string | null | undefined, prose = false) => (md ? renderToStaticMarkup(<Markdown prose={prose}>{md}</Markdown>) : null);

rmSync(OUT, { recursive: true, force: true });
mkdirSync(join(OUT, "problems"), { recursive: true });

// Problems: keep every field the site has and add the rendered HTML beside the markdown.
let n = 0;
for (const f of readdirSync(join(PUBLIC, "problems"))) {
  if (!f.endsWith(".json") || f === "index.json") continue;
  const p = JSON.parse(readFileSync(join(PUBLIC, "problems", f), "utf8"));
  const design = p.meta.type === "design" || "rubric" in p;
  p.html = {
    description: html(p.description, design),
    editorial: design ? null : html(p.editorial),
    walkthrough: html(p.walkthrough, design),
    solution: design ? html(p.solution, true) : null,
  };
  writeFileSync(join(OUT, "problems", f), JSON.stringify(p));
  n++;
}
copyFileSync(join(PUBLIC, "problems", "index.json"), join(OUT, "index.json"));

// Companies: question text is markdown too (bold, quotes).
const companies = JSON.parse(readFileSync(join(PUBLIC, "companies.json"), "utf8"));
for (const c of companies.companies) for (const q of c.questions) q.html = html(q.text, true);
writeFileSync(join(OUT, "companies.json"), JSON.stringify(companies));

// The daily prep plan, as built for the site.
copyFileSync(join(PUBLIC, "daily-plan.json"), join(OUT, "daily-plan.json"));

// The study method guide, prerendered like problem text.
writeFileSync(join(OUT, "study-method.html"), html(readFileSync(join(PUBLIC, "study-method.md"), "utf8"), true)!);

// The judge: the site's own worker and Python harness.
for (const name of ["pyodide-worker.js", "harness.py", "gc_runtime.py"]) copyFileSync(join(PUBLIC, name), join(OUT, name));

// Styles: the site's theme variables and markdown rules, switched by the system appearance instead of data-theme.
const css = readFileSync(join(WEB, "src/index.css"), "utf8");
const block = (selector: string) => {
  const start = css.indexOf(selector);
  return css.slice(css.indexOf("{", start) + 1, css.indexOf("}", start));
};
const dark = block(':root,\n[data-theme="dark"]');
const light = block('[data-theme="light"]');
const md = css.slice(css.indexOf("/* ---------- markdown"), css.indexOf("/* example blocks"));
writeFileSync(
  join(OUT, "content.css"),
  `:root {${light}}
@media (prefers-color-scheme: dark) { :root {${dark}} }
:root { --font-sans: -apple-system, "SF Pro Text", "Helvetica Neue", sans-serif; --font-mono: "SF Mono", Menlo, monospace; }
html { -webkit-text-size-adjust: 100%; }
body { margin: 0; padding: 16px 16px 32px; background: transparent; color: var(--text); font-family: var(--font-sans); -webkit-font-smoothing: antialiased; }
.md pre, .md table, .md .katex-display { max-width: 100%; overflow-x: auto; }
${md}`,
);

// KaTeX: its stylesheet plus the woff2 fonts it points at (every WebKit version the app supports reads woff2).
mkdirSync(join(OUT, "katex/fonts"), { recursive: true });
const katex = join(WEB, "node_modules/katex/dist");
copyFileSync(join(katex, "katex.min.css"), join(OUT, "katex/katex.min.css"));
for (const f of readdirSync(join(katex, "fonts"))) if (f.endsWith(".woff2")) copyFileSync(join(katex, "fonts", f), join(OUT, "katex/fonts", f));

console.log(`iOS content: ${n} problems, ${companies.companies.length} companies -> ${OUT}`);

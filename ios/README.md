# GradientCode for iOS

A native SwiftUI app with the same content as gradient.appres.ai: every problem with its description, editorial and walkthrough, the study plans, the company interview pages, and progress.

- **Content** is bundled, built from the same JSON the site serves. `web/ios-content/prerender.tsx` renders the markdown with the site's own `<Markdown>` component (KaTeX and highlighting included), so text reads the same as on the web.
- **Code is judged** by the site's own Pyodide worker and `harness.py`, running in a hidden web view (`JudgeEngine.swift`). The first Run downloads Pyodide and NumPy from jsDelivr, so it needs a connection.
- **Design and leadership problems** are self-scored against the rubric. Covering 70% marks them complete, the same rule as the site.
- **Progress** (solved, attempted, drafts, rubric ticks) is kept on the device.

## Build

```sh
cd web && pnpm ios-content      # builds the problems, then writes ios/GradientCode/Content/
cd ../ios && xcodegen generate  # writes GradientCode.xcodeproj
open GradientCode.xcodeproj
```

Re-run `pnpm ios-content` after changing problems or companies. The content folder and the Xcode project are generated, so neither is committed.

## Test

```sh
xcodebuild -project GradientCode.xcodeproj -scheme GradientCode -destination 'platform=iOS Simulator,name=iPhone 18 Pro' test
```

The UI tests open a problem, check that the reference solution for Stable Softmax is Accepted and that the starter code is not, and open a company page and the company prep plan.

## Deep links

`gradientcode://problems/<slug>`, `gradientcode://study-plans/<id>` and `gradientcode://companies/<id>` mirror the site's paths. In debug builds, `GC_OPEN=<link>` opens one at launch.

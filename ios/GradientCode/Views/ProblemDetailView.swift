import SwiftUI

struct ProblemDetailView: View {
    let slug: String
    @Environment(ContentStore.self) private var content
    @State private var doc: ProblemDoc?
    @State private var error: String?

    var body: some View {
        Group {
            if let doc {
                if doc.isDesign { DesignProblemView(slug: slug, doc: doc) } else { CodeProblemView(slug: slug, doc: doc) }
            } else if let error {
                ContentUnavailableView("Problem unavailable", systemImage: "exclamationmark.triangle", description: Text(error))
            } else {
                ProgressView()
            }
        }
        .navigationTitle(doc?.meta.title ?? "")
        .navigationBarTitleDisplayMode(.inline)
        .task(id: slug) {
            do { doc = try content.doc(slug) } catch { self.error = error.localizedDescription }
        }
    }
}

/// Segmented tabs over a page of rendered HTML, the iPhone version of the site's left-hand tabs.
struct DocTabs<Tab: Hashable & CaseIterable & RawRepresentable>: View where Tab.RawValue == String, Tab.AllCases: RandomAccessCollection {
    @Binding var selection: Tab
    var body: some View {
        Picker("Section", selection: $selection) {
            ForEach(Tab.allCases, id: \.self) { Text($0.rawValue).tag($0) }
        }
        .pickerStyle(.segmented)
        .padding(.horizontal)
        .padding(.vertical, 8)
    }
}

struct MissingText: View {
    let what: String
    var body: some View {
        ContentUnavailableView(what, systemImage: "doc.text", description: Text("Not written for this problem yet."))
    }
}

// MARK: - Code problems

struct CodeProblemView: View {
    enum Section: String, CaseIterable { case description = "Description", editorial = "Editorial", walkthrough = "Explained", code = "Code" }

    let slug: String
    let doc: ProblemDoc
    @Environment(ContentStore.self) private var content
    @State private var section: Section = .description

    var body: some View {
        VStack(spacing: 0) {
            DocTabs(selection: $section)
            switch section {
            case .description: HTMLView(html: header + (doc.html.description ?? ""), root: content.directory)
            case .editorial: page(doc.html.editorial, missing: "No editorial")
            case .walkthrough: page(doc.html.walkthrough, missing: "No explanation")
            case .code: CodeWorkspace(slug: slug, doc: doc)
            }
        }
    }

    private var header: String {
        let d = doc.meta.difficulty
        let color = d == .easy ? "#00b8a3" : d == .medium ? "#ffb800" : "#ff375f"
        let tags = doc.meta.tags.map { "<span style=\"margin-right:10px\">\($0)</span>" }.joined()
        return "<p style=\"font-size:13px;margin:0 0 12px\"><b style=\"color:\(color)\">\(d.rawValue)</b> &nbsp; <span style=\"color:var(--text-muted, gray)\">\(tags)</span></p>"
    }

    @ViewBuilder private func page(_ html: String?, missing: String) -> some View {
        if let html { HTMLView(html: html, root: content.directory) } else { MissingText(what: missing) }
    }
}

struct CodeWorkspace: View {
    let slug: String
    let doc: ProblemDoc
    @Environment(ProgressStore.self) private var progress
    @Environment(JudgeEngine.self) private var judge
    @State private var code = ""
    @State private var result: JudgeResult?
    @State private var running = false
    @State private var showResult = false

    var body: some View {
        VStack(spacing: 0) {
            if let signature = doc.meta.signature {
                Text(signature)
                    .font(.system(.caption, design: .monospaced))
                    .foregroundStyle(.secondary)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .padding(.horizontal)
                    .padding(.bottom, 4)
            }
            TextEditor(text: $code)
                .font(.system(size: 13, design: .monospaced))
                .textInputAutocapitalization(.never)
                .autocorrectionDisabled()
                .scrollContentBackground(.hidden)
                .background(Color(.secondarySystemBackground))
                .accessibilityIdentifier("code-editor")
                .onChange(of: code) { _, new in progress.setDraft(slug, new) }
            HStack {
                engineLabel
                Spacer()
                Button("Reset") { code = doc.starter ?? "" }
                    .buttonStyle(.bordered)
                Button("Run") { Task { await run(submit: false) } }
                    .buttonStyle(.bordered)
                    .disabled(running)
                    .accessibilityIdentifier("run")
                Button("Submit") { Task { await run(submit: true) } }
                    .buttonStyle(.borderedProminent)
                    .tint(Theme.green)
                    .disabled(running)
                    .accessibilityIdentifier("submit")
            }
            .padding()
        }
        .onAppear {
            if code.isEmpty { code = progress.draft(slug) ?? doc.starter ?? "" }
            judge.warmUp()
        }
        .sheet(isPresented: $showResult) {
            if let result { JudgeResultView(result: result) }
        }
    }

    @ViewBuilder private var engineLabel: some View {
        if running {
            HStack(spacing: 6) { ProgressView(); Text("Judging…") }.font(.caption)
        } else {
            switch judge.state {
            case .loading: HStack(spacing: 6) { ProgressView(); Text("Loading Python…") }.font(.caption).foregroundStyle(.secondary)
            case .failed: Text("Python unavailable").font(.caption).foregroundStyle(Theme.hard)
            case .ready: Text("Python ready").font(.caption).foregroundStyle(.secondary)
            case .idle: EmptyView()
            }
        }
    }

    private func run(submit: Bool) async {
        running = true
        defer { running = false }
        progress.markAttempted(slug)
        let cases = submit ? (doc.cases?.count ?? 0) : doc.visibleCases
        let r = await judge.judge(slug: slug, code: code, submit: submit, caseCount: cases, timeLimitMs: doc.meta.time_limit_ms)
        if submit && r.accepted { progress.markSolved(slug) }
        result = r
        showResult = true
    }
}

struct JudgeResultView: View {
    let result: JudgeResult
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        NavigationStack {
            List {
                Section {
                    VStack(alignment: .leading, spacing: 4) {
                        Text(result.status)
                            .font(.title2.weight(.semibold))
                            .foregroundStyle(result.accepted || result.status == "Finished" ? Theme.green : Theme.hard)
                            .accessibilityIdentifier("verdict")
                        if result.total > 0 {
                            Text("\(result.passed) / \(result.total) test cases passed · \(Int(result.runtime_ms)) ms").font(.subheadline).foregroundStyle(.secondary)
                        }
                        if let e = result.internalError { Text(e).font(.footnote).foregroundStyle(Theme.hard) }
                    }
                }
                ForEach(Array(result.cases.enumerated()), id: \.offset) { _, c in
                    Section {
                        if !c.input.isEmpty { field("Input", c.input) }
                        if let o = c.output { field("Output", o) }
                        if let x = c.expected { field("Expected", x) }
                        if let s = c.stdout, !s.isEmpty { field("Stdout", s) }
                        if let m = c.message { field("Message", m) }
                        if let e = c.error { field("Error", e, color: Theme.hard) }
                    } header: {
                        HStack {
                            Text(c.hidden ? "\(c.name) (hidden)" : c.name)
                            Spacer()
                            Text(c.status).foregroundStyle(c.status == "Accepted" ? Theme.green : Theme.hard)
                        }
                    }
                }
            }
            .navigationTitle("Result")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar { Button("Done") { dismiss() } }
        }
    }

    private func field(_ label: String, _ value: String, color: Color = .primary) -> some View {
        VStack(alignment: .leading, spacing: 2) {
            Text(label).font(.caption).foregroundStyle(.secondary)
            Text(value).font(.system(.footnote, design: .monospaced)).foregroundStyle(color).textSelection(.enabled)
        }
    }
}

// MARK: - Design problems and leadership cases

struct DesignProblemView: View {
    enum Section: String, CaseIterable { case prompt = "Prompt", rubric = "Rubric", answer = "Model answer", walkthrough = "Explained" }

    let slug: String
    let doc: ProblemDoc
    @Environment(ContentStore.self) private var content
    @State private var section: Section = .prompt

    var body: some View {
        VStack(spacing: 0) {
            DocTabs(selection: $section)
            switch section {
            case .prompt: HTMLView(html: doc.html.description ?? "", root: content.directory)
            case .rubric: RubricView(slug: slug, rubric: doc.rubric ?? Rubric(sections: []), minutes: doc.meta.time_minutes)
            case .answer:
                if let html = doc.html.solution { HTMLView(html: html, root: content.directory) } else { MissingText(what: "No model answer") }
            case .walkthrough:
                if let html = doc.html.walkthrough { HTMLView(html: html, root: content.directory) } else { MissingText(what: "No explanation") }
            }
        }
    }
}

/// Tick the criteria your answer covered; covering at least 70% marks the problem complete, as on the site.
struct RubricView: View {
    let slug: String
    let rubric: Rubric
    let minutes: Int?
    @Environment(ProgressStore.self) private var progress
    @State private var ticks: Set<String> = []

    private var total: Int { rubric.sections.reduce(0) { $0 + $1.criteria.count } }
    private var share: Double { total == 0 ? 0 : Double(ticks.count) / Double(total) }

    var body: some View {
        List {
            Section {
                VStack(alignment: .leading, spacing: 6) {
                    ProgressView(value: share).tint(share >= 0.7 ? Theme.green : Theme.accent)
                    Text("\(ticks.count) of \(total) criteria covered\(minutes.map { " · \($0)-minute answer" } ?? "")")
                        .font(.footnote).foregroundStyle(.secondary)
                }
                Button(progress.isSolved(slug) ? "Completed" : "Mark complete") { progress.markSolved(slug) }
                    .disabled(share < 0.7 || progress.isSolved(slug))
                    .accessibilityIdentifier("mark-complete")
            } footer: {
                Text("Write your answer section by section, reveal the model answer, then tick what you covered. 70% marks it complete.")
            }
            ForEach(rubric.sections) { s in
                Section {
                    Text(s.prompt).font(.subheadline).foregroundStyle(.secondary)
                    ForEach(Array(s.criteria.enumerated()), id: \.offset) { i, c in
                        let key = "\(s.n).\(i)"
                        Button {
                            if ticks.contains(key) { ticks.remove(key) } else { ticks.insert(key) }
                            progress.setTicks(slug, ticks)
                            progress.markAttempted(slug)
                        } label: {
                            HStack(alignment: .top, spacing: 10) {
                                Image(systemName: ticks.contains(key) ? "checkmark.square.fill" : "square")
                                    .foregroundStyle(ticks.contains(key) ? Theme.green : .secondary)
                                Text(c).foregroundStyle(.primary).multilineTextAlignment(.leading)
                            }
                        }
                    }
                } header: {
                    Text("\(s.n). \(s.title)")
                }
            }
        }
        .onAppear { ticks = progress.ticks(slug) }
    }
}

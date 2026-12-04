import SwiftUI

struct TierPill: View {
    let tier: Int
    var body: some View {
        Text("Tier \(tier)")
            .font(.caption2.weight(.semibold))
            .padding(.horizontal, 7).padding(.vertical, 2)
            .background(tier == 1 ? Theme.accent.opacity(0.2) : Color.secondary.opacity(0.15), in: Capsule())
            .foregroundStyle(tier == 1 ? Theme.accent : .secondary)
    }
}

struct EdgePill: View {
    let edge: GreenCardEdge
    var body: some View {
        let color: Color = edge == .strong ? Theme.green : edge == .some ? Theme.medium : .secondary
        Text(edge.label)
            .font(.caption2.weight(.semibold))
            .padding(.horizontal, 7).padding(.vertical, 2)
            .background(color.opacity(0.15), in: Capsule())
            .foregroundStyle(color)
    }
}

/// Inline markdown (bold, italics, code) in question text.
func inlineMarkdown(_ s: String) -> AttributedString {
    (try? AttributedString(markdown: s, options: .init(interpretedSyntax: .inlineOnlyPreservingWhitespace))) ?? AttributedString(s)
}

struct CompaniesView: View {
    @Environment(ContentStore.self) private var content
    @Environment(ProgressStore.self) private var progress

    var body: some View {
        let companies = (content.companies?.companies ?? []).sorted { ($0.tier, $0.name) < ($1.tier, $1.name) }
        List {
            Section {
                ForEach(companies) { c in
                    let done = c.topProblems.filter(progress.isSolved).count
                    NavigationLink(value: Route.company(c.id)) {
                        VStack(alignment: .leading, spacing: 6) {
                            HStack {
                                Text(c.name).font(.headline)
                                Spacer()
                                TierPill(tier: c.tier)
                            }
                            Text(c.austin).font(.caption).foregroundStyle(.secondary).lineLimit(2)
                            HStack {
                                EdgePill(edge: c.gc)
                                Spacer()
                                Text("\(c.questions.count) questions · \(done)/\(c.topProblems.count) practised")
                                    .font(.caption2).foregroundStyle(.secondary)
                            }
                        }
                        .padding(.vertical, 4)
                    }
                }
            } footer: {
                if let asOf = content.companies?.asOf {
                    Text("Reported interview questions for senior AI engineer and FDE roles, researched \(asOf). Unconfirmed reports are marked.")
                }
            }
        }
        .navigationTitle("Companies")
        .gcDestinations()
    }
}

struct CompanyDetailView: View {
    let companyId: String
    @Environment(ContentStore.self) private var content
    @State private var round: String?
    @State private var confirmedOnly = false

    var body: some View {
        if let c = content.companies?.companies.first(where: { $0.id == companyId }) {
            let rounds = (content.companies?.rounds ?? []).filter { (c.roundCounts[$0] ?? 0) > 0 }
            let shown = c.questions.filter { (round == nil || $0.round == round) && (!confirmedOnly || $0.verified) }
            List {
                Section {
                    HStack { TierPill(tier: c.tier); EdgePill(edge: c.gc) }
                    Text(c.fit).font(.subheadline)
                    LabeledContent("Pay", value: c.comp)
                    LabeledContent("Austin", value: c.austin)
                }
                Section("Practise first") {
                    ForEach(c.topProblems.compactMap(content.summary)) { ProblemRow(problem: $0) }
                    NavigationLink("Austin AI company prep plan", value: Route.plan("austin-ai-company-prep"))
                }
                if !c.loop.isEmpty {
                    Section("The loop") { ForEach(c.loop, id: \.self) { Text($0).font(.subheadline) } }
                }
                if !c.emphasis.isEmpty {
                    Section("What they emphasise") { ForEach(c.emphasis, id: \.self) { Text($0).font(.subheadline) } }
                }
                Section {
                    Picker("Round", selection: $round) {
                        Text("All rounds · \(c.questions.count)").tag(String?.none)
                        ForEach(rounds, id: \.self) { Text("\($0) · \(c.roundCounts[$0] ?? 0)").tag(String?.some($0)) }
                    }
                    Toggle("Confirmed only", isOn: $confirmedOnly)
                }
                ForEach(rounds.filter { r in shown.contains { $0.round == r } }, id: \.self) { r in
                    Section(r) {
                        ForEach(Array(shown.filter { $0.round == r }.enumerated()), id: \.offset) { _, q in
                            QuestionRow(question: q)
                        }
                    }
                }
                Section("Roles") {
                    ForEach(c.roles, id: \.self) { role in
                        VStack(alignment: .leading, spacing: 2) {
                            Text(role.title).font(.subheadline.weight(.medium))
                            Text("\(role.location) · \(role.pay)").font(.caption).foregroundStyle(.secondary)
                            Text(role.status).font(.caption2).foregroundStyle(.secondary)
                        }
                    }
                }
                Section("Work authorization") { Text(c.gcNote).font(.subheadline) }
            }
            .navigationTitle(c.name)
            .navigationBarTitleDisplayMode(.inline)
        } else {
            ContentUnavailableView("Company not found", systemImage: "building.2")
        }
    }
}

struct QuestionRow: View {
    let question: CompanyQuestion
    @Environment(ContentStore.self) private var content

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            Text(inlineMarkdown(question.text)).font(.subheadline)
            HStack(spacing: 8) {
                Text(question.frequency).font(.caption2).foregroundStyle(.secondary)
                if !question.verified {
                    Text("unconfirmed").font(.caption2.weight(.semibold)).foregroundStyle(Theme.medium)
                }
                Spacer()
                if let url = URL(string: question.sourceUrl) {
                    Link(question.sourceLabel, destination: url).font(.caption2).lineLimit(1)
                }
            }
            ForEach(question.gc.compactMap(content.summary)) { p in
                NavigationLink(value: Route.problem(p.slug)) {
                    Label(p.title, systemImage: "chevron.left.forwardslash.chevron.right").font(.caption)
                }
            }
            if !question.styx.isEmpty {
                Text("Styx: " + question.styx.joined(separator: " · ")).font(.caption2).foregroundStyle(.secondary)
            }
        }
        .padding(.vertical, 2)
    }
}

struct ProfileView: View {
    @Environment(ContentStore.self) private var content
    @Environment(ProgressStore.self) private var progress
    @State private var confirmReset = false

    var body: some View {
        List {
            Section("Solved") {
                ForEach(TrackKey.allCases) { t in
                    let all = content.problems.filter { $0.resolvedTrack == t }
                    let solved = all.filter { progress.isSolved($0.slug) }.count
                    VStack(alignment: .leading, spacing: 4) {
                        LabeledContent(content.trackName(t), value: "\(solved) / \(all.count)")
                        ProgressView(value: Double(solved), total: Double(max(all.count, 1)))
                    }
                }
            }
            Section("By difficulty") {
                ForEach(Difficulty.allCases, id: \.self) { d in
                    let all = content.problems.filter { $0.difficulty == d }
                    LabeledContent(d.rawValue, value: "\(all.filter { progress.isSolved($0.slug) }.count) / \(all.count)")
                        .foregroundStyle(Theme.color(d))
                }
            }
            Section {
                Button("Reset progress", role: .destructive) { confirmReset = true }
            } footer: {
                Text("Progress is stored on this device. Running code downloads Python (Pyodide) the first time.")
            }
        }
        .navigationTitle("Profile")
        .confirmationDialog("Reset all progress, drafts and rubric ticks?", isPresented: $confirmReset, titleVisibility: .visible) {
            Button("Reset", role: .destructive) { progress.reset() }
        }
    }
}

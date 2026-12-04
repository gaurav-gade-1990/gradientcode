import SwiftUI

struct StatusIcon: View {
    let slug: String
    @Environment(ProgressStore.self) private var progress

    var body: some View {
        Group {
            if progress.isSolved(slug) {
                Image(systemName: "checkmark.circle.fill").foregroundStyle(Theme.green).accessibilityLabel("Solved")
            } else if progress.isAttempted(slug) {
                Image(systemName: "circle.lefthalf.filled").foregroundStyle(Theme.medium).accessibilityLabel("Attempted")
            } else {
                Image(systemName: "circle").foregroundStyle(.tertiary)
            }
        }
        .font(.subheadline)
    }
}

struct ProblemRow: View {
    let problem: ProblemSummary
    @Environment(ContentStore.self) private var content

    var body: some View {
        NavigationLink(value: Route.problem(problem.slug)) {
            HStack(spacing: 12) {
                StatusIcon(slug: problem.slug)
                VStack(alignment: .leading, spacing: 2) {
                    Text("\(problem.id). \(problem.title)").font(.body).lineLimit(2)
                    Text(content.categoryName(problem.category)).font(.caption).foregroundStyle(.secondary)
                }
                Spacer(minLength: 8)
                Text(problem.difficulty == .medium ? "Med." : problem.difficulty.rawValue)
                    .font(.caption.weight(.medium))
                    .foregroundStyle(Theme.color(problem.difficulty))
            }
        }
    }
}

struct ProblemListView: View {
    @Environment(ContentStore.self) private var content
    @Environment(ProgressStore.self) private var progress
    @State private var track: TrackKey = .applied
    @State private var difficulty: Difficulty?
    @State private var query = ""
    @State private var hideSolved = false

    private var filtered: [ProblemSummary] {
        content.problems.filter { p in
            p.resolvedTrack == track
                && (difficulty == nil || p.difficulty == difficulty)
                && (!hideSolved || !progress.isSolved(p.slug))
                && (query.isEmpty || p.title.localizedCaseInsensitiveContains(query) || p.tags.contains { $0.localizedCaseInsensitiveContains(query) })
        }
    }

    var body: some View {
        List {
            Section {
                Picker("Track", selection: $track) {
                    ForEach(TrackKey.allCases) { Text(shortName($0)).tag($0) }
                }
                .pickerStyle(.segmented)
                .listRowBackground(Color.clear)
                .listRowInsets(EdgeInsets())
            }
            Section {
                ForEach(filtered) { ProblemRow(problem: $0) }
            } header: {
                let solved = content.problems.filter { $0.resolvedTrack == track && progress.isSolved($0.slug) }.count
                let total = content.problems.filter { $0.resolvedTrack == track }.count
                Text("\(content.trackName(track)) · \(solved)/\(total) solved")
            }
        }
        .searchable(text: $query, prompt: "Search problems and tags")
        .navigationTitle("Problems")
        .toolbar {
            Menu {
                Picker("Difficulty", selection: $difficulty) {
                    Text("All difficulties").tag(Difficulty?.none)
                    ForEach(Difficulty.allCases, id: \.self) { Text($0.rawValue).tag(Difficulty?.some($0)) }
                }
                Toggle("Hide solved", isOn: $hideSolved)
            } label: {
                Image(systemName: difficulty == nil && !hideSolved ? "line.3.horizontal.decrease.circle" : "line.3.horizontal.decrease.circle.fill")
            }
            .accessibilityLabel("Filter")
        }
        .gcDestinations()
    }

    private func shortName(_ t: TrackKey) -> String {
        switch t {
        case .applied: "Applied"
        case .ml: "ML"
        case .design: "Design"
        case .leadership: "Leadership"
        }
    }
}

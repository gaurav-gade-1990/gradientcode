import SwiftUI

struct StudyPlansView: View {
    @Environment(ContentStore.self) private var content
    @Environment(ProgressStore.self) private var progress

    var body: some View {
        List(content.plans) { plan in
            let slugs = content.resolve(plan).flatMap { $0.problems.map(\.slug) }
            let solved = slugs.filter(progress.isSolved).count
            NavigationLink(value: Route.plan(plan.id)) {
                VStack(alignment: .leading, spacing: 6) {
                    Text(plan.title).font(.headline)
                    Text(plan.description).font(.subheadline).foregroundStyle(.secondary).lineLimit(3)
                    ProgressView(value: Double(solved), total: Double(max(slugs.count, 1)))
                    Text("\(solved) / \(slugs.count) done").font(.caption).foregroundStyle(.secondary)
                }
                .padding(.vertical, 4)
            }
        }
        .navigationTitle("Study Plans")
        .gcDestinations()
    }
}

struct StudyPlanDetailView: View {
    let planId: String
    @Environment(ContentStore.self) private var content

    var body: some View {
        if let plan = content.plans.first(where: { $0.id == planId }) {
            List {
                Section { Text(plan.description).font(.subheadline).foregroundStyle(.secondary) }
                ForEach(Array(content.resolve(plan).enumerated()), id: \.offset) { _, s in
                    Section(s.title) {
                        ForEach(s.problems) { ProblemRow(problem: $0) }
                    }
                }
            }
            .navigationTitle(plan.title)
            .navigationBarTitleDisplayMode(.inline)
        } else {
            ContentUnavailableView("Plan not found", systemImage: "map")
        }
    }
}

import SwiftUI

/// The day-by-day prep plan: today first, then any week. GradientCode items open in this app; Styx items open the
/// Styx app through its styx://open/<target> links.
struct DailyPlanView: View {
    @Environment(ContentStore.self) private var content
    @Environment(ProgressStore.self) private var progress
    @State private var week: Int?

    var body: some View {
        if let plan = content.dailyPlan {
            let today = Self.today(in: plan)
            let shown = week ?? today.week
            let all = plan.weeks.flatMap { $0.days.flatMap(\.items) }
            List {
                Section {
                    NavigationLink(value: Route.studyMethod) {
                        Label("How to study: the method and template", systemImage: "brain.head.profile")
                    }
                    VStack(alignment: .leading, spacing: 6) {
                        ProgressView(value: Double(all.filter(progress.isPlanDone).count), total: Double(max(all.count, 1)))
                        Text("\(all.filter(progress.isPlanDone).count) of \(all.count) items done").font(.caption).foregroundStyle(.secondary)
                    }
                }
                DaySection(day: today.day, header: today.header)
                Section {
                    Picker("Week", selection: Binding(get: { shown }, set: { week = $0 })) {
                        ForEach(plan.weeks) { Text("\($0.n)").tag($0.n) }
                    }
                    .pickerStyle(.segmented)
                    let w = plan.weeks[shown - 1]
                    VStack(alignment: .leading, spacing: 4) {
                        Text("Week \(w.n) · \(w.title)").font(.headline)
                        Text(w.dates).font(.caption).foregroundStyle(.secondary)
                        Text("Exit check: \(w.exit)").font(.subheadline)
                        Text("Job search: \(w.jobs)").font(.subheadline).foregroundStyle(.secondary)
                    }
                    .padding(.vertical, 2)
                }
                ForEach(plan.weeks[shown - 1].days) { DaySection(day: $0, header: $0.label) }
            }
            .navigationTitle("My Plan")
            .gcDestinations()
        } else {
            ContentUnavailableView("No plan bundled", systemImage: "calendar")
                .navigationTitle("My Plan")
        }
    }

    /// Today's day; before the plan starts, day 1; after it ends, the last day.
    static func today(in plan: DailyPlan) -> (week: Int, day: PlanDay, header: String) {
        let f = DateFormatter()
        f.calendar = Calendar(identifier: .gregorian)
        f.locale = Locale(identifier: "en_US_POSIX")
        f.dateFormat = "yyyy-MM-dd"
        let now = ProcessInfo.processInfo.environment["GC_TODAY"] ?? f.string(from: .now)
        let days = plan.weeks.flatMap { w in w.days.map { (w.n, $0) } }
        if now < plan.start, let first = days.first { return (first.0, first.1, "Starts \(first.1.label)") }
        if now > plan.end, let last = days.last { return (last.0, last.1, "Plan finished · \(last.1.label)") }
        let d = days.first { $0.1.date == now } ?? days[0]
        return (d.0, d.1, "Today · \(d.1.label)")
    }
}

private struct DaySection: View {
    let day: PlanDay
    let header: String
    @Environment(ProgressStore.self) private var progress

    var body: some View {
        Section {
            ForEach(day.items) { PlanItemRow(item: $0) }
        } header: {
            HStack {
                Text(header)
                Spacer()
                Text("\(day.items.filter(progress.isPlanDone).count)/\(day.items.count)")
            }
        }
    }
}

private struct PlanItemRow: View {
    let item: PlanItem
    @Environment(ProgressStore.self) private var progress
    @Environment(\.openURL) private var openURL
    @State private var styxMissing = false

    var body: some View {
        let done = progress.isPlanDone(item)
        HStack(alignment: .top, spacing: 12) {
            Button {
                progress.togglePlan(item)
            } label: {
                Image(systemName: done ? "checkmark.circle.fill" : "circle")
                    .font(.title3)
                    .foregroundStyle(done ? Theme.green : .secondary)
            }
            .buttonStyle(.borderless)
            .accessibilityLabel(done ? "Mark not done" : "Mark done")
            link
        }
        .alert("Styx isn't installed on this device", isPresented: $styxMissing) {
            Button("OK", role: .cancel) {}
        } message: {
            Text("Open \(item.styx ?? "the item") in Styx on the device where it is installed.")
        }
    }

    @ViewBuilder private var link: some View {
        if let gc = item.gc, let route = Self.route(gc) {
            NavigationLink(value: route) { label }
        } else if let gc = item.gc, let url = URL(string: "gradientcode://\(gc)") {
            Button { openURL(url) } label: { label }.buttonStyle(.plain)
        } else if let target = item.styx,
                  let enc = target.addingPercentEncoding(withAllowedCharacters: .urlPathAllowed),
                  let url = URL(string: "styx://open/\(enc)") {
            Button {
                openURL(url) { ok in if !ok { styxMissing = true } }
            } label: { label }.buttonStyle(.plain)
        } else {
            label
        }
    }

    private var label: some View {
        let done = progress.isPlanDone(item)
        return HStack(alignment: .top) {
            VStack(alignment: .leading, spacing: 2) {
                Text(item.block).font(.caption2.weight(.semibold)).foregroundStyle(.secondary).textCase(.uppercase)
                Text(item.text).strikethrough(done).foregroundStyle(done ? .secondary : .primary)
                if let meta = item.meta { Text(meta).font(.caption).foregroundStyle(.secondary) }
            }
            Spacer(minLength: 8)
            VStack(alignment: .trailing, spacing: 2) {
                if item.minutes > 0 { Text("\(item.minutes) min").font(.caption).foregroundStyle(.secondary) }
                if item.app == "styx" { Text("Styx ↗").font(.caption2.weight(.medium)).foregroundStyle(.blue) }
            }
        }
        .contentShape(Rectangle())
    }

    private static func route(_ gc: String) -> Route? {
        let parts = gc.split(separator: "/").map(String.init)
        guard parts.count == 2 else { return nil }
        switch parts[0] {
        case "problems": return .problem(parts[1])
        case "companies": return .company(parts[1])
        case "study-plans": return .plan(parts[1])
        default: return nil
        }
    }
}

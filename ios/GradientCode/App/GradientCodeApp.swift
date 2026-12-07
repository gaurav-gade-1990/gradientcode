import SwiftUI

@main
struct GradientCodeApp: App {
    @State private var content: ContentStore
    @State private var progress = ProgressStore()
    @State private var judge: JudgeEngine

    init() {
        let content = ContentStore()
        _content = State(initialValue: content)
        _judge = State(initialValue: JudgeEngine(content: content))
    }

    var body: some Scene {
        WindowGroup {
            RootView()
                .environment(content)
                .environment(progress)
                .environment(judge)
                .tint(Theme.accent)
        }
    }
}

struct RootView: View {
    enum TabKey: Hashable { case myPlan, problems, plans, companies, profile }

    @Environment(ContentStore.self) private var content
    @Environment(JudgeEngine.self) private var judge
    @State private var tab: TabKey = .myPlan
    @State private var paths: [TabKey: NavigationPath] = [:]

    private func path(_ key: TabKey) -> Binding<NavigationPath> {
        Binding { paths[key] ?? NavigationPath() } set: { paths[key] = $0 }
    }

    var body: some View {
        Group {
            if let error = content.loadError {
                ContentUnavailableView("Content missing", systemImage: "exclamationmark.triangle", description: Text(error))
            } else {
                TabView(selection: $tab) {
                    Tab("My Plan", systemImage: "calendar", value: .myPlan) { NavigationStack(path: path(.myPlan)) { DailyPlanView() } }
                    Tab("Problems", systemImage: "list.bullet.rectangle", value: .problems) { NavigationStack(path: path(.problems)) { ProblemListView() } }
                    Tab("Study Plans", systemImage: "map", value: .plans) { NavigationStack(path: path(.plans)) { StudyPlansView() } }
                    Tab("Companies", systemImage: "building.2", value: .companies) { NavigationStack(path: path(.companies)) { CompaniesView() } }
                    Tab("Profile", systemImage: "person.crop.circle", value: .profile) { NavigationStack(path: path(.profile)) { ProfileView() } }
                }
            }
        }
        .background(alignment: .topLeading) { JudgeHost(engine: judge).frame(width: 1, height: 1).allowsHitTesting(false) }
        .onOpenURL(perform: open)
        #if DEBUG
        // Screenshots and debugging: GC_OPEN=gradientcode://... opens a screen at launch.
        .task { if let s = ProcessInfo.processInfo.environment["GC_OPEN"], let url = URL(string: s) { open(url) } }
        #endif
    }

    /// gradientcode://plan, gradientcode://plan/method, gradientcode://problems/<slug>, gradientcode://study-plans/<id>, gradientcode://companies/<id>
    /// (the site's paths, so https://gradient.appres.ai/... links translate one to one).
    private func open(_ url: URL) {
        let parts = ([url.host()].compactMap { $0 } + url.pathComponents).filter { $0 != "/" }
        guard let kind = parts.first else { return }
        let id = parts.dropFirst().first
        let target: (TabKey, Route?)? = switch kind {
        case "problems": (.problems, id.map(Route.problem))
        case "study-plans": (.plans, id.map(Route.plan))
        case "companies": (.companies, id.map(Route.company))
        case "profile": (.profile, nil)
        case "plan": (.myPlan, id == "method" ? .studyMethod : nil)
        default: nil
        }
        guard let (key, route) = target else { return }
        tab = key
        var p = NavigationPath()
        if let route { p.append(route) }
        paths[key] = p
    }
}

enum Theme {
    static let accent = Color(red: 1.0, green: 0.631, blue: 0.086) // #ffa116, the site's accent
    static let easy = Color(red: 0.0, green: 0.722, blue: 0.639)
    static let medium = Color(red: 1.0, green: 0.722, blue: 0.0)
    static let hard = Color(red: 1.0, green: 0.216, blue: 0.373)
    static let green = Color(red: 0.173, green: 0.733, blue: 0.365)

    static func color(_ d: Difficulty) -> Color {
        switch d {
        case .easy: easy
        case .medium: medium
        case .hard: hard
        }
    }
}

/// Navigation targets shared by every tab.
enum Route: Hashable {
    case problem(String)
    case plan(String)
    case company(String)
    case studyMethod
}

extension View {
    func gcDestinations() -> some View {
        navigationDestination(for: Route.self) { route in
            switch route {
            case .problem(let slug): ProblemDetailView(slug: slug)
            case .plan(let id): StudyPlanDetailView(planId: id)
            case .company(let id): CompanyDetailView(companyId: id)
            case .studyMethod: StudyMethodView()
            }
        }
    }
}

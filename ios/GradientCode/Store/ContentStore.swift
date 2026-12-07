import Foundation
import Observation

/// Reads the bundled content (GradientCode/Content, built by `pnpm ios-content`).
@Observable
final class ContentStore {
    let directory: URL
    private(set) var index: ProblemIndex?
    private(set) var companies: CompanyIndex?
    private(set) var loadError: String?

    /// The first code block after the "blank template" heading, with HTML entities and tags removed.
    static func template(fromHTML html: String) -> String? {
        guard let head = html.range(of: "The blank template"),
              let start = html.range(of: "<code", range: head.upperBound..<html.endIndex),
              let open = html.range(of: ">", range: start.upperBound..<html.endIndex),
              let end = html.range(of: "</code>", range: open.upperBound..<html.endIndex) else { return nil }
        var s = String(html[open.upperBound..<end.lowerBound])
        s = s.replacingOccurrences(of: "<[^>]+>", with: "", options: .regularExpression)
        for (e, c) in [("&lt;", "<"), ("&gt;", ">"), ("&quot;", "\""), ("&#x27;", "'"), ("&#39;", "'"), ("&amp;", "&")] {
            s = s.replacingOccurrences(of: e, with: c)
        }
        return s
    }
    /// The day-by-day prep plan; nil when the bundle has none.
    private(set) var dailyPlan: DailyPlan?
    /// The study method guide as HTML, and its blank template as plain text.
    private(set) var studyMethodHTML: String?
    private(set) var studyMethodTemplate: String?
    private var docCache: [String: ProblemDoc] = [:]

    init(directory: URL? = Bundle.main.url(forResource: "Content", withExtension: nil)) {
        self.directory = directory ?? Bundle.main.bundleURL.appending(path: "Content")
        do {
            index = try Self.decode(ProblemIndex.self, at: self.directory.appending(path: "index.json"))
            companies = try Self.decode(CompanyIndex.self, at: self.directory.appending(path: "companies.json"))
            dailyPlan = try? Self.decode(DailyPlan.self, at: self.directory.appending(path: "daily-plan.json"))
            studyMethodHTML = try? String(contentsOf: self.directory.appending(path: "study-method.html"), encoding: .utf8)
            studyMethodTemplate = studyMethodHTML.flatMap { Self.template(fromHTML: $0) }
        } catch {
            loadError = "Could not read the bundled content: \(error.localizedDescription)"
        }
    }

    static func decode<T: Decodable>(_ type: T.Type, at url: URL) throws -> T {
        try JSONDecoder().decode(type, from: Data(contentsOf: url))
    }

    var problems: [ProblemSummary] { index?.problems.sorted { $0.id < $1.id } ?? [] }
    var plans: [StudyPlan] { index?.plans ?? [] }

    func summary(_ slug: String) -> ProblemSummary? { index?.problems.first { $0.slug == slug } }

    func categoryName(_ key: String) -> String { index?.categories.first { $0.key == key }?.name ?? key }

    func trackName(_ key: TrackKey) -> String { index?.tracks.first { $0.key == key }?.name ?? key.rawValue }

    /// Plan sections with unbuilt slugs dropped, like the site's resolvePlan.
    func resolve(_ plan: StudyPlan) -> [(title: String, problems: [ProblemSummary])] {
        plan.sections
            .map { (title: $0.title, problems: $0.slugs.compactMap(summary)) }
            .filter { !$0.problems.isEmpty }
    }

    func doc(_ slug: String) throws -> ProblemDoc {
        if let d = docCache[slug] { return d }
        let d = try Self.decode(ProblemDoc.self, at: rawURL(slug))
        docCache[slug] = d
        return d
    }

    /// The problem file as the judge expects it: the site sends the whole problem JSON to the worker.
    func rawJSON(_ slug: String) throws -> String {
        try String(contentsOf: rawURL(slug), encoding: .utf8)
    }

    private func rawURL(_ slug: String) -> URL { directory.appending(path: "problems/\(slug).json") }

    func text(_ name: String) -> String { (try? String(contentsOf: directory.appending(path: name), encoding: .utf8)) ?? "" }
}

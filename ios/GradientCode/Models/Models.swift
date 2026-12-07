import Foundation

// The same shapes the site reads: web/src/lib/types.ts. Content comes from web/ios-content/prerender.tsx.

enum Difficulty: String, Codable, CaseIterable {
    case easy = "Easy", medium = "Medium", hard = "Hard"
}

enum TrackKey: String, Codable, CaseIterable, Identifiable {
    case applied, ml, design, leadership
    var id: String { rawValue }
}

struct Track: Codable, Hashable {
    let key: TrackKey
    let name: String
}

struct Category: Codable, Hashable {
    let key: String
    let name: String
    let track: TrackKey?
}

struct ProblemSummary: Codable, Hashable, Identifiable {
    let id: Int
    let slug: String
    let title: String
    let difficulty: Difficulty
    let category: String
    let tags: [String]
    let track: TrackKey?
    let type: String?

    /// Design problems and leadership cases are self-scored against a rubric; the rest are judged code.
    var isDesign: Bool { type == "design" || resolvedTrack == .design || resolvedTrack == .leadership }

    /// The id ranges 1-99, 101-199, 201-299 and 301-399 when an entry has no track (the site's fallback).
    var resolvedTrack: TrackKey {
        if let track { return track }
        return id >= 300 ? .leadership : id >= 200 ? .design : id > 100 ? .applied : .ml
    }
}

struct PlanSection: Codable, Hashable {
    let title: String
    let slugs: [String]
}

struct StudyPlan: Codable, Hashable, Identifiable {
    let id: String
    let title: String
    let description: String
    let sections: [PlanSection]
}

struct ProblemIndex: Codable {
    let tracks: [Track]
    let categories: [Category]
    let problems: [ProblemSummary]
    let plans: [StudyPlan]
}

// MARK: - One problem

struct ProblemMeta: Codable, Hashable {
    let id: Int
    let slug: String
    let title: String
    let difficulty: Difficulty
    let category: String
    let tags: [String]
    let type: String?
    let signature: String?
    let hints: [String]?
    let related: [String]?
    let time_limit_ms: Int?
    let time_minutes: Int?
}

struct CaseInfo: Codable, Hashable {
    let name: String
    let hidden: Bool
    let explanation: String?
}

struct RubricSection: Codable, Hashable, Identifiable {
    let n: Int
    let pillar: String?
    let title: String
    let prompt: String
    let criteria: [String]
    var id: Int { n }
}

struct Rubric: Codable, Hashable {
    let sections: [RubricSection]
}

/// Markdown rendered to HTML by the site's own Markdown component, at content-build time.
struct RenderedHTML: Codable, Hashable {
    let description: String?
    let editorial: String?
    let walkthrough: String?
    let solution: String?
}

struct ProblemDoc: Codable {
    let meta: ProblemMeta
    let description: String
    let editorial: String?
    let walkthrough: String?
    let starter: String?
    let cases: [CaseInfo]?
    let rubric: Rubric?
    let solution: String?
    let html: RenderedHTML

    var isDesign: Bool { meta.type == "design" || rubric != nil }
    var visibleCases: Int { cases?.filter { !$0.hidden }.count ?? 0 }
}

// MARK: - Judge

struct CaseResult: Codable, Hashable {
    let name: String
    let hidden: Bool
    let status: String
    let input: String
    let output: String?
    let expected: String?
    let message: String?
    let error: String?
    let stdout: String?
    let ms: Double?
}

struct JudgeResult: Codable, Hashable {
    let status: String
    let passed: Int
    let total: Int
    let runtime_ms: Double
    let cases: [CaseResult]
    var internalError: String?

    var accepted: Bool { status == "Accepted" }

    static func failure(_ message: String) -> JudgeResult {
        JudgeResult(status: "Runtime Error", passed: 0, total: 0, runtime_ms: 0, cases: [], internalError: message)
    }
}

// MARK: - Companies

enum GreenCardEdge: String, Codable {
    case strong, some, none

    var label: String {
        switch self {
        case .strong: "Green card: strong edge"
        case .some: "Green card: some edge"
        case .none: "Green card: no edge"
        }
    }
}

struct CompanyRole: Codable, Hashable {
    let title: String
    let location: String
    let pay: String
    let status: String
}

struct CompanyQuestion: Codable, Hashable {
    let round: String
    let text: String
    let topics: [String]
    let sourceUrl: String
    let sourceLabel: String
    let frequency: String
    /// false = seen only in a search preview of a page that could not be opened.
    let verified: Bool
    /// GradientCode problem slugs to practise with.
    let gc: [String]
    /// Styx modules, chapters or design-problem sets to study.
    let styx: [String]
}

struct Company: Codable, Hashable, Identifiable {
    let id: String
    let name: String
    let tier: Int
    let austin: String
    let gc: GreenCardEdge
    let gcNote: String
    let comp: String
    let roles: [CompanyRole]
    let loop: [String]
    let emphasis: [String]
    let fit: String
    let questions: [CompanyQuestion]
    let roundCounts: [String: Int]
    let topProblems: [String]
}

struct CompanyIndex: Codable {
    let version: Int
    let asOf: String
    let rounds: [String]
    let companies: [Company]
}

// MARK: - Daily plan (problems/daily-plan.json)

struct PlanItem: Codable, Hashable, Identifiable {
    let id: String
    let block: String
    let minutes: Int
    let app: String
    let text: String
    let meta: String?
    /// GradientCode path: problems/<slug>, companies/<id>, profile.
    let gc: String?
    /// Styx app target: module:m32, family:M01, framework:dp01, unified:UF01, jobs:ai.
    let styx: String?
    let styxWeb: String?
}

struct PlanDay: Codable, Hashable, Identifiable {
    let date: String
    let dow: String
    let kind: String
    let label: String
    let items: [PlanItem]
    var id: String { date }
}

struct PlanWeek: Codable, Hashable, Identifiable {
    let n: Int
    let title: String
    let dates: String
    let exit: String
    let jobs: String
    let days: [PlanDay]
    var id: Int { n }
}

struct DailyPlan: Codable {
    let id: String
    let title: String
    let start: String
    let end: String
    let doc: String
    let weeks: [PlanWeek]
}

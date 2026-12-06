import Foundation
import Observation

/// Solved and attempted problems, code drafts and rubric ticks, kept in UserDefaults on this device
/// (the site keeps the same things in the browser's localStorage).
@Observable
final class ProgressStore {
    private let defaults: UserDefaults
    private(set) var solved: [String: Double]
    private(set) var attempted: [String: Double]
    /// Daily-plan items ticked by hand.
    private(set) var planDone: [String: Double]

    init(defaults: UserDefaults = .standard) {
        self.defaults = defaults
        solved = defaults.dictionary(forKey: "gc.solved") as? [String: Double] ?? [:]
        attempted = defaults.dictionary(forKey: "gc.attempted") as? [String: Double] ?? [:]
        planDone = defaults.dictionary(forKey: "gc.plan.done") as? [String: Double] ?? [:]
        #if DEBUG
        // UI tests seed code drafts as JSON {slug: code} in GC_SEED_DRAFTS.
        if let json = ProcessInfo.processInfo.environment["GC_SEED_DRAFTS"]?.data(using: .utf8),
           let drafts = try? JSONDecoder().decode([String: String].self, from: json) {
            for (slug, code) in drafts { setDraft(slug, code) }
        }
        #endif
    }

    func isSolved(_ slug: String) -> Bool { solved[slug] != nil }
    func isAttempted(_ slug: String) -> Bool { attempted[slug] != nil && solved[slug] == nil }

    func markSolved(_ slug: String) {
        solved[slug] = Date().timeIntervalSince1970
        defaults.set(solved, forKey: "gc.solved")
    }

    func markAttempted(_ slug: String) {
        guard attempted[slug] == nil else { return }
        attempted[slug] = Date().timeIntervalSince1970
        defaults.set(attempted, forKey: "gc.attempted")
    }

    /// A plan item is done when ticked, or, for a problem item, when the problem is solved.
    func isPlanDone(_ item: PlanItem) -> Bool {
        if planDone[item.id] != nil { return true }
        if let gc = item.gc, gc.hasPrefix("problems/") { return isSolved(String(gc.dropFirst("problems/".count))) }
        return false
    }

    func togglePlan(_ item: PlanItem) {
        if planDone[item.id] != nil { planDone[item.id] = nil } else { planDone[item.id] = Date().timeIntervalSince1970 }
        defaults.set(planDone, forKey: "gc.plan.done")
    }

    func draft(_ slug: String) -> String? { defaults.string(forKey: "gc.draft.\(slug)") }
    func setDraft(_ slug: String, _ code: String) { defaults.set(code, forKey: "gc.draft.\(slug)") }
    func clearDraft(_ slug: String) { defaults.removeObject(forKey: "gc.draft.\(slug)") }

    /// Rubric criteria ticked on a design problem, as "section.criterion" keys.
    func ticks(_ slug: String) -> Set<String> { Set(defaults.stringArray(forKey: "gc.ticks.\(slug)") ?? []) }
    func setTicks(_ slug: String, _ ticks: Set<String>) { defaults.set(Array(ticks).sorted(), forKey: "gc.ticks.\(slug)") }

    func reset() {
        for key in defaults.dictionaryRepresentation().keys where key.hasPrefix("gc.") { defaults.removeObject(forKey: key) }
        solved = [:]
        attempted = [:]
        planDone = [:]
    }
}

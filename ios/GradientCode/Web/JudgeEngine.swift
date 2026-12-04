import Foundation
import Observation
import SwiftUI
import WebKit

/// Runs and submits code with the site's own judge: web/public/pyodide-worker.js and harness.py, in a hidden web view.
/// Like web/src/lib/judge.ts it owns the wall-clock budget: a call that runs past max(8 s, cases × time limit)
/// stops the worker, reports Time Limit Exceeded, and warms up a fresh one.
@MainActor
@Observable
final class JudgeEngine: NSObject, WKScriptMessageHandler {
    enum State: Equatable { case idle, loading, ready, failed(String) }

    private(set) var state: State = .idle
    let webView: WKWebView
    private let content: ContentStore
    private var pageLoaded = false
    private var readyWaiters: [CheckedContinuation<Bool, Never>] = []
    private var pending: [Int: CheckedContinuation<JudgeResult, Never>] = [:]
    private var nextId = 1
    private static let minBudgetMs = 8000

    init(content: ContentStore) {
        self.content = content
        let config = WKWebViewConfiguration()
        webView = WKWebView(frame: CGRect(x: 0, y: 0, width: 1, height: 1), configuration: config)
        super.init()
        config.userContentController.add(self, name: "gc")
    }

    private static let page = """
    <!doctype html><html><head><meta charset="utf-8"></head><body><script>
    let worker = null;
    const post = (m) => window.webkit.messageHandlers.gc.postMessage(m);
    const blobURL = (text, type) => URL.createObjectURL(new Blob([text], { type }));
    function start(workerSrc, harness, runtime) {
      if (worker) worker.terminate();
      worker = new Worker(blobURL(workerSrc, "text/javascript"));
      worker.onmessage = (e) => post(e.data);
      worker.onerror = (e) => post({ type: "error", error: e.message || "the Python worker failed to start" });
      worker.postMessage({ type: "init", harnessUrl: blobURL(harness, "text/plain"), runtimeUrl: blobURL(runtime, "text/plain") });
    }
    function judge(id, problem, code, mode, custom) { worker.postMessage({ type: "judge", id, problem, code, mode, custom }); }
    function stop() { if (worker) { worker.terminate(); worker = null; } }
    post({ type: "page" });
    </script></body></html>
    """

    /// Start loading Pyodide and NumPy (idempotent). Needs a network connection the first time.
    func warmUp() {
        guard state == .idle || isFailed else { return }
        state = .loading
        if pageLoaded {
            startWorker()
        } else {
            // An https base gives the page an origin the jsDelivr CDN serves; nothing is fetched from it.
            webView.loadHTMLString(Self.page, baseURL: URL(string: "https://gradient.appres.ai/"))
        }
    }

    private var isFailed: Bool { if case .failed = state { return true } else { return false } }

    private func startWorker() {
        let args: [String: Any] = [
            "workerSrc": content.text("pyodide-worker.js"),
            "harness": content.text("harness.py"),
            "runtime": content.text("gc_runtime.py"),
        ]
        webView.callAsyncJavaScript("start(workerSrc, harness, runtime)", arguments: args, in: nil, in: .page) { _ in }
    }

    private func awaitReady() async -> Bool {
        if state == .ready { return true }
        warmUp()
        if state == .ready { return true }
        return await withCheckedContinuation { readyWaiters.append($0) }
    }

    func judge(slug: String, code: String, submit: Bool, caseCount: Int, timeLimitMs: Int?) async -> JudgeResult {
        guard await awaitReady() else {
            if case .failed(let msg) = state { return .failure(msg) }
            return .failure("Python is not available")
        }
        let problem: String
        do { problem = try content.rawJSON(slug) } catch { return .failure("Could not read problem \(slug)") }
        let id = nextId
        nextId += 1
        let budget = max(Self.minBudgetMs, caseCount * (timeLimitMs ?? 5000))
        let args: [String: Any] = ["id": id, "problem": problem, "code": code, "mode": submit ? "submit" : "run", "custom": "[]"]
        webView.callAsyncJavaScript("judge(id, problem, code, mode, custom)", arguments: args, in: nil, in: .page) { _ in }
        let timeout = Task { [weak self] in
            try? await Task.sleep(for: .milliseconds(budget))
            guard !Task.isCancelled else { return }
            self?.timedOut(id: id, total: caseCount, budget: budget)
        }
        let result = await withCheckedContinuation { pending[id] = $0 }
        timeout.cancel()
        return result
    }

    private func timedOut(id: Int, total: Int, budget: Int) {
        guard let c = pending.removeValue(forKey: id) else { return }
        c.resume(returning: JudgeResult(status: "Time Limit Exceeded", passed: 0, total: total, runtime_ms: Double(budget), cases: []))
        restart()
    }

    /// Kill a stuck interpreter and warm up a new one for the next call.
    private func restart() {
        webView.evaluateJavaScript("stop()")
        for (_, c) in pending { c.resume(returning: .failure("the Python worker stopped")) }
        pending.removeAll()
        state = .idle
        warmUp()
    }

    nonisolated func userContentController(_ controller: WKUserContentController, didReceive message: WKScriptMessage) {
        guard let body = message.body as? [String: Any], let type = body["type"] as? String else { return }
        let error = body["error"] as? String
        let id = body["id"] as? Int
        let resultData = (body["result"]).flatMap { try? JSONSerialization.data(withJSONObject: $0) }
        MainActor.assumeIsolated {
            self.handle(type: type, id: id, error: error, resultData: resultData)
        }
    }

    private func handle(type: String, id: Int?, error: String?, resultData: Data?) {
        switch type {
        case "page":
            pageLoaded = true
            startWorker()
        case "ready":
            state = .ready
            readyWaiters.forEach { $0.resume(returning: true) }
            readyWaiters.removeAll()
        case "error":
            state = .failed(error ?? "Python failed to load")
            readyWaiters.forEach { $0.resume(returning: false) }
            readyWaiters.removeAll()
        case "result":
            guard let id, let c = pending.removeValue(forKey: id) else { return }
            if let error { c.resume(returning: .failure(error)); return }
            if let resultData, let r = try? JSONDecoder().decode(JudgeResult.self, from: resultData) {
                c.resume(returning: r)
            } else {
                c.resume(returning: .failure("Unreadable judge result"))
            }
        default:
            break
        }
    }
}

/// Keeps the judge's web view in the window so WebKit runs its worker at full speed. It is 1×1 and invisible.
struct JudgeHost: UIViewRepresentable {
    let engine: JudgeEngine
    func makeUIView(context: Context) -> WKWebView {
        engine.webView.alpha = 0.01
        engine.webView.isUserInteractionEnabled = false
        return engine.webView
    }
    func updateUIView(_ view: WKWebView, context: Context) {}
}

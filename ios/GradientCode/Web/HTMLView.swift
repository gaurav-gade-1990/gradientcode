import SwiftUI
import UniformTypeIdentifiers
import WebKit

/// Serves the bundled Content folder at gccontent://c/ so pages can load the site's stylesheet and KaTeX fonts.
final class ContentSchemeHandler: NSObject, WKURLSchemeHandler {
    static let scheme = "gccontent"
    static let base = URL(string: "\(scheme)://c/")!
    let root: URL

    init(root: URL) { self.root = root }

    func webView(_ webView: WKWebView, start task: WKURLSchemeTask) {
        guard let url = task.request.url else { return }
        let rel = url.path.trimmingCharacters(in: CharacterSet(charactersIn: "/"))
        let file = root.appending(path: rel).standardizedFileURL
        guard file.path.hasPrefix(root.standardizedFileURL.path), let data = try? Data(contentsOf: file) else {
            task.didFailWithError(URLError(.fileDoesNotExist))
            return
        }
        let mime = UTType(filenameExtension: file.pathExtension)?.preferredMIMEType ?? "application/octet-stream"
        task.didReceive(URLResponse(url: url, mimeType: mime, expectedContentLength: data.count, textEncodingName: nil))
        task.didReceive(data)
        task.didFinish()
    }

    func webView(_ webView: WKWebView, stop task: WKURLSchemeTask) {}
}

/// Rendered problem text (description, editorial, walkthrough, model answer) styled like the site.
struct HTMLView: UIViewRepresentable {
    let html: String
    let root: URL

    func makeCoordinator() -> Coordinator { Coordinator() }

    func makeUIView(context: Context) -> WKWebView {
        let config = WKWebViewConfiguration()
        config.setURLSchemeHandler(ContentSchemeHandler(root: root), forURLScheme: ContentSchemeHandler.scheme)
        config.dataDetectorTypes = []
        let view = WKWebView(frame: .zero, configuration: config)
        view.isOpaque = false
        view.backgroundColor = .clear
        view.scrollView.backgroundColor = .clear
        view.navigationDelegate = context.coordinator
        return view
    }

    func updateUIView(_ view: WKWebView, context: Context) {
        guard context.coordinator.loaded != html else { return }
        context.coordinator.loaded = html
        let page = """
        <!doctype html><html><head><meta charset="utf-8">
        <meta name="viewport" content="width=device-width, initial-scale=1">
        <link rel="stylesheet" href="katex/katex.min.css"><link rel="stylesheet" href="content.css">
        </head><body>\(html)</body></html>
        """
        view.loadHTMLString(page, baseURL: ContentSchemeHandler.base)
    }

    final class Coordinator: NSObject, WKNavigationDelegate {
        var loaded: String?

        /// Links in problem text open in Safari instead of replacing the page.
        func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction) async -> WKNavigationActionPolicy {
            guard action.navigationType == .linkActivated, let url = action.request.url else { return .allow }
            if url.scheme == "http" || url.scheme == "https" {
                await UIApplication.shared.open(url)
            } else if url.path.hasPrefix("/problems/"), let app = URL(string: "gradientcode:/" + url.path) {
                // A site-relative problem link (in the study guide) opens that problem in this app.
                await UIApplication.shared.open(app)
            }
            return .cancel
        }
    }
}

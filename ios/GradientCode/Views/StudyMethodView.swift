import SwiftUI
import UIKit

/// How to study: the seven-step method, the blank template and a worked example, prerendered from
/// problems/study-method.md.
struct StudyMethodView: View {
    @Environment(ContentStore.self) private var content
    @State private var copied = false

    var body: some View {
        Group {
            if let html = content.studyMethodHTML {
                HTMLView(html: html, root: content.directory)
            } else {
                ContentUnavailableView("Guide missing", systemImage: "book")
            }
        }
        .navigationTitle("How to study")
        .navigationBarTitleDisplayMode(.inline)
        .toolbar {
            Button(copied ? "Copied" : "Copy template", systemImage: copied ? "checkmark" : "doc.on.doc") {
                UIPasteboard.general.string = content.studyMethodTemplate
                copied = true
                Task { try? await Task.sleep(for: .seconds(2)); copied = false }
            }
            .labelStyle(.titleAndIcon)
            .disabled(content.studyMethodTemplate == nil)
        }
    }
}

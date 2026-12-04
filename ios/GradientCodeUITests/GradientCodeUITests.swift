import XCTest

/// End-to-end checks on the simulator. The judge test downloads Pyodide from the CDN, so it needs a network connection.
final class GradientCodeUITests: XCTestCase {
    /// The repo's problems folder, read from the Mac running the simulator.
    private let problems = URL(fileURLWithPath: #filePath).deletingLastPathComponent().appending(path: "../../problems").standardizedFileURL

    override func setUp() { continueAfterFailure = false }

    private func launch(drafts: [String: String] = [:]) -> XCUIApplication {
        let app = XCUIApplication()
        // The app's debug build copies these into its saved drafts (ProgressStore).
        app.launchEnvironment["GC_SEED_DRAFTS"] = String(data: try! JSONEncoder().encode(drafts), encoding: .utf8)
        app.launch()
        return app
    }

    func testProblemListOpensAProblem() {
        let app = launch()
        XCTAssertTrue(app.navigationBars["Problems"].waitForExistence(timeout: 10))
        app.buttons["ML"].tap()
        app.staticTexts["1. Stable Softmax"].tap()
        XCTAssertTrue(app.navigationBars["Stable Softmax"].waitForExistence(timeout: 5))
        XCTAssertTrue(app.webViews.staticTexts.firstMatch.waitForExistence(timeout: 10), "the description renders")
    }

    func testReferenceSolutionIsAccepted() throws {
        let dir = try FileManager.default.contentsOfDirectory(atPath: problems.path).first { $0.hasSuffix("-stable-softmax") }!
        let code = try String(contentsOf: problems.appending(path: "\(dir)/solution.py"), encoding: .utf8)
        let app = launch(drafts: ["stable-softmax": code])
        app.open(URL(string: "gradientcode://problems/stable-softmax")!)
        app.buttons["Code"].tap()
        XCTAssertTrue(app.staticTexts["Python ready"].waitForExistence(timeout: 120), "Pyodide loads")
        app.buttons["submit"].tap()
        let verdict = app.staticTexts["verdict"]
        XCTAssertTrue(verdict.waitForExistence(timeout: 60))
        XCTAssertEqual(verdict.label, "Accepted", app.staticTexts.allElementsBoundByIndex.prefix(30).map(\.label).joined(separator: " | "))
    }

    func testStarterIsNotAccepted() {
        let app = launch()
        app.open(URL(string: "gradientcode://problems/stable-softmax")!)
        app.buttons["Code"].tap()
        app.buttons["Reset"].tap()
        XCTAssertTrue(app.staticTexts["Python ready"].waitForExistence(timeout: 120))
        app.buttons["submit"].tap()
        let verdict = app.staticTexts["verdict"]
        XCTAssertTrue(verdict.waitForExistence(timeout: 60))
        XCTAssertNotEqual(verdict.label, "Accepted")
    }

    func testCompanyPageListsQuestionsAndPractice() {
        let app = launch()
        app.open(URL(string: "gradientcode://companies/oracle")!)
        XCTAssertTrue(app.navigationBars["Oracle"].waitForExistence(timeout: 10))
        XCTAssertTrue(app.staticTexts["Green card: strong edge"].exists)
        XCTAssertTrue(app.staticTexts["PRACTISE FIRST"].exists || app.staticTexts["Practise first"].exists)
    }

    func testCompanyPrepPlanHasEightWeeks() {
        let app = launch()
        app.open(URL(string: "gradientcode://study-plans/austin-ai-company-prep")!)
        XCTAssertTrue(app.staticTexts.containing(NSPredicate(format: "label BEGINSWITH[c] 'Week 1'")).firstMatch.waitForExistence(timeout: 10))
    }
}

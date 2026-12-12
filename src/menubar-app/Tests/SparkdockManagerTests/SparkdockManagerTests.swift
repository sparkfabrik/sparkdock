import XCTest
import AppKit
import Foundation
import Network
@testable import SparkdockManager

final class SparkdockManagerTests: XCTestCase {

    func testClaudeUsageRefreshOnFirstMenuOpen() {
        XCTAssertTrue(ClaudeUsageRefreshPolicy.shouldRefresh(lastCheckedAt: nil))
    }

    func testClaudeUsageRefreshThrottledInsideCacheWindow() {
        let now = Date()
        let lastChecked = now.addingTimeInterval(-(ClaudeUsageRefreshPolicy.minimumInterval - 1))
        XCTAssertFalse(ClaudeUsageRefreshPolicy.shouldRefresh(lastCheckedAt: lastChecked, now: now))
    }

    func testClaudeUsageRefreshAfterCacheWindow() {
        let now = Date()
        let lastChecked = now.addingTimeInterval(-ClaudeUsageRefreshPolicy.minimumInterval)
        XCTAssertTrue(ClaudeUsageRefreshPolicy.shouldRefresh(lastCheckedAt: lastChecked, now: now))
    }

    func testNetworkFirstPathOnlyRecordsBaseline() {
        let current = NetworkFingerprint(isSatisfied: true, interfaceTypes: [.wifi])
        XCTAssertFalse(NetworkChangePolicy.shouldCheck(previous: nil, current: current))
    }

    func testNetworkRepeatedPathDoesNotCheck() {
        let path = NetworkFingerprint(isSatisfied: true, interfaceTypes: [.wifi])
        XCTAssertFalse(NetworkChangePolicy.shouldCheck(previous: path, current: path))
    }

    func testNetworkTunnelChurnDoesNotCheck() {
        let previous = NetworkFingerprint(isSatisfied: true, interfaceTypes: [.wifi])
        let current = NetworkFingerprint(isSatisfied: true, interfaceTypes: [.wifi, .other, .loopback])
        XCTAssertFalse(NetworkChangePolicy.shouldCheck(previous: previous, current: current))
    }

    func testNetworkReconnectChecks() {
        let previous = NetworkFingerprint(isSatisfied: false, interfaceTypes: [])
        let current = NetworkFingerprint(isSatisfied: true, interfaceTypes: [.wifi])
        XCTAssertTrue(NetworkChangePolicy.shouldCheck(previous: previous, current: current))
    }

    func testNetworkInterfaceSwitchChecks() {
        let previous = NetworkFingerprint(isSatisfied: true, interfaceTypes: [.wifi])
        let current = NetworkFingerprint(isSatisfied: true, interfaceTypes: [.wiredEthernet])
        XCTAssertTrue(NetworkChangePolicy.shouldCheck(previous: previous, current: current))
    }

    func testNetworkDisconnectDoesNotCheck() {
        let previous = NetworkFingerprint(isSatisfied: true, interfaceTypes: [.wifi])
        let current = NetworkFingerprint(isSatisfied: false, interfaceTypes: [])
        XCTAssertFalse(NetworkChangePolicy.shouldCheck(previous: previous, current: current))
    }

    func testPackageStructure() {
        XCTAssertTrue(true, "Package structure test passed")
    }

    /// The installed binary is a bare file with no resource bundle next to it, so
    /// both resources must come from the executable itself and decode cleanly.
    func testEmbeddedResourcesDecode() throws {
        let menu = try JSONSerialization.jsonObject(with: EmbeddedResources.menuConfigData) as? [String: Any]
        let sections = (menu?["menu"] as? [String: Any])?["sections"] as? [[String: Any]]
        XCTAssertFalse(sections?.isEmpty ?? true, "embedded menu.json should declare at least one section")

        XCTAssertNotNil(NSImage(data: EmbeddedResources.logoData), "embedded sparkfabrik-logo.png should decode as an image")
    }

    func testApplicationBundleResourcesAreAuthoritative() throws {
        let directory = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        let app = directory.appendingPathComponent("Fixture.app")
        let resources = app.appendingPathComponent("Contents/Resources")
        try FileManager.default.createDirectory(at: resources, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: directory) }
        let plist: [String: Any] = ["CFBundleIdentifier": "com.sparkfabrik.sparkdock.resource-test", "CFBundlePackageType": "APPL"]
        let info = try PropertyListSerialization.data(fromPropertyList: plist, format: .xml, options: 0)
        try info.write(to: app.appendingPathComponent("Contents/Info.plist"))
        let expected = Data("bundle-specific menu".utf8)
        try expected.write(to: resources.appendingPathComponent("menu.json"))
        let bundle = try XCTUnwrap(Bundle(url: app))

        XCTAssertEqual(try AppResources.data(named: "menu", extension: "json", in: bundle), expected)
        XCTAssertThrowsError(try AppResources.data(named: "sparkfabrik-logo", extension: "png", in: bundle))
    }

    func testUnknownApplicationIdentifierHasNoOtherInstances() {
        XCTAssertTrue(AppInstance.otherInstances(bundleIdentifier: "com.sparkfabrik.sparkdock.test.\(UUID().uuidString)").isEmpty)
    }

    func testResourcesExist() {
        let currentDir = FileManager.default.currentDirectoryPath
        let logoPath = "\(currentDir)/Sources/SparkdockManager/Resources/sparkfabrik-logo.png"
        let fileExists = FileManager.default.fileExists(atPath: logoPath)
        XCTAssertTrue(fileExists, "SparkFabrik logo should exist at: \(logoPath)")
    }

    func testSparkdockPath() {
        let sparkdockScript = "/opt/sparkdock/bin/sparkdock.macos"
        let scriptURL = URL(fileURLWithPath: sparkdockScript)
        XCTAssertEqual(scriptURL.path, sparkdockScript, "Sparkdock script path should be correct")
    }

    func testExecutableName() {
        let expectedName = "sparkdock-manager"
        XCTAssertEqual(expectedName, "sparkdock-manager", "Executable should have expected name")
    }

    func testCommandEscaping() {
        let testCases = [
            ("sparkdock", "sparkdock"),
            ("sparkdock \"test\"", "sparkdock \\\"test\\\""),
            ("sparkdock\\test", "sparkdock\\\\test"),
            ("sparkdock\\\"test\\\"", "sparkdock\\\\\\\"test\\\\\\\"")
        ]

        for (input, expected) in testCases {
            let escaped = input.replacingOccurrences(of: "\\", with: "\\\\")
                .replacingOccurrences(of: "\"", with: "\\\"")
            XCTAssertEqual(escaped, expected, "Command escaping should work correctly")
        }
    }

    func testTimerTolerance() {
        let tolerance: TimeInterval = 60.0
        XCTAssertGreaterThan(tolerance, 0, "Timer tolerance should be positive")
        XCTAssertLessThanOrEqual(tolerance, 300, "Timer tolerance should be reasonable")
    }

    func testProcessIdentifierIsValid() {
        let currentPID = ProcessInfo.processInfo.processIdentifier
        XCTAssertGreaterThan(currentPID, 0, "Process identifier should be positive")
    }

    func testProcessRunnerReturnsTerminationStatus() async throws {
        let process = Process()
        process.executableURL = URL(fileURLWithPath: "/usr/bin/true")

        let status = try await runProcessWithTimeout(process, seconds: 1)

        XCTAssertEqual(status, 0)
    }

    func testProcessRunnerTerminatesTimedOutProcess() async throws {
        let process = Process()
        process.executableURL = URL(fileURLWithPath: "/bin/sleep")
        process.arguments = ["5"]
        let startedAt = Date()

        do {
            _ = try await runProcessWithTimeout(process, seconds: 0.1)
            XCTFail("Expected process runner to time out")
        } catch ProcessTimeoutError.timedOut {
            // Expected timeout.
        }

        XCTAssertFalse(process.isRunning)
        XCTAssertLessThan(Date().timeIntervalSince(startedAt), 2)
    }

    /// An exit-code-only check that prints more than the 64 KB pipe buffer still finishes.
    func testCheckProcessDiscardsLargeOutput() async throws {
        let process = Process()
        process.executableURL = URL(fileURLWithPath: "/bin/sh")
        process.arguments = ["-c", "head -c 200000 /dev/zero; exit 0"]

        let result = try await runCheckProcess(process, capturesOutput: false, seconds: 5)

        XCTAssertEqual(result.exitCode, 0)
        XCTAssertEqual(result.output, "")
    }

    func testCheckProcessCapturesSummaryLine() async throws {
        let process = Process()
        process.executableURL = URL(fileURLWithPath: "/bin/sh")
        process.arguments = ["-c", "echo 'Homebrew: 1 formulae, 0 casks outdated'; exit 0"]

        let result = try await runCheckProcess(process, capturesOutput: true, seconds: 5)

        XCTAssertEqual(result.exitCode, 0)
        XCTAssertEqual(result.output, "Homebrew: 1 formulae, 0 casks outdated\n")
    }

    func testPgrepExecutablePath() {
        let pgrepPath = "/usr/bin/pgrep"
        let fileExists = FileManager.default.fileExists(atPath: pgrepPath)
        // Note: This may fail in CI environments without pgrep, but should pass on macOS
        if fileExists {
            XCTAssertTrue(fileExists, "pgrep should exist at \(pgrepPath) on macOS systems")
        }
    }

    func testWhichCommandValidation() {
        let whichPath = "/usr/bin/which"
        let fileExists = FileManager.default.fileExists(atPath: whichPath)
        // Note: This may fail in some CI environments, but should pass on most Unix systems
        if fileExists {
            XCTAssertTrue(fileExists, "which command should exist at \(whichPath) on Unix systems")
        }
    }

    func testBrewUpgradeCommand() {
        let upgradeCommand = "brew upgrade"
        XCTAssertEqual(upgradeCommand, "brew upgrade", "Brew upgrade command should be correct")
    }

    func testHttpProxyUpgradeCommand() {
        let httpProxyUpgradeCommand = "sjust http-proxy-install-update"
        XCTAssertEqual(httpProxyUpgradeCommand, "sjust http-proxy-install-update", "HTTP proxy upgrade command should be correct")
    }

    private func usageStatus(_ json: String) throws -> ClaudeUsageStatus {
        try JSONDecoder().decode(ClaudeUsageStatus.self, from: Data(json.utf8))
    }

    func testClaudeUsageLevelThresholds() {
        XCTAssertEqual(ClaudeUsageLevel(percent: 79), .normal)
        XCTAssertEqual(ClaudeUsageLevel(percent: 80), .warning)
        XCTAssertEqual(ClaudeUsageLevel(percent: 89), .warning)
        XCTAssertEqual(ClaudeUsageLevel(percent: 90), .critical)
    }

    func testClaudeUsageMenuBarLabelHidesUsageBelowWarning() throws {
        let status = try usageStatus(#"{"c_pct":18,"c_reset":"2h33m","w_pct":79,"w_reset":"5d11h","stale":false,"auth":"valid"}"#)

        let label = ClaudeUsageMenuBarLabel(reading: status, isCurrent: true)

        XCTAssertTrue(label.segments.isEmpty)
        XCTAssertEqual(label.tooltip, "Claude Code: 5h 18% (resets in 2h 33m) · 7d 79% (resets in 5d 11h)")
    }

    func testClaudeUsageMenuBarLabelShowsWindowsNearTheLimit() throws {
        let weekly = try usageStatus(#"{"c_pct":18,"c_reset":"2h33m","w_pct":92,"w_reset":"5d11h","stale":false,"auth":"valid"}"#)
        let both = try usageStatus(#"{"c_pct":84,"c_reset":"40m","w_pct":93,"w_reset":"1d2h","stale":false,"auth":"valid"}"#)

        let weeklyLabel = ClaudeUsageMenuBarLabel(reading: weekly, isCurrent: true)
        XCTAssertEqual(weeklyLabel.text, "7d 92%")
        XCTAssertEqual(weeklyLabel.segments.map(\.tone), [.critical])

        let bothLabel = ClaudeUsageMenuBarLabel(reading: both, isCurrent: true)
        XCTAssertEqual(bothLabel.text, "5h 84% · 7d 93%")
        XCTAssertEqual(bothLabel.segments.map(\.tone), [.warning, .normal, .critical])
    }

    func testClaudeUsageMenuBarLabelKeepsWarningAndNotesUntrustedReadings() throws {
        let cases: [(String, Bool, String)] = [
            (#"{"c_pct":85,"c_reset":"1h","w_pct":10,"w_reset":"5d","stale":false,"auth":"valid"}"#, false, "last check failed"),
            (#"{"c_pct":85,"c_reset":"1h","w_pct":10,"w_reset":"5d","stale":true,"auth":"valid"}"#, true, "data may be stale"),
            (#"{"c_pct":85,"c_reset":"1h","w_pct":10,"w_reset":"5d","stale":false,"auth":"expired"}"#, true, "credentials expired"),
            (#"{"c_pct":85,"c_reset":"1h","w_pct":10,"w_reset":"5d","stale":false,"auth":"valid","error":"API returned 429"}"#, true, "API returned 429"),
        ]

        for (json, isCurrent, note) in cases {
            let label = ClaudeUsageMenuBarLabel(reading: try usageStatus(json), isCurrent: isCurrent)
            XCTAssertEqual(label.text, "5h 85%")
            XCTAssertEqual(label.tooltip, "Claude Code: 5h 85% (resets in 1h) · 7d 10% (resets in 5d)\nClaude Code: \(note)")
        }
    }

    func testClaudeUsageMenuBarLabelWithoutReading() throws {
        let missing = try usageStatus(#"{"c_pct":0,"c_reset":"?","w_pct":0,"w_reset":"?","stale":false,"auth":"missing","error":"no credentials found"}"#)

        let none = ClaudeUsageMenuBarLabel(reading: nil, isCurrent: false)
        XCTAssertTrue(none.segments.isEmpty)
        XCTAssertEqual(none.tooltip, "Claude Code: usage unavailable")

        let signedOut = ClaudeUsageMenuBarLabel(reading: missing, isCurrent: true)
        XCTAssertTrue(signedOut.segments.isEmpty)
        XCTAssertEqual(signedOut.tooltip, "Claude Code: sign in required")
    }

    func testClaudeUsageStatusDecodingAndDisplay() throws {
        let data = Data(#"{"c_pct":42,"c_reset":"3h 12m","w_pct":67,"w_reset":"2d 4h","stale":false,"auth":"valid"}"#.utf8)

        let status = try JSONDecoder().decode(ClaudeUsageStatus.self, from: data)

        XCTAssertEqual(status.currentPercent, 42)
        XCTAssertEqual(status.weeklyPercent, 67)
        XCTAssertTrue(status.isAvailable)
        XCTAssertEqual(status.currentResetText, "3h 12m")
        XCTAssertEqual(status.weeklyResetText, "2d 4h")
    }

    func testClaudeUsageStatusNormalizesCompactResetTimes() throws {
        let data = Data(#"{"c_pct":80,"c_reset":"<1m","w_pct":90,"w_reset":"3d09h","stale":true,"auth":"valid","error":"API returned 429"}"#.utf8)

        let status = try JSONDecoder().decode(ClaudeUsageStatus.self, from: data)

        XCTAssertTrue(status.stale)
        XCTAssertEqual(status.currentResetText, "<1m")
        XCTAssertEqual(status.weeklyResetText, "3d 9h")
    }

    func testClaudeUsageStatusReportsMissingCredentials() throws {
        let data = Data(#"{"c_pct":0,"c_reset":"?","w_pct":0,"w_reset":"?","stale":false,"auth":"missing","error":"no credentials found"}"#.utf8)

        let status = try JSONDecoder().decode(ClaudeUsageStatus.self, from: data)

        XCTAssertFalse(status.isAvailable)
        XCTAssertEqual(status.availabilityText, "Sign in required")
        XCTAssertNil(status.currentResetText)
        XCTAssertNil(status.weeklyResetText)
    }

    /// Items declared in the shipped menu.json, so a changed command string or a
    /// missing binary requirement is caught here rather than when a user clicks.
    /// #filePath is Tests/SparkdockManagerTests/<this file>; three levels up is the
    /// package root.
    private func shippedMenuItems() throws -> [[String: Any]] {
        let packageRoot = URL(fileURLWithPath: #filePath)
            .deletingLastPathComponent()
            .deletingLastPathComponent()
            .deletingLastPathComponent()
        let menuURL = packageRoot
            .appendingPathComponent("Sources/SparkdockManager/Resources/menu.json")

        let data = try Data(contentsOf: menuURL)
        let root = try JSONSerialization.jsonObject(with: data) as? [String: Any]
        let menu = root?["menu"] as? [String: Any]
        let sections = menu?["sections"] as? [[String: Any]] ?? []
        return sections
            .compactMap { $0["items"] as? [[String: Any]] }
            .flatMap { $0 }
    }

    private func shippedMenuCommands() throws -> [String] {
        try shippedMenuItems().compactMap { $0["command"] as? String }
    }

    /// Every timetracker entry declares the binary it needs, so a machine without the
    /// CLI does not carry menu items that can only fail.
    func testTimetrackerMenuItemsRequireTheBinary() throws {
        let items = try shippedMenuItems()
        let timetrackerItems = items.filter { ($0["command"] as? String)?.hasPrefix("timetracker") == true }

        XCTAssertFalse(timetrackerItems.isEmpty, "expected timetracker entries in menu.json")
        for item in timetrackerItems {
            XCTAssertEqual(
                item["requires_binary"] as? String, "timetracker",
                "\(item["title"] ?? "item") must be conditional on the timetracker binary"
            )
        }
    }

    /// The engram entries follow the timetracker rules: conditional on the binary,
    /// and updating through the CLI rather than the `engram-update` shell function.
    func testEngramMenuItemsRequireTheBinaryAndUseTheCLI() throws {
        let items = try shippedMenuItems()
        let engramItems = items.filter { ($0["command"] as? String)?.hasPrefix("engram") == true }

        XCTAssertFalse(engramItems.isEmpty, "expected engram entries in menu.json")
        for item in engramItems {
            XCTAssertEqual(
                item["requires_binary"] as? String, "engram",
                "\(item["title"] ?? "item") must be conditional on the engram binary"
            )
        }
        let commands = try shippedMenuCommands()
        XCTAssertTrue(commands.contains("engram update --apply"), "menu.json should update engram through the CLI; found \(commands)")
        XCTAssertFalse(commands.contains("engram-update"), "engram-update is a shell function, undefined in the app's login shell")
    }

    func testTimetrackerMenuCommands() throws {
        let commands = try shippedMenuCommands()

        XCTAssertTrue(
            commands.contains("timetracker tui"),
            "menu.json should offer the timetracker terminal UI; found \(commands)"
        )
        // `timetracker update --apply` and not the `timetracker-update` shell function:
        // executeTerminalCommand runs a non-interactive login shell, which does not
        // source ~/.zshrc, so the function is undefined there.
        XCTAssertTrue(
            commands.contains("timetracker update --apply"),
            "menu.json should update the CLI through the binary, not the shell function; found \(commands)"
        )
        XCTAssertFalse(
            commands.contains("timetracker-update"),
            "the bare shell function cannot run in a non-interactive login shell"
        )
    }

    func testBrewVulnsMenuCommandRequiresBrew() throws {
        let items = try shippedMenuItems()
        guard let vulnsItem = items.first(where: { ($0["command"] as? String) == "brew vulns" }) else {
            return XCTFail("menu.json should offer the Homebrew vulnerability check")
        }
        XCTAssertEqual(vulnsItem["requires_binary"] as? String, "brew")
    }

    // MARK: - Check Status Tests

    func testCheckStatusFromExitCode() {
        XCTAssertEqual(CheckStatus.from(exitCode: 0), .needsAttention(badge: nil))
        XCTAssertEqual(CheckStatus.from(exitCode: 1), .ok(badge: nil))
        XCTAssertEqual(CheckStatus.from(exitCode: 3), .notConfigured)
    }

    /// Exit 4 is an update that did not complete: it needs the same action, with a Retry badge.
    func testCheckStatusRetry() {
        XCTAssertEqual(CheckStatus.from(exitCode: 4), .needsAttention(badge: "Retry"))
        XCTAssertTrue(CheckStatus.from(exitCode: 4).needsAction)
        XCTAssertEqual(CheckStatus.from(exitCode: 4).incompleteUpdateTooltip(for: "Sparkdock"), "Sparkdock update did not complete")
        XCTAssertNil(CheckStatus.from(exitCode: 0).incompleteUpdateTooltip(for: "Sparkdock"))
    }

    /// A failed check never reads as current: exit 2, a crash or a timeout is unavailable.
    func testCheckStatusFailuresAreUnavailable() {
        XCTAssertEqual(CheckStatus.from(exitCode: 2), .unavailable)
        XCTAssertEqual(CheckStatus.from(exitCode: 128), .unavailable)
        XCTAssertEqual(CheckStatus.from(exitCode: nil), .unavailable)
    }

    /// Only a row that needs attention tints the menu bar icon, whatever its badge.
    func testCheckStatusNeedsAction() {
        XCTAssertTrue(CheckStatus.needsAttention(badge: nil).needsAction)
        XCTAssertTrue(CheckStatus.needsAttention(badge: "Upgrade (3)").needsAction)
        XCTAssertFalse(CheckStatus.ok(badge: nil).needsAction)
        XCTAssertFalse(CheckStatus.notConfigured.needsAction)
        XCTAssertFalse(CheckStatus.unavailable.needsAction)
    }

    // MARK: - Homebrew Outdated Summary Tests

    func testBrewOutdatedSummaryParsesCounts() {
        let summary = BrewOutdatedSummary.parse("Homebrew: 11 formulae, 6 casks outdated\n")
        XCTAssertEqual(summary, BrewOutdatedSummary(formulae: 11, casks: 6))
        XCTAssertEqual(summary?.total, 17)
    }

    func testBrewOutdatedSummaryParsesZeroCounts() {
        XCTAssertEqual(BrewOutdatedSummary.parse("Homebrew: 0 formulae, 2 casks outdated"), BrewOutdatedSummary(formulae: 0, casks: 2))
    }

    func testBrewOutdatedSummaryRejectsOtherOutput() {
        XCTAssertNil(BrewOutdatedSummary.parse(""))
        XCTAssertNil(BrewOutdatedSummary.parse("gh\nnode\n"))
        XCTAssertNil(BrewOutdatedSummary.parse("Homebrew: many formulae, 6 casks outdated"))
    }

    func testBrewStatusOutdated() {
        let result = BrewOutdatedSummary.status(exitCode: 0, output: "Homebrew: 11 formulae, 6 casks outdated\n")
        XCTAssertEqual(result.status, .needsAttention(badge: "Upgrade (17)"))
        XCTAssertEqual(result.summary, BrewOutdatedSummary(formulae: 11, casks: 6))
    }

    func testBrewStatusUpToDate() {
        let result = BrewOutdatedSummary.status(exitCode: 1, output: "")
        XCTAssertEqual(result.status, .ok(badge: nil))
        XCTAssertNil(result.summary)
    }

    /// Outdated packages with no readable counts must not read as up to date.
    func testBrewStatusUnreadableSummaryIsUnavailable() {
        let result = BrewOutdatedSummary.status(exitCode: 0, output: "")
        XCTAssertEqual(result.status, .unavailable)
        XCTAssertNil(result.summary)
    }

    func testBrewStatusRetry() {
        let result = BrewOutdatedSummary.status(exitCode: 4, output: "")
        XCTAssertEqual(result.status, .retry)
        XCTAssertNil(result.summary)
    }

    func testBrewStatusFailures() {
        XCTAssertEqual(BrewOutdatedSummary.status(exitCode: 2, output: "").status, .unavailable)
        XCTAssertEqual(BrewOutdatedSummary.status(exitCode: nil, output: "").status, .unavailable)
        XCTAssertEqual(BrewOutdatedSummary.status(exitCode: 3, output: "").status, .notConfigured)
    }

    // MARK: - Homebrew Vulnerability Status Tests

    func testBrewVulnsFindingsBadge() {
        let output = "Homebrew vulnerabilities: 4 in 2 formulae, 2 high or critical\n"
        XCTAssertEqual(BrewVulnsSummary.badge(from: output), "4, 2 high")
    }

    func testBrewVulnsFindingsBadgeOmitsZeroSevere() {
        let output = "Homebrew vulnerabilities: 3 in 1 formulae, 0 high or critical\n"
        XCTAssertEqual(BrewVulnsSummary.badge(from: output), "3")
    }

    func testBrewVulnsBadgeWithoutSummaryLine() {
        XCTAssertNil(BrewVulnsSummary.badge(from: ""))
    }

    func testBrewVulnsFindingsStatus() {
        let output = "Homebrew vulnerabilities: 4 in 2 formulae, 2 high or critical\n"
        XCTAssertEqual(BrewVulnsSummary.status(exitCode: 0, output: output), .needsAttention(badge: "4, 2 high"))
    }

    func testBrewVulnsFindingsWithoutSummaryLine() {
        XCTAssertEqual(BrewVulnsSummary.status(exitCode: 0, output: ""), .needsAttention(badge: "Found"))
    }

    func testBrewVulnsRetry() {
        XCTAssertEqual(BrewVulnsSummary.status(exitCode: 4, output: ""), .retry)
    }

    func testBrewVulnsClean() {
        XCTAssertEqual(BrewVulnsSummary.status(exitCode: 1, output: ""), .ok(badge: "None"))
    }

    /// Exit 3 is a Homebrew without `brew vulns`, which hides the row; a failed scan stays visible.
    func testBrewVulnsUnsupportedAndFailed() {
        XCTAssertEqual(BrewVulnsSummary.status(exitCode: 3, output: ""), .notConfigured)
        XCTAssertEqual(BrewVulnsSummary.status(exitCode: 2, output: ""), .unavailable)
        XCTAssertEqual(BrewVulnsSummary.status(exitCode: nil, output: ""), .unavailable)
    }

    /// Without auto-update, the `brew` check compares against data nothing refreshes.
    func testCheckUpdatesEnvironmentKeepsAutoUpdate() {
        let environment = CheckUpdatesEnvironment.make(base: ["HOME": "/Users/test"])
        XCTAssertNil(environment["HOMEBREW_NO_AUTO_UPDATE"])
        XCTAssertEqual(environment["PATH"], CheckUpdatesEnvironment.path)
        XCTAssertEqual(environment["HOME"], "/Users/test")
    }

    // MARK: - Darwin Recheck Notification Tests

    /// Expected notification names — must match RecheckNotification constants in main.swift.
    private static let expectedRecheckNotifications = [
        "com.sparkfabrik.sparkdock.recheck.sparkdock",
        "com.sparkfabrik.sparkdock.recheck.brew",
        "com.sparkfabrik.sparkdock.recheck.http-proxy",
        "com.sparkfabrik.sparkdock.recheck.agents",
        "com.sparkfabrik.sparkdock.recheck.timetracker"
    ]

    func testRecheckNotificationNamesAreUnique() {
        let names = Self.expectedRecheckNotifications
        let uniqueNames = Set(names)
        XCTAssertEqual(names.count, uniqueNames.count, "All recheck notification names should be unique")
    }

    func testRecheckNotificationNamesHaveCorrectPrefix() {
        let prefix = "com.sparkfabrik.sparkdock.recheck."
        for name in Self.expectedRecheckNotifications {
            XCTAssertTrue(name.hasPrefix(prefix), "Notification name '\(name)' should have prefix '\(prefix)'")
        }
    }

    func testRecheckNotificationsHasOneEntryPerSubsystem() {
        XCTAssertEqual(Self.expectedRecheckNotifications.count, 5, "Should have exactly 5 recheck notifications (one per subsystem)")
    }

    func testNotifyutilExists() {
        let notifyutilPath = "/usr/bin/notifyutil"
        let fileExists = FileManager.default.fileExists(atPath: notifyutilPath)
        XCTAssertTrue(fileExists, "notifyutil should exist at \(notifyutilPath) on macOS systems")
    }

    func testUpgradeCommandAppendsNotification() {
        let command = "brew upgrade && brew upgrade --cask"
        let notification = "com.sparkfabrik.sparkdock.recheck.brew"
        let finalCommand = "\(command); /usr/bin/notifyutil -p \(notification)"
        XCTAssertTrue(finalCommand.hasPrefix(command), "Final command should start with original command")
        XCTAssertTrue(finalCommand.contains("; /usr/bin/notifyutil -p "), "Final command should contain notifyutil trigger")
        XCTAssertTrue(finalCommand.hasSuffix(notification), "Final command should end with notification name")
    }

    func testUpgradeCommandWithoutNotification() {
        let command = "some-dynamic-menu-command"
        let recheckNotification: String? = nil
        let finalCommand: String
        if let notification = recheckNotification {
            finalCommand = "\(command); /usr/bin/notifyutil -p \(notification)"
        } else {
            finalCommand = command
        }
        XCTAssertEqual(finalCommand, command, "Command without notification should remain unchanged")
        XCTAssertFalse(finalCommand.contains("notifyutil"), "Command without notification should not contain notifyutil")
    }
}

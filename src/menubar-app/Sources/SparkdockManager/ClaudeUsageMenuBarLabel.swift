import Foundation

/// How close a Claude usage window is to its limit. The menu rows and the menu
/// bar text share these thresholds.
enum ClaudeUsageLevel: Equatable {
    case normal
    case warning
    case critical

    init(percent: Int) {
        if percent >= 90 {
            self = .critical
        } else if percent >= 80 {
            self = .warning
        } else {
            self = .normal
        }
    }
}

/// The Claude usage shown on the menu bar icon.
///
/// The text next to the icon names only the windows near their limit, as
/// "5h 84% · 7d 93%", and is empty otherwise. It uses the last reading even when
/// that reading is old, because usage only grows until a window resets. The
/// tooltip always carries the full reading and says when it is not trustworthy.
struct ClaudeUsageMenuBarLabel: Equatable {
    enum Tone: Equatable {
        case normal
        case warning
        case critical
    }

    struct Segment: Equatable {
        let text: String
        let tone: Tone
    }

    /// Empty when no window is near its limit: the icon then stands alone.
    let segments: [Segment]
    let tooltip: String

    var text: String {
        segments.map(\.text).joined()
    }

    /// - Parameters:
    ///   - reading: the last status `claude-usage` returned, or nil before the first one.
    ///   - isCurrent: false when the latest check failed and `reading` is older.
    init(reading: ClaudeUsageStatus?, isCurrent: Bool) {
        guard let reading = reading else {
            segments = []
            tooltip = "Claude Code: usage unavailable"
            return
        }
        guard reading.auth != "missing" else {
            segments = []
            tooltip = "Claude Code: \(reading.availabilityText.lowercased())"
            return
        }

        var segments: [Segment] = []
        for (name, percent) in [("5h", reading.currentPercent), ("7d", reading.weeklyPercent)] {
            let tone: Tone
            switch ClaudeUsageLevel(percent: percent) {
            case .normal: continue
            case .warning: tone = .warning
            case .critical: tone = .critical
            }
            if !segments.isEmpty {
                segments.append(Segment(text: " · ", tone: .normal))
            }
            segments.append(Segment(text: "\(name) \(percent)%", tone: tone))
        }
        self.segments = segments

        func window(_ name: String, _ percent: Int, _ reset: String?) -> String {
            reset.map { "\(name) \(percent)% (resets in \($0))" } ?? "\(name) \(percent)%"
        }
        var lines = ["Claude Code: " + window("5h", reading.currentPercent, reading.currentResetText) + " · " + window("7d", reading.weeklyPercent, reading.weeklyResetText)]
        var notes: [String] = []
        if !isCurrent { notes.append("last check failed") }
        if reading.stale { notes.append("data may be stale") }
        if reading.auth != "valid" { notes.append(reading.availabilityText.lowercased()) }
        if let error = reading.error { notes.append(error) }
        if !notes.isEmpty {
            lines.append("Claude Code: " + notes.joined(separator: ", "))
        }
        tooltip = lines.joined(separator: "\n")
    }
}

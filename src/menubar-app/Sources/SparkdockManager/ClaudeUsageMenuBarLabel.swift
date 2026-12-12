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

/// The session and weekly usage shown next to the menu bar icon, as "18/10%".
///
/// It shows the last reading that `claude-usage` returned, dimmed when that
/// reading is not trustworthy: the latest check failed, the data is stale, the
/// credentials are not valid, or the check reported an error. Without a usable
/// reading it shows "--%".
struct ClaudeUsageMenuBarLabel: Equatable {
    enum Tone: Equatable {
        case normal
        case warning
        case critical
        case dimmed
    }

    struct Segment: Equatable {
        let text: String
        let tone: Tone
    }

    static let placeholder = "--%"

    let segments: [Segment]

    var text: String {
        segments.map(\.text).joined()
    }

    /// - Parameters:
    ///   - reading: the last status `claude-usage` returned, or nil before the first one.
    ///   - isCurrent: false when the latest check failed and `reading` is older.
    init(reading: ClaudeUsageStatus?, isCurrent: Bool) {
        guard let reading = reading, reading.auth != "missing" else {
            segments = [Segment(text: Self.placeholder, tone: .dimmed)]
            return
        }

        let dimmed = !isCurrent || reading.stale || reading.auth != "valid" || reading.error != nil
        func tone(for percent: Int) -> Tone {
            if dimmed { return .dimmed }
            switch ClaudeUsageLevel(percent: percent) {
            case .normal: return .normal
            case .warning: return .warning
            case .critical: return .critical
            }
        }
        let separatorTone: Tone = dimmed ? .dimmed : .normal
        segments = [
            Segment(text: "\(reading.currentPercent)", tone: tone(for: reading.currentPercent)),
            Segment(text: "/", tone: separatorTone),
            Segment(text: "\(reading.weeklyPercent)", tone: tone(for: reading.weeklyPercent)),
            Segment(text: "%", tone: separatorTone),
        ]
    }
}

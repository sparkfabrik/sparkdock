import Foundation

/// Decides whether opening the menu or a menu bar timer tick should trigger a
/// Claude usage recheck.
///
/// Usage checks also run on system wake and network change. Without these
/// refreshes, the menu bar text and a menu opened hours after the last event
/// would show whatever that event produced -- including an `auth: expired`
/// reading that the OAuth token refresh has long since made obsolete.
enum ClaudeUsageRefreshPolicy {
    /// Matches the window `claude-usage` caches its own quota poll for: a
    /// recheck inside it would re-read the same cached file.
    static let minimumInterval: TimeInterval = 60

    static func shouldRefresh(lastCheckedAt: Date?, now: Date = Date()) -> Bool {
        guard let lastCheckedAt = lastCheckedAt else { return true }
        return now.timeIntervalSince(lastCheckedAt) >= minimumInterval
    }
}

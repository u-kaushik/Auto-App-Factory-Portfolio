// TEMPLATE: Review Request Manager
// Asks for an App Store review after the user hits a genuine value moment
// Respects Apple's rate limit (max 3 prompts per 365 days — enforced by OS)
// Kai sets ACTION_THRESHOLD based on the app's core action (e.g. 3 scans, 5 workouts)

import StoreKit
import SwiftUI

// MARK: - Review Request Manager

final class ReviewRequestManager {
    static let shared = ReviewRequestManager()

    // MARK: Configuration (set by Kai per app)

    /// How many core actions before prompting for a review
    private let actionThreshold: Int = 3  // e.g. 3 AI scans, 5 completed tasks

    // MARK: Persistence

    @AppStorage("reviewRequest_actionCount") private var actionCount = 0
    @AppStorage("reviewRequest_lastRequestDate") private var lastRequestDateInterval: Double = 0

    private var lastRequestDate: Date? {
        guard lastRequestDateInterval > 0 else { return nil }
        return Date(timeIntervalSince1970: lastRequestDateInterval)
    }

    private init() {}

    // MARK: - Public API

    /// Call this after every successful completion of the app's core value action
    func recordAction(in scene: UIWindowScene? = nil) {
        actionCount += 1
        guard shouldPrompt else { return }
        requestReview(in: scene)
    }

    /// Manually request a review (e.g. from a "Rate Us" button in settings)
    func requestReview(in scene: UIWindowScene? = nil) {
        guard let windowScene = scene ?? activeWindowScene else { return }
        SKStoreReviewController.requestReview(in: windowScene)
        lastRequestDateInterval = Date().timeIntervalSince1970
        actionCount = 0  // reset so the next prompt requires a fresh set of actions
    }

    // MARK: - Private

    private var shouldPrompt: Bool {
        guard actionCount >= actionThreshold else { return false }

        // Apple enforces its own 365-day / 3-prompt limit, but we add a 60-day
        // cooldown so we only prompt at genuinely good moments, not every time
        // the threshold is crossed inside a short window.
        if let last = lastRequestDate {
            let daysSinceLast = Calendar.current.dateComponents([.day], from: last, to: .now).day ?? 0
            return daysSinceLast >= 60
        }

        return true
    }

    private var activeWindowScene: UIWindowScene? {
        UIApplication.shared.connectedScenes
            .compactMap { $0 as? UIWindowScene }
            .first { $0.activationState == .foregroundActive }
    }
}

// MARK: - SwiftUI Integration

extension View {
    /// Attach to any view that represents a value moment completion
    /// Usage: .trackValueAction()
    func trackValueAction() -> some View {
        self.onChange(of: true) { _, _ in
            ReviewRequestManager.shared.recordAction()
        }
    }
}

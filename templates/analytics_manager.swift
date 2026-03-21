// TEMPLATE: Analytics Manager
// Lightweight, protocol-based analytics wrapper — swap the backend without touching call sites
// Kai configures the backend per one-pager (PostHog, Mixpanel, TelemetryDeck, or custom)
// Replace {ANALYTICS_KEY} with the project's actual API key in Config.swift

import Foundation

// MARK: - Analytics Protocol

protocol AnalyticsBackend {
    func track(event: String, properties: [String: Any])
    func identify(userId: String, traits: [String: Any])
    func reset()
}

// MARK: - Standard Event Names

enum AnalyticsEvent {
    // Onboarding
    static let onboardingStart    = "onboarding_start"
    static let onboardingComplete = "onboarding_complete"
    static let onboardingSkip     = "onboarding_skip"

    // Paywall / Monetization
    static let paywallView        = "paywall_view"
    static let paywallPurchase    = "paywall_purchase"
    static let paywallDismiss     = "paywall_dismiss"
    static let trialStart         = "trial_start"

    // Engagement
    static let sessionStart       = "session_start"
    static let featureUse         = "feature_use"       // pass feature name in properties

    // Retention
    static let reviewPromptShown  = "review_prompt_shown"
    static let notificationOptIn  = "notification_opt_in"
    static let notificationOptOut = "notification_opt_out"
}

// MARK: - Analytics Manager

final class AnalyticsManager {
    static let shared = AnalyticsManager()

    private var backend: AnalyticsBackend?

    private init() {}

    /// Call once in the App entry point, e.g. `AnalyticsManager.shared.configure(backend: PostHogBackend())`
    func configure(backend: AnalyticsBackend) {
        self.backend = backend
    }

    /// Fire an analytics event with optional properties
    func track(_ event: String, properties: [String: Any] = [:]) {
        var enriched = properties
        enriched["platform"] = "ios"
        enriched["app_version"] = Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? "unknown"
        backend?.track(event: event, properties: enriched)
    }

    /// Associate events with an identified user (post-sign-in)
    func identify(userId: String, traits: [String: Any] = [:]) {
        backend?.identify(userId: userId, traits: traits)
    }

    /// Clear identity on sign-out
    func reset() {
        backend?.reset()
    }
}

// MARK: - PostHog Backend (Example — enable by adding PostHog SDK to Package.swift)

// import PostHog
//
// class PostHogBackend: AnalyticsBackend {
//     init() {
//         let config = PostHogConfig(apiKey: AppConfig.analyticsKey)
//         PostHogSDK.shared.setup(config)
//     }
//
//     func track(event: String, properties: [String: Any]) {
//         PostHogSDK.shared.capture(event, properties: properties)
//     }
//
//     func identify(userId: String, traits: [String: Any]) {
//         PostHogSDK.shared.identify(userId, userProperties: traits)
//     }
//
//     func reset() { PostHogSDK.shared.reset() }
// }

// MARK: - TelemetryDeck Backend (Example — privacy-first, no personal data)

// import TelemetryDeck
//
// class TelemetryDeckBackend: AnalyticsBackend {
//     init() {
//         let config = TelemetryDeck.Config(appID: AppConfig.analyticsKey)
//         TelemetryDeck.initialize(config: config)
//     }
//
//     func track(event: String, properties: [String: Any]) {
//         let stringProperties = properties.compactMapValues { "\($0)" }
//         TelemetryDeck.signal(event, parameters: stringProperties)
//     }
//
//     func identify(userId: String, traits: [String: Any]) {
//         // TelemetryDeck hashes the userId automatically
//         TelemetryDeck.updateDefaultUser(to: userId)
//     }
//
//     func reset() { TelemetryDeck.updateDefaultUser(to: nil) }
// }

// MARK: - Debug / Console Backend (used during development)

class ConsoleAnalyticsBackend: AnalyticsBackend {
    func track(event: String, properties: [String: Any]) {
        #if DEBUG
        print("[Analytics] \(event) \(properties.isEmpty ? "" : "— \(properties)")")
        #endif
    }

    func identify(userId: String, traits: [String: Any]) {
        #if DEBUG
        print("[Analytics] identify: \(userId) \(traits)")
        #endif
    }

    func reset() {
        #if DEBUG
        print("[Analytics] reset")
        #endif
    }
}

// MARK: - Config.swift entry
// Add to Config.swift:
// static let analyticsKey = "{ANALYTICS_KEY}"

// TEMPLATE: Push Notifications Manager
// Wraps UNUserNotificationCenter for permission, local scheduling, and remote token registration
// IMPORTANT: Request permission only after the user's first value moment — NOT on app launch
// Apple rejects apps that ask for notification permission immediately on first open

import UserNotifications
import UIKit

// MARK: - Push Notifications Manager

@MainActor
final class PushNotificationsManager: NSObject, ObservableObject {
    static let shared = PushNotificationsManager()

    @Published var authorizationStatus: UNAuthorizationStatus = .notDetermined
    @Published var deviceToken: String?

    private override init() {
        super.init()
        UNUserNotificationCenter.current().delegate = self
    }

    // MARK: - Permission

    /// Request permission to show notifications.
    /// Call this AFTER the user has experienced value (e.g. after first AI result, first completed task)
    func requestPermission() async {
        do {
            let granted = try await UNUserNotificationCenter.current().requestAuthorization(
                options: [.alert, .sound, .badge]
            )
            await refreshStatus()

            if granted {
                await MainActor.run {
                    UIApplication.shared.registerForRemoteNotifications()
                }
                AnalyticsManager.shared.track(AnalyticsEvent.notificationOptIn)
            } else {
                AnalyticsManager.shared.track(AnalyticsEvent.notificationOptOut)
            }
        } catch {
            print("[Notifications] Permission request failed: \(error)")
        }
    }

    func refreshStatus() async {
        let settings = await UNUserNotificationCenter.current().notificationSettings()
        authorizationStatus = settings.authorizationStatus
    }

    var isAuthorized: Bool {
        authorizationStatus == .authorized || authorizationStatus == .provisional
    }

    // MARK: - Remote Token Registration

    /// Called from AppDelegate.application(_:didRegisterForRemoteNotificationsWithDeviceToken:)
    func didRegisterForRemoteNotifications(with tokenData: Data) {
        let token = tokenData.map { String(format: "%02.2hhx", $0) }.joined()
        deviceToken = token
        print("[Notifications] Device token: \(token)")
        // TODO: send token to your backend / push provider (OneSignal, Firebase, etc.)
    }

    func didFailToRegisterForRemoteNotifications(with error: Error) {
        print("[Notifications] Failed to register: \(error)")
    }

    // MARK: - Local Notifications

    /// Schedule a one-off local notification
    func scheduleLocal(
        id: String = UUID().uuidString,
        title: String,
        body: String,
        after seconds: TimeInterval,
        userInfo: [AnyHashable: Any] = [:]
    ) {
        let content = UNMutableNotificationContent()
        content.title = title
        content.body = body
        content.sound = .default
        content.userInfo = userInfo

        let trigger = UNTimeIntervalNotificationTrigger(timeInterval: seconds, repeats: false)
        let request = UNNotificationRequest(identifier: id, content: content, trigger: trigger)

        UNUserNotificationCenter.current().add(request) { error in
            if let error {
                print("[Notifications] Schedule failed: \(error)")
            }
        }
    }

    /// Cancel a previously scheduled local notification
    func cancelLocal(id: String) {
        UNUserNotificationCenter.current().removePendingNotificationRequests(withIdentifiers: [id])
    }

    /// Cancel all pending local notifications
    func cancelAllLocal() {
        UNUserNotificationCenter.current().removeAllPendingNotificationRequests()
    }

    // MARK: - Badge

    func setBadge(_ count: Int) {
        UNUserNotificationCenter.current().setBadgeCount(count) { error in
            if let error { print("[Notifications] Badge error: \(error)") }
        }
    }

    func clearBadge() {
        setBadge(0)
    }
}

// MARK: - UNUserNotificationCenterDelegate

extension PushNotificationsManager: UNUserNotificationCenterDelegate {
    /// Show notification banners even when the app is in the foreground
    func userNotificationCenter(
        _ center: UNUserNotificationCenter,
        willPresent notification: UNNotification,
        withCompletionHandler completionHandler: @escaping (UNNotificationPresentationOptions) -> Void
    ) {
        completionHandler([.banner, .sound, .badge])
    }

    /// Handle tap on a delivered notification
    func userNotificationCenter(
        _ center: UNUserNotificationCenter,
        didReceive response: UNNotificationResponse,
        withCompletionHandler completionHandler: @escaping () -> Void
    ) {
        let userInfo = response.notification.request.content.userInfo
        // Kai: inspect userInfo["deeplink"] or similar key to route the user
        print("[Notifications] Tapped: \(userInfo)")
        completionHandler()
    }
}

// MARK: - AppDelegate Integration
//
// In your @main App file or AppDelegate, add:
//
// func application(_ application: UIApplication,
//                  didRegisterForRemoteNotificationsWithDeviceToken deviceToken: Data) {
//     Task { await PushNotificationsManager.shared.didRegisterForRemoteNotifications(with: deviceToken) }
// }
//
// func application(_ application: UIApplication,
//                  didFailToRegisterForRemoteNotificationsWithError error: Error) {
//     PushNotificationsManager.shared.didFailToRegisterForRemoteNotifications(with: error)
// }

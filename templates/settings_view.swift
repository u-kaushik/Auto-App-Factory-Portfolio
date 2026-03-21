// TEMPLATE: Settings View
// Standard settings screen for every factory-built app
// Kai injects {APP_NAME}, {SUPPORT_EMAIL}, {PRIVACY_URL} from the one-pager

import SwiftUI
import StoreKit

// MARK: - Settings View

struct SettingsView: View {
    @Environment(\.dismiss) private var dismiss
    @State private var showRestoreAlert = false
    @State private var restoreMessage = ""

    var body: some View {
        NavigationStack {
            List {
                // MARK: Subscription
                Section {
                    Button {
                        openSubscriptionManagement()
                    } label: {
                        Label("Manage Subscription", systemImage: "crown.fill")
                            .foregroundStyle(.primary)
                    }

                    Button {
                        Task { await restorePurchases() }
                    } label: {
                        Label("Restore Purchases", systemImage: "arrow.clockwise")
                            .foregroundStyle(.primary)
                    }
                } header: {
                    Text("Subscription")
                }

                // MARK: Support
                Section {
                    Button {
                        openURL("mailto:{SUPPORT_EMAIL}?subject={APP_NAME}%20Support")
                    } label: {
                        Label("Contact Support", systemImage: "envelope")
                            .foregroundStyle(.primary)
                    }

                    Button {
                        requestAppReview()
                    } label: {
                        Label("Rate {APP_NAME}", systemImage: "star.fill")
                            .foregroundStyle(.primary)
                    }
                } header: {
                    Text("Support")
                }

                // MARK: Legal
                Section {
                    Button {
                        openURL("{PRIVACY_URL}")
                    } label: {
                        Label("Privacy Policy", systemImage: "hand.raised.fill")
                            .foregroundStyle(.primary)
                    }

                    Button {
                        openURL("{TERMS_URL}")
                    } label: {
                        Label("Terms of Use", systemImage: "doc.text.fill")
                            .foregroundStyle(.primary)
                    }
                } header: {
                    Text("Legal")
                }

                // MARK: App Info
                Section {
                    HStack {
                        Label("Version", systemImage: "info.circle")
                        Spacer()
                        Text(appVersion)
                            .foregroundStyle(.secondary)
                    }
                } header: {
                    Text("About")
                }
            }
            .navigationTitle("Settings")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button("Done") { dismiss() }
                }
            }
            .alert("Restore Purchases", isPresented: $showRestoreAlert) {
                Button("OK", role: .cancel) {}
            } message: {
                Text(restoreMessage)
            }
        }
    }

    // MARK: - Helpers

    private var appVersion: String {
        let version = Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? "1.0"
        let build = Bundle.main.infoDictionary?["CFBundleVersion"] as? String ?? "1"
        return "\(version) (\(build))"
    }

    private func openSubscriptionManagement() {
        // Opens App Store subscription management screen
        if let url = URL(string: "itms-apps://apps.apple.com/account/subscriptions") {
            UIApplication.shared.open(url)
        }
    }

    private func restorePurchases() async {
        await StoreManager.shared.restorePurchases()
        if StoreManager.shared.isPremium {
            restoreMessage = "Your purchases have been restored."
        } else {
            restoreMessage = "No active purchases found for this Apple ID."
        }
        showRestoreAlert = true
    }

    private func requestAppReview() {
        if let scene = UIApplication.shared.connectedScenes.first as? UIWindowScene {
            SKStoreReviewController.requestReview(in: scene)
        }
    }

    private func openURL(_ urlString: String) {
        guard let url = URL(string: urlString) else { return }
        UIApplication.shared.open(url)
    }
}

// TEMPLATE: StoreKit Paywall Manager
// Drop into any iOS app for subscription/purchase handling via Apple StoreKit 2
// The factory's monetization agent configures PRODUCT_IDS and PAYWALL_STRATEGY

import StoreKit
import SwiftUI

// MARK: - Configuration (set by monetization agent)

enum PaywallStrategy {
    case freeTrial7Day    // 7-day free trial, then subscription (6x better conversion)
    case premiumLimit     // Limited free usage, then paywall
    case oneTimePurchase  // Single purchase to unlock
}

// MARK: - Store Manager

@MainActor
class StoreManager: ObservableObject {
    static let shared = StoreManager()

    @Published var products: [Product] = []
    @Published var purchasedProductIDs: Set<String> = []
    @Published var isLoading = false

    private var productIDs: [String] = [] // Set by monetization agent
    private var updateListenerTask: Task<Void, Error>?

    init() {
        updateListenerTask = listenForTransactions()
    }

    deinit {
        updateListenerTask?.cancel()
    }

    func configure(productIDs: [String]) {
        self.productIDs = productIDs
    }

    func loadProducts() async {
        isLoading = true
        defer { isLoading = false }

        do {
            products = try await Product.products(for: productIDs)
                .sorted { $0.price < $1.price }
        } catch {
            print("Failed to load products: \(error)")
        }
    }

    func purchase(_ product: Product) async throws -> Transaction? {
        let result = try await product.purchase()

        switch result {
        case .success(let verification):
            let transaction = try checkVerified(verification)
            await transaction.finish()
            purchasedProductIDs.insert(transaction.productID)
            return transaction

        case .userCancelled, .pending:
            return nil

        @unknown default:
            return nil
        }
    }

    func restorePurchases() async {
        for await result in Transaction.currentEntitlements {
            if let transaction = try? checkVerified(result) {
                purchasedProductIDs.insert(transaction.productID)
            }
        }
    }

    var isPremium: Bool {
        !purchasedProductIDs.isEmpty
    }

    // MARK: - Private

    private func checkVerified<T>(_ result: VerificationResult<T>) throws -> T {
        switch result {
        case .unverified:
            throw StoreError.failedVerification
        case .verified(let safe):
            return safe
        }
    }

    private func listenForTransactions() -> Task<Void, Error> {
        Task.detached {
            for await result in Transaction.updates {
                if let transaction = try? self.checkVerified(result) {
                    await MainActor.run {
                        self.purchasedProductIDs.insert(transaction.productID)
                    }
                    await transaction.finish()
                }
            }
        }
    }
}

enum StoreError: Error {
    case failedVerification
}

// MARK: - Paywall View

struct PaywallView: View {
    @ObservedObject var store = StoreManager.shared
    @Environment(\.dismiss) var dismiss

    let appName: String
    let features: [String]
    let strategy: PaywallStrategy

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(spacing: 24) {
                    // Hero
                    VStack(spacing: 8) {
                        Text("Unlock \(appName)")
                            .font(.title.bold())
                        Text(subtitleText)
                            .font(.subheadline)
                            .foregroundStyle(.secondary)
                            .multilineTextAlignment(.center)
                    }
                    .padding(.top, 32)

                    // Features list
                    VStack(alignment: .leading, spacing: 12) {
                        ForEach(features, id: \.self) { feature in
                            HStack(spacing: 12) {
                                Image(systemName: "checkmark.circle.fill")
                                    .foregroundStyle(.green)
                                Text(feature)
                                    .font(.subheadline)
                            }
                        }
                    }
                    .padding(.horizontal)

                    // Products
                    if store.isLoading {
                        ProgressView()
                    } else {
                        ForEach(store.products) { product in
                            Button {
                                Task {
                                    try? await store.purchase(product)
                                    if store.isPremium { dismiss() }
                                }
                            } label: {
                                VStack(spacing: 4) {
                                    Text(product.displayName)
                                        .font(.headline)
                                    Text(product.displayPrice)
                                        .font(.subheadline)
                                        .foregroundStyle(.secondary)
                                    if let subscription = product.subscription {
                                        Text(trialText(subscription))
                                            .font(.caption)
                                            .foregroundStyle(.blue)
                                    }
                                }
                                .frame(maxWidth: .infinity)
                                .padding()
                                .background(.blue)
                                .foregroundStyle(.white)
                                .clipShape(RoundedRectangle(cornerRadius: 12))
                            }
                        }
                    }

                    // Restore
                    Button("Restore Purchases") {
                        Task { await store.restorePurchases() }
                    }
                    .font(.caption)
                    .foregroundStyle(.secondary)
                }
                .padding()
            }
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button("Close") { dismiss() }
                }
            }
        }
        .task { await store.loadProducts() }
    }

    private var subtitleText: String {
        switch strategy {
        case .freeTrial7Day:
            return "Start your 7-day free trial today"
        case .premiumLimit:
            return "Upgrade to unlock unlimited access"
        case .oneTimePurchase:
            return "One purchase, lifetime access"
        }
    }

    private func trialText(_ sub: Product.SubscriptionInfo) -> String {
        if strategy == .freeTrial7Day {
            return "7-day free trial, then auto-renews"
        }
        return "Auto-renews monthly"
    }
}

// TEMPLATE: Onboarding Flow
// 3-5 screen onboarding with smooth transitions
// The app_store_prep agent customizes screens for each app

import SwiftUI

struct OnboardingScreen: Identifiable {
    let id = UUID()
    let icon: String         // SF Symbol name
    let title: String
    let subtitle: String
    let color: Color
}

struct OnboardingView: View {
    let screens: [OnboardingScreen]
    let onComplete: () -> Void

    @State private var currentPage = 0

    var body: some View {
        ZStack {
            // Background gradient
            LinearGradient(
                colors: [screens[currentPage].color.opacity(0.1), .white],
                startPoint: .top,
                endPoint: .bottom
            )
            .ignoresSafeArea()
            .animation(.easeInOut, value: currentPage)

            VStack(spacing: 0) {
                // Skip button
                HStack {
                    Spacer()
                    if currentPage < screens.count - 1 {
                        Button("Skip") { onComplete() }
                            .font(.subheadline.weight(.medium))
                            .foregroundStyle(.secondary)
                            .padding()
                    }
                }

                Spacer()

                // Content
                TabView(selection: $currentPage) {
                    ForEach(Array(screens.enumerated()), id: \.element.id) { index, screen in
                        VStack(spacing: 24) {
                            Image(systemName: screen.icon)
                                .font(.system(size: 80))
                                .foregroundStyle(screen.color)
                                .symbolEffect(.pulse)

                            Text(screen.title)
                                .font(.title.bold())
                                .multilineTextAlignment(.center)

                            Text(screen.subtitle)
                                .font(.body)
                                .foregroundStyle(.secondary)
                                .multilineTextAlignment(.center)
                                .padding(.horizontal, 32)
                        }
                        .tag(index)
                    }
                }
                .tabViewStyle(.page(indexDisplayMode: .never))

                Spacer()

                // Page indicators
                HStack(spacing: 8) {
                    ForEach(0..<screens.count, id: \.self) { index in
                        Circle()
                            .fill(index == currentPage ? screens[currentPage].color : .gray.opacity(0.3))
                            .frame(width: index == currentPage ? 10 : 8, height: index == currentPage ? 10 : 8)
                            .animation(.spring, value: currentPage)
                    }
                }
                .padding(.bottom, 24)

                // Action button
                Button {
                    if currentPage < screens.count - 1 {
                        withAnimation { currentPage += 1 }
                    } else {
                        onComplete()
                    }
                } label: {
                    Text(currentPage < screens.count - 1 ? "Continue" : "Get Started")
                        .font(.headline)
                        .frame(maxWidth: .infinity)
                        .padding()
                        .background(screens[currentPage].color)
                        .foregroundStyle(.white)
                        .clipShape(RoundedRectangle(cornerRadius: 16))
                }
                .padding(.horizontal, 24)
                .padding(.bottom, 48)
            }
        }
    }
}

// TEMPLATE: Standard App Structure
// Every factory-built app follows this structure for consistency
// The builder agent (Kai) uses this as the skeleton

// MARK: - App Entry Point
// @main
// struct {AppName}App: App {
//     @StateObject private var store = StoreManager.shared
//     @AppStorage("hasCompletedOnboarding") private var hasCompletedOnboarding = false
//
//     var body: some Scene {
//         WindowGroup {
//             if !hasCompletedOnboarding {
//                 OnboardingView(screens: onboardingScreens) {
//                     hasCompletedOnboarding = true
//                 }
//             } else {
//                 ContentView()
//                     .environmentObject(store)
//             }
//         }
//     }
// }

// MARK: - Standard File Structure
//
// {AppName}/
// ├── {AppName}App.swift          <- App entry point with onboarding gate
// ├── ContentView.swift           <- Main tab view / navigation
// ├── Info.plist                   <- Permissions, API keys
// │
// ├── Models/
// │   ├── {Model}Model.swift      <- Core data models
// │   └── AppState.swift          <- App-wide state management
// │
// ├── Views/
// │   ├── Home/
// │   │   └── HomeView.swift      <- Primary screen
// │   ├── Features/
// │   │   └── {Feature}View.swift <- One view per core feature
// │   ├── Settings/
// │   │   └── SettingsView.swift  <- Settings + subscription management
// │   └── Shared/
// │       └── Components.swift    <- Reusable UI components
// │
// ├── Services/
// │   ├── {AI}Service.swift       <- AI features (from template, backend per one-pager)
// │   └── StoreManager.swift      <- StoreKit payments (from template)
// │
// ├── Onboarding/
// │   └── OnboardingView.swift    <- 3-5 screen onboarding (from template)
// │
// └── Resources/
//     └── Assets.xcassets         <- App icon, colors, images

// MARK: - Permissions Checklist
// Camera:       NSCameraUsageDescription
// Photos:       NSPhotoLibraryUsageDescription
// Location:     NSLocationWhenInUseUsageDescription
// Health:       NSHealthShareUsageDescription / NSHealthUpdateUsageDescription
// Notifications: UNUserNotificationCenter authorization
// Microphone:   NSMicrophoneUsageDescription

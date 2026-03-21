// TEMPLATE: App Color Tokens
// Consumes Luna's visual_identity.json output — replace hex values with Luna's palette
// Luna outputs dual-mode (light/dark) palettes; each token has a light and dark variant

import SwiftUI

// MARK: - App Color Tokens

extension Color {

    // MARK: Brand
    /// Primary interactive color — buttons, active states, highlights
    /// Luna token: primaryAccent
    static let primaryAccent = Color("primaryAccent")      // e.g. #5B4FE9 / #7B72FF

    /// Supporting accent for secondary actions and decorative elements
    /// Luna token: secondaryAccent
    static let secondaryAccent = Color("secondaryAccent")  // e.g. #FF6B6B / #FF8E8E

    // MARK: Backgrounds
    /// Full-screen background — the canvas everything sits on
    /// Luna token: background
    static let appBackground = Color("background")          // e.g. #FFFFFF / #0F0F13

    /// Elevated surface: cards, sheets, modal backgrounds
    /// Luna token: surfacePrimary
    static let surfacePrimary = Color("surfacePrimary")    // e.g. #F5F5F7 / #1C1C22

    /// Inset surface: rows inside cards, nested containers
    /// Luna token: surfaceSecondary
    static let surfaceSecondary = Color("surfaceSecondary") // e.g. #EBEBF0 / #28282F

    // MARK: Text
    /// High-contrast body text
    /// Luna token: textPrimary
    static let textPrimary = Color("textPrimary")          // e.g. #0A0A0F / #F2F2F7

    /// Supporting labels, subtitles
    /// Luna token: textSecondary
    static let textSecondary = Color("textSecondary")      // e.g. #3C3C43 / #EBEBF5

    /// De-emphasised metadata, placeholders, captions
    /// Luna token: textMuted
    static let textMuted = Color("textMuted")              // e.g. #8E8E93 / #636366
}

// MARK: - Asset Catalog Setup Instructions
//
// 1. In Xcode, open Assets.xcassets
// 2. Create a new Color Set for each token above
// 3. Name each Color Set exactly as the string passed to Color("...")
// 4. Set Appearances to "Any, Dark"
// 5. Paste Luna's hex values for Light (Any) and Dark appearances
//
// Luna visual_identity.json shape (for reference):
// {
//   "palette": {
//     "primaryAccent":    { "light": "#5B4FE9", "dark": "#7B72FF" },
//     "secondaryAccent":  { "light": "#FF6B6B", "dark": "#FF8E8E" },
//     "background":       { "light": "#FFFFFF", "dark": "#0F0F13" },
//     "surfacePrimary":   { "light": "#F5F5F7", "dark": "#1C1C22" },
//     "surfaceSecondary": { "light": "#EBEBF0", "dark": "#28282F" },
//     "textPrimary":      { "light": "#0A0A0F", "dark": "#F2F2F7" },
//     "textSecondary":    { "light": "#3C3C43", "dark": "#EBEBF5" },
//     "textMuted":        { "light": "#8E8E93", "dark": "#636366" }
//   }
// }

// MARK: - Usage Examples
//
// Text("Hello")
//     .foregroundStyle(.textPrimary)
//
// RoundedRectangle(cornerRadius: 12)
//     .fill(.surfacePrimary)
//
// Button("Upgrade") { ... }
//     .background(.primaryAccent)
//     .foregroundStyle(.white)

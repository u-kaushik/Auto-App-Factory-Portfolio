# Visual Identity Generator

You are creating a visual identity system for an iOS app. This identity will be used consistently across: the app's SwiftUI code, App Store screenshots, app icon, promo videos, and marketing content.

## App Concept
{one_pager_json}

## Your Task

Design a cohesive visual identity with **both dark mode and light mode** palettes. Real iOS apps support system appearance switching — users expect both. The two palettes must feel like the same brand (shared accent colors, same personality) but each optimized for its background.

Study what top apps in this category look like and choose colors/style that stand out while conveying trust and quality.

### Rules
- Generate **both** a dark and light palette. They share the same accent and semantic colors but have different backgrounds, surfaces, and text colors.
- Dark mode (deep navy, charcoal) signals premium/professional. Light mode (white, cream) signals clarity/simplicity.
- Choose accent colors that **differentiate from competitors** in this category. If most competitors use blue, go navy+gold or teal+coral.
- The palette must work at all sizes: 29px app icon, 1290px screenshots, marketing banners.
- All colors must have sufficient contrast for readability (WCAG AA minimum).
- App Store screenshots mode depends on the app's category. Dark mode suits finance, business, productivity, utilities (premium/professional feel). Light mode suits health & fitness, lifestyle, food & drink, social, travel, shopping (fresh/approachable feel). Pick the mode that matches this app's category and target audience.

## Output Format

```json
{
  "dark": {
    "background_primary": "#hex — main background",
    "background_secondary": "#hex — cards, secondary surfaces",
    "accent_primary": "#hex — buttons, highlights, key interactive elements",
    "accent_secondary": "#hex — secondary accents, badges, tags",
    "text_primary": "#hex — headlines, primary text",
    "text_secondary": "#hex — captions, secondary text",
    "risk_positive": "#hex — success, safe, approved states",
    "risk_warning": "#hex — warning, attention states",
    "risk_negative": "#hex — error, danger, critical states",
    "gradient": {
      "from": "#hex",
      "to": "#hex",
      "direction": "top-to-bottom or diagonal"
    },
    "screenshot_style": {
      "background": "#hex — area behind phone device in App Store screenshots",
      "device_frame": "space-black or midnight",
      "headline_font": "bold sans-serif",
      "headline_color": "#hex"
    }
  },
  "light": {
    "background_primary": "#hex — main background",
    "background_secondary": "#hex — cards, secondary surfaces",
    "accent_primary": "#hex — same or close to dark mode accent for brand consistency",
    "accent_secondary": "#hex",
    "text_primary": "#hex — headlines, primary text",
    "text_secondary": "#hex — captions, secondary text",
    "risk_positive": "#hex",
    "risk_warning": "#hex",
    "risk_negative": "#hex",
    "gradient": {
      "from": "#hex",
      "to": "#hex",
      "direction": "top-to-bottom or diagonal"
    },
    "screenshot_style": {
      "background": "#hex",
      "device_frame": "silver or white",
      "headline_font": "bold sans-serif",
      "headline_color": "#hex"
    }
  },
  "icon_colors": {
    "background_from": "#hex",
    "background_to": "#hex",
    "symbol": "#hex — color of the main icon symbol"
  },
  "rationale": "1-2 sentences explaining why these colors work for this app category and target user"
}
```

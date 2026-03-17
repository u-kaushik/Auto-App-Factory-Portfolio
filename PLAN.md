# Autonomous App Factory — Development Plan

## Current Status (March 2026)

**Focus**: Ship ClauseGuard to the App Store as the first end-to-end app.

### Pipeline (operational on VPS)
```
Queue → Research (Sola) → Ideation (Archie) → Visual Identity (Luna)
  → Build (Kai/Opus) → Review (Iris/Codex)
    ├─ Pass → App Store Prep (Echo)
    │    → Promo Video (Grace) → Marketing (Echo) → Content Production (Grace) → Shipped
    ├─ Fail (< 10 attempts) → Back to Build
    └─ Fail (≥ 10 attempts) → Human Review (Utkarsh)
```

### ClauseGuard (lead app)
- CI: **green** — builds on macos-15 with Xcode 16, XcodeGen
- Visual identity: branded navy/blue/amber palette
- Screenshots: 6 App Store screenshots (research-driven, VI-branded)
- Icon: 1024px generated from VI palette
- App Store listing: full copy from Echo (name, subtitle, description, keywords)
- Archive + TestFlight workflow: **written**, waiting on Apple Developer membership

### All Apps (20 total)
- 8 apps backfilled with visual identity + branded screenshots + icons
- ClauseGuard: only app with complete build-review cycle
- Others: at various pipeline stages (research → monetization)

---

## Blocked: Apple Developer Membership

Purchased Friday evening (Order W1376829344, utkarshfk@icloud.com). Status: **Pending** (up to 48h processing).

Once activated, we need:
1. **Team ID** from developer.apple.com/account
2. **Distribution Certificate** — create in Keychain Access, upload CSR to Apple
3. **App ID** — register `com.utkarshkaushik.clauseguard`
4. **Provisioning Profile** — App Store distribution profile for ClauseGuard
5. **App Store Connect API Key** — for automated TestFlight uploads
6. **GitHub Secrets** — store all above as repo secrets:
   - `APPLE_TEAM_ID`, `DISTRIBUTION_CERT_P12`, `DISTRIBUTION_CERT_PASS`
   - `PROVISIONING_PROFILE`, `APP_STORE_CONNECT_KEY`, `ASC_KEY_ID`, `ASC_ISSUER_ID`

Then: push to main → CI builds → archives → uploads to TestFlight automatically.

---

## What's Built

### Core
- Orchestrator: scheduler, dispatcher, project manager, queue, phase transitions
- 12 agents: research, ideation, visual_identity, build, review, monetization, app_store_prep, promo_video, marketing, content_production, devops, product_management
- Session runners: Anthropic API, OpenAI API, Claude CLI (OAuth), Google Gemini
- Image generation: Nano Banana Pro (Gemini 3 Pro Image) + Imagen fallback
- Prompt templates: markdown per phase in `prompts/`
- Swift templates: StoreKit paywall, onboarding, Gemini AI wrapper

### Dashboard (FastAPI + Jinja2 + Alpine.js + Tailwind)
- Live activity feed with agent avatars
- Project detail pages: phase progress, screenshots, VI palette, agent logs
- Lightbox with arrow key navigation for screenshots
- App icon displayed next to project name
- Notification bell for attention items
- Search/sort/filter on projects list
- Idea queue with clickable cards

### Infrastructure
- VPS: Docker (orchestrator + dashboard + caddy), Tailscale
- CI: GitHub Actions macos-15 runner, XcodeGen, compile-error → Issue feedback loop
- Dashboard: https://app-factory.tail005cf9.ts.net

---

## Next Steps (in order)

### Immediate (once Apple membership activates)
1. Create certificates + provisioning profile
2. Set GitHub Secrets on u-kaushik/clauseguard
3. Trigger archive build → TestFlight upload
4. Create App Store Connect listing (upload screenshots, icon, copy)
5. Submit ClauseGuard for App Store review

### After First App Ships
6. Promo video generation (Grace) — currently skipped
7. GTM marketing phase (Echo) — social, ASO
8. Enable pipeline for second app (pick from backfilled 8)
9. Automate App Store Connect listing upload via API

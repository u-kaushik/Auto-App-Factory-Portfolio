# Autonomous App Factory — Development Plan

## Current Status (March 2026)

**Focus**: Ship ClauseGuard to the App Store as the first end-to-end app.

### Pipeline (operational on VPS)
```
Queue → Research (Sola) → Ideation (Archie) → Visual Identity (Luna)
  → Build (Kai/Opus) → Review (Iris/Codex)
    ├─ Pass → Monetization (Penny) → App Store Prep (Echo)
    │    → Promo Video (Grace) → Marketing (Echo) → Content Production (Grace) → Shipped
    ├─ Fail (< 10 attempts) → Back to Build
    └─ Fail (≥ 10 attempts) → Human Review (Utkarsh)
```

### Agent Roster
| Agent | Phase(s) | Role |
|-------|----------|------|
| Sola | research | Market validation, competitor intel, revenue proof |
| Archie | ideation | Architecture, one-pager, feature spec |
| Luna | visual_identity | Brand palette, screenshots, icons, UI/UX |
| Kai | build | Swift/SwiftUI code generation (Opus) |
| Iris | review | Independent code review (Codex) |
| Penny | monetization, finance | Paywall strategy, financial tracking |
| Echo | app_store_prep, marketing | Copywriting — App Store listing, GTM launch plans, slide text |
| Grace | promo_video, content_production | Video/image production — slideshows, promo videos |
| Dash | devops | Channel deployment, Postiz auto-posting |
| Quinn | product_management | Sprint planning, backlog |

### ClauseGuard (lead app)
- CI: **green** — builds on macos-15 with Xcode 16, XcodeGen
- Visual identity: branded navy/blue/amber palette
- Screenshots: 6 App Store screenshots (research-driven, VI-branded)
- Icon: 1024px generated from VI palette
- App Store listing: full copy from Echo (name, subtitle, description, keywords)
- Archive + TestFlight workflow: **written**, waiting on Apple Developer membership
- Current phase: `review` (6 critical issues — wrong AI backend, API key exposure, etc.)

### All Apps (20 total)
- 8 apps backfilled with visual identity + branded screenshots + icons
- ClauseGuard: only app with complete build-review cycle
- Others: at various pipeline stages (research → monetization)

---

## TikTok Slideshow Pipeline (NEW)

### Architecture
```
Echo (marketing.json)                Grace (content_production)
  └── launch_plan.posts[]              └── For each slideshow post:
        └── slides: [                       1. Generate text-free bg via Nano Banana
              {type, headline, subtext}     2. composite_slide() via Pillow (Inter Bold)
            ]                               3. Save 6 PNGs per slideshow
                                            4. Seed post_queue with status: pending
                                                    ↓
                                    Dashboard /gtm page
                                      ├── Review slideshows (lightbox)
                                      ├── Approve → status: approved
                                      ├── "Send to Postiz" → status: scheduled
                                      └── Manual analytics entry (views/likes/comments/shares)
                                                    ↓
                                    Postiz Scheduler (every 30 min, feature-flagged)
                                      └── Upload images → create post → status: posted
```

### Key Components
- **Slideshow builder** (`tools/slideshow_builder.py`): Pillow text compositing on AI-generated backgrounds. 1024x1536 portrait, Inter Bold font, hook/value/CTA slide types, navigation dots.
- **Echo's marketing prompt** (`prompts/marketing.md`): Outputs `slides[]` array per post with type/headline/subtext. Default format is `slideshow` for TikTok.
- **Grace's content production** (`agents/content_production.py`): Generates text-free backgrounds via Nano Banana, overlays text via slideshow builder, saves to `content/` dir.
- **Postiz client** (`tools/postiz_client.py`): Auto-posts approved slideshows. Rate-limited to 3 posts per tick, 2hr spacing. Feature-flagged via `POSTIZ_ENABLED`.
- **Analytics tracking**: Manual entry on GTM page. Engagement rate badges (green >5%, yellow 2-5%, red <2%).

### Slide Structure (6 per TikTok post)
1. **Hook** (96px): Problem/curiosity/shock — grabs attention
2. **Value** (72px + 42px subtext): Benefits, not features, punchy text
3. **Value**: Second benefit
4. **Value**: Third benefit / social proof
5. **Value**: Fourth benefit
6. **CTA** (84px): Download / link in bio

---

## TrendSpy Engine (NEW)

### What It Does
Scrapes trending TikTok videos, analyzes their patterns (hooks, formats, pacing), and feeds insights back to Echo for better marketing copy.

### Components
- **Backends** (`trend_spy/backends.py`): Apify TikTok scraper, with health monitoring and fallback
- **Collector** (`trend_spy/collector.py`): Orchestrates scraping → quality filtering → oEmbed → storage → analysis
- **Analyzer** (`trend_spy/analyzer.py`): Claude Haiku vision analysis — extracts hooks, CTAs, pacing, format patterns
- **Patterns** (`trend_spy/patterns.py`): Aggregates analysis into category-level pattern insights
- **Echo Bridge** (`trend_spy/echo_bridge.py`): Injects trend context into Echo's marketing prompt
- **Storage** (`trend_spy/storage.py`): JSON-based storage in `state/tiktok_trends/`

### Category Narrowing
Only scrapes categories relevant to active projects' `app_store_category` (from `one_pager.json`). Maps App Store categories → TrendSpy categories via `APP_STORE_TO_TREND` dict. Falls back to `["productivity", "tech_apps"]`.

### Dashboard
- **Trends page** (`/trends`): Video cards with oEmbed, analysis insights, pattern detection
- Runs on 2-hour schedule via APScheduler
- Quality filters: organic engagement only (no paid/boosted content)

---

## Blocked: Apple Developer Membership

Purchased Friday evening (Order W1376829344, utkarshfk@icloud.com). Status: **Active** (Team ID: 43HDRPSGZ8).

Remaining setup:
1. ~~**Team ID** from developer.apple.com/account~~ → `43HDRPSGZ8`
2. **Distribution Certificate** — create in Keychain Access, upload CSR to Apple
3. **App ID** — register `com.utkarshkaushik.clauseguard`
4. **Provisioning Profile** — App Store distribution profile for ClauseGuard
5. **App Store Connect API Key** — for automated TestFlight uploads
6. **GitHub Secrets** — store all above as repo secrets

Then: push to main → CI builds → archives → uploads to TestFlight automatically.

---

## What's Built

### Core
- Orchestrator: scheduler, dispatcher, project manager, queue, phase transitions
- 12 agents: research, ideation, visual_identity, build, review, monetization, app_store_prep, promo_video, marketing, content_production, devops, product_management
- Session runners: Anthropic API, OpenAI API, Claude CLI (OAuth), Google Gemini
- Image generation: Nano Banana Pro (Gemini 3 Pro Image) + Imagen fallback
- Slideshow builder: Pillow text compositing with Inter Bold font
- Prompt templates: markdown per phase in `prompts/`
- Swift templates: StoreKit paywall, onboarding, Gemini AI wrapper

### Dashboard (FastAPI + Jinja2 + Alpine.js + Tailwind)
- **Dashboard** (`/`): Project overview, TrendSpy status, agent activity
- **Projects** (`/projects`): Phase progress, screenshots, VI palette, agent logs
- **GTM** (`/gtm`): Launch plans, post queue, analytics, Postiz integration, ASO keywords
- **Trends** (`/trends`): TikTok trend videos, analysis cards, pattern insights
- **Live Feed** (`/feed`): Real-time agent activity stream
- Lightbox with arrow key navigation for screenshots
- Notification bell for attention items
- Search/sort/filter on projects list

### Infrastructure
- VPS: Docker (orchestrator + dashboard + caddy), Tailscale
- CI: GitHub Actions macos-15 runner, XcodeGen, compile-error → Issue feedback loop
- Dashboard: https://app-factory.tail005cf9.ts.net
- Postiz: https://postiz.kaush.co (personal instance, feature-flagged off for factory)

---

## Next Steps (in order)

### Immediate (once Apple membership activates)
1. Create certificates + provisioning profile
2. Set GitHub Secrets on u-kaushik/clauseguard
3. Trigger archive build → TestFlight upload
4. Create App Store Connect listing (upload screenshots, icon, copy)
5. Submit ClauseGuard for App Store review

### After First App Ships
6. Run Echo → marketing.json with slideshow slides for ClauseGuard
7. Run Grace → generate 7 days of TikTok slideshows
8. Create TikTok marketing account, connect to Postiz
9. Enable `POSTIZ_ENABLED=true` for auto-posting
10. Enable pipeline for second app (pick from backfilled 8)
11. Automate App Store Connect listing upload via API

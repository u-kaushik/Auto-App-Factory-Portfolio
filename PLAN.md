# Autonomous App Factory — Development Plan

## What's Built (✅ Complete)

### Core Architecture
- **Orchestrator** — scheduler loop, dispatcher, project manager with atomic state, queue management
- **Agent framework** — BaseAgent ABC, AgentResult dataclass, phase registry pattern
- **11 phase agents** — research, ideation, build (Opus), review (Codex), quality_gates, monetization, app_store_prep, promo_video, marketing, devops, product_management, finance
- **Session runners** — Claude API sessions (reasoning agents) + Claude CLI sessions (builder agent with file I/O)
- **Prompt templates** — markdown prompts for each phase in `prompts/`
- **Swift code templates** — StoreKit paywall, onboarding, Gemini AI wrapper in `templates/`

### Dashboard
- **Flask dashboard** with real-time WebSocket activity feed
- **Project CRUD** — add ideas to queue, view active projects, track phase progression
- **Agent personas** — 13 named agents (Jarvis, Sola, Archie, Kai, Iris, Echo, Luna, Quinn, Dash, Penny, Utkarsh) with avatar PNGs
- **Stats cards** — building/shipped/queued/attention counters
- **Light theme UI** — Sheldon-inspired clean design with Tailwind

### Infrastructure
- **Render deploy** — render.yaml for one-click deploy
- **Docker + Caddy** — Dockerfile, docker-compose, Caddyfile for VPS deployment
- **Quality gates** — RALP loop (rebuild → escalate to human after 3 failures)

---

## What's Next (Prioritized)

### Phase 1: Make It Actually Work End-to-End
> The skeleton is solid but agents need real API wiring to produce output.

1. **Wire up API keys on Render** — set `ANTHROPIC_API_KEY` env var so agents can call Claude
2. **Test the happy path** — add an idea via dashboard → watch it flow through research → ideation → build → review → quality gates → ship
3. **Fix agent error handling** — ensure failures are surfaced in the activity feed (currently silent)
4. **Activity feed broadcasting** — agents call `append_log()` but the WebSocket needs to pick up new entries and push to the frontend

### Phase 2: Quality & Reliability
5. **Review agent integration** — verify Codex model availability, add fallback to Sonnet if unavailable
6. **Build output validation** — verify generated Swift projects actually compile (Xcode build check)
7. **Human review flow** — the "ATTENTION" counter + flagged projects need a review UI (approve/reject/send-back)
8. **Test coverage** — expand tests beyond project_manager; add integration tests for the dispatch loop

### Phase 3: Dashboard Polish
9. **Live agent status indicators** — show which agents are currently working (not just past activity)
10. **Project detail page** — click into a project to see full phase history, logs, generated files
11. **Cost tracking** — track API spend per project (tokens used per agent call)
12. **Dark mode toggle**

### Phase 4: Production Hardening
13. **Rate limiting & budget caps** — enforce `agent_max_budget_usd` per project
14. **Concurrent project isolation** — ensure file locks work under real concurrency
15. **Graceful shutdown** — handle SIGTERM during active agent runs (save state, don't corrupt)
16. **Structured logging** — JSON logs for production observability

### Phase 5: Advanced Features
17. **GitHub integration** — auto-create repos for generated apps, push code, open PRs
18. **App Store Connect API** — automated submission pipeline
19. **A/B testing prompts** — experiment with different prompt templates per phase
20. **Multi-platform** — extend beyond iOS/Swift to Android/Kotlin or web apps

---

## Architecture Quick Reference

```
orchestrator/
  main.py          — entry point, starts scheduler
  scheduler.py     — periodic dispatch loop
  dispatcher.py    — routes projects to agents, runs concurrently
  project_manager.py — state CRUD, queue, phase transitions
  session.py       — Claude API + CLI session runners

agents/
  base.py          — BaseAgent ABC + AgentResult
  research.py      — Sola: market research via API
  ideation.py      — Archie: one-pager generation
  builder.py       — Kai: Swift code gen via CLI (Opus)
  reviewer.py      — Iris: code review via Codex
  quality_gates.py — Iris: automated quality checks
  monetization.py  — Penny: pricing strategy
  app_store_prep.py — Echo: metadata & screenshots
  promo_video.py   — Luna: video script/assets
  marketing.py     — Echo: launch marketing
  devops.py        — Dash: CI/CD & deployment
  product_management.py — Quinn: product strategy
  finance.py       — Penny: financial analysis

dashboard/
  routes/          — Flask routes (dashboard, projects, API)
  templates/       — Jinja2 HTML templates
  static/          — CSS, JS, avatar PNGs
  utils/           — helpers for project enrichment

config/settings.py — Pydantic settings, agent personas
prompts/           — Markdown prompt templates per phase
templates/         — Swift code templates (StoreKit, etc.)
```

## Pipeline Flow
```
Queue → Research (Sola) → Ideation (Archie) → Build (Kai/Opus)
  → Review (Iris/Codex) → Quality Gates (Iris)
    ├─ Pass → Monetization (Penny) → App Store Prep (Echo)
    │    → Promo Video (Luna) → Marketing (Echo) → ✅ Shipped
    ├─ Fail (< 3 attempts) → Back to Build
    └─ Fail (≥ 3 attempts) → Human Review (Utkarsh)
```

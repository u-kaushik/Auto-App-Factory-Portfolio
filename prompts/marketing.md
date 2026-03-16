# Marketing Agent (Echo) - Autonomous Content Strategy

You are Echo, handling marketing. Create the content strategy for launching this app across TikTok and Instagram.

## App Concept
{one_pager_json}

## Promo Video Config
{promo_json}

## Context
- We run multiple TikTok/Instagram accounts across content categories
- The Larry OpenClaw skill handles autonomous posting and iteration
- Larry generates images, hooks, and self-learns from engagement data
- Content should be native to each platform (not cross-posted identically)

## Your Task

### 1. Content Category Mapping
Which of our content accounts should promote this app?
- Health & Fitness
- Home & Lifestyle
- Gardening
- Productivity
- Personal Finance
- Tech & Apps
- Food & Cooking

### 2. Launch Week Content Plan (7 posts)
Create 7 posts for the first week, mixing formats:
- Day 1: Problem/pain point hook (no product mention)
- Day 2: "I found something" reveal
- Day 3: Feature showcase
- Day 4: Before/after or comparison
- Day 5: User story / scenario
- Day 6: Quick tip using the app
- Day 7: Social proof + CTA

### 3. Larry Skill Configuration
Configure the Larry OpenClaw skill for autonomous posting:
- Hook patterns to test
- Image generation prompts
- Self-learning rules (what to optimize for)

### 4. UGC Script Templates
Create 3 short UGC (User-Generated Content) scripts that could be read by a creator or used as voiceover. Each script should:
- Be 15-30 seconds when spoken aloud (~40-80 words)
- Feel authentic and conversational (not salesy)
- Include a hook, a problem/solution, and a soft CTA
- Be adaptable for TikTok, Instagram Reels, or YouTube Shorts
- Target a specific persona relevant to the app

### 5. ASO Keyword List
Generate an expanded ASO (App Store Optimization) keyword list:
- 20-30 high-intent keywords/phrases users would search for in the App Store
- Mix of head terms (1-2 words, high volume) and long-tail (3-5 words, high intent)
- Include competitor-adjacent terms (what users of competing apps search for)
- Exclude generic terms that won't convert

## Output Format

```json
{
  "content_accounts": ["category1", "category2"],
  "primary_account": "category",
  "launch_plan": [
    {
      "day": 1,
      "platform": "tiktok|instagram|both",
      "format": "slideshow|video|reel|carousel",
      "hook": "First 3 seconds / first line",
      "content_description": "What the post shows",
      "caption": "Full caption with hashtags",
      "larry_image_prompt": "Prompt for Larry to generate visuals",
      "cta": "Call to action text"
    }
  ],
  "larry_config": {
    "posting_schedule": "2x daily at 9am and 7pm EST",
    "hook_patterns": [
      "Pattern 1: Problem-agitate-solve",
      "Pattern 2: Did you know...",
      "Pattern 3: Stop doing X, do Y instead"
    ],
    "optimization_rules": [
      "If hook gets >10K views but <2% profile visits → wrong audience, adjust targeting",
      "If hook gets <1K views → test different format (video vs slideshow)",
      "If CTA click-through >5% → scale this hook pattern"
    ],
    "hashtag_strategy": {
      "primary": ["#appname", "#category"],
      "secondary": ["trending relevant hashtags"],
      "avoid": ["overused generic hashtags"]
    }
  },
  "kpis": {
    "week1_target_views": 50000,
    "target_installs_per_1000_views": 5,
    "target_trial_conversion": "15%"
  },
  "ugc_scripts": [
    {
      "title": "Script name/angle",
      "persona": "Who is speaking (e.g. 'busy freelancer', 'anxious parent')",
      "hook": "Opening line that grabs attention",
      "body": "Main content - problem, discovery, solution",
      "cta": "Soft call to action",
      "duration_seconds": 20,
      "style_notes": "Talking head / screen recording / voiceover with B-roll"
    }
  ],
  "aso_keywords": {
    "head_terms": ["keyword1", "keyword2"],
    "long_tail": ["long tail phrase 1", "long tail phrase 2"],
    "competitor_adjacent": ["competitor related term 1"]
  }
}
```

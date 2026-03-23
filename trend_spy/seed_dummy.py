"""Seed dummy trend data for dashboard preview. Run once, delete after."""

import json
import os
import random
from datetime import datetime, timezone
from pathlib import Path

STATE_DIR = Path("state/tiktok_trends")

CATEGORIES = [
    "health_fitness", "home_lifestyle", "productivity",
    "personal_finance", "tech_apps", "food_cooking", "gardening",
]

HOOK_STYLES = ["problem-agitate", "did-you-know", "pov", "question", "shock-value", "before-after", "listicle"]
VISUAL_FORMATS = ["talking_head", "green_screen", "b_roll_montage", "slideshow", "screen_recording", "split_screen"]
CTA_STYLES = ["follow_for_more", "link_in_bio", "comment_below", "save_this", "share_with_friend", "none"]
AESTHETICS = ["clean_minimal", "bold_colorful", "dark_moody", "warm_cozy", "high_contrast", "pastel_soft"]
EDITING_PACES = ["fast", "medium", "slow"]
TEXT_PLACEMENTS = ["center", "top_third", "bottom_third", "mixed"]

# Realistic dummy video data per category
SAMPLE_VIDEOS = {
    "health_fitness": [
        {"desc": "3 stretches that fixed my back pain in 2 weeks #backpain #posture #wellness", "author": "dr.spine.fix", "followers": 245000},
        {"desc": "POV: you finally tried cold plunging and now you're addicted #coldplunge #biohacking", "author": "ice.wellness", "followers": 89000},
        {"desc": "Stop doing crunches. Do THIS instead for visible abs #abs #workout #gym", "author": "fitcoach.mike", "followers": 520000},
        {"desc": "The morning routine that helped me lose 30lbs #weightloss #morningroutine", "author": "healthy.habits.daily", "followers": 312000},
        {"desc": "Why walking 10K steps is overrated (and what to do instead) #fitness #health", "author": "scienceofsport", "followers": 178000},
    ],
    "productivity": [
        {"desc": "This Notion template replaced 5 other apps for me #notion #productivity #organized", "author": "template.king", "followers": 430000},
        {"desc": "The 2-minute rule changed my life. Here's how #productivity #habits #mindset", "author": "atomic.habits.daily", "followers": 890000},
        {"desc": "Stop multitasking. Your brain literally can't. #focus #deepwork #tips", "author": "neuro.productivity", "followers": 156000},
        {"desc": "How I study 8 hours without burnout (science-backed) #study #focus #student", "author": "study.with.jess", "followers": 670000},
        {"desc": "My entire workflow runs on ONE app. Changed everything. #apps #workflow", "author": "techminimalist", "followers": 234000},
    ],
    "personal_finance": [
        {"desc": "I saved £10K in 6 months on a £30K salary. Here's exactly how #savings #money", "author": "budget.brit", "followers": 345000},
        {"desc": "3 investments I wish I started at 20 #investing #personalfinance #money", "author": "money.with.mark", "followers": 567000},
        {"desc": "The latte factor is a MYTH. Here's what actually drains your money #finance", "author": "honest.finance", "followers": 234000},
        {"desc": "How to negotiate your salary (word for word script) #career #salary #tips", "author": "corporate.queen", "followers": 890000},
        {"desc": "Side hustles that actually pay in 2026 #sidehustle #money #income", "author": "hustle.reality", "followers": 412000},
    ],
    "tech_apps": [
        {"desc": "This AI app just replaced my entire creative team #ai #apps #tech", "author": "ai.insider", "followers": 780000},
        {"desc": "5 iPhone settings you need to change RIGHT NOW #iphone #tips #tech", "author": "phone.hacks", "followers": 1200000},
        {"desc": "I built an app in 24 hours with AI. Here's what happened #coding #ai #startup", "author": "dev.stories", "followers": 156000},
        {"desc": "Stop paying for VPN. Use this free alternative instead #vpn #privacy #tech", "author": "cyber.safety", "followers": 345000},
        {"desc": "The app that's replacing TikTok for Gen Z #apps #socialmedia #trend", "author": "app.detective", "followers": 234000},
    ],
    "home_lifestyle": [
        {"desc": "This £20 Amazon find made my flat look 10x more expensive #homedecor #amazon", "author": "cozy.corner.uk", "followers": 456000},
        {"desc": "How I organized my entire kitchen in one weekend #organization #kitchen #clean", "author": "tidy.with.tara", "followers": 234000},
        {"desc": "3 plants that are basically impossible to kill #plants #houseplants #beginner", "author": "plant.dad.uk", "followers": 189000},
        {"desc": "The cleaning hack that went viral for a reason #cleaning #hacks #satisfying", "author": "clean.queen", "followers": 890000},
        {"desc": "Small bedroom? These 5 tricks make it feel twice as big #smallspace #decor", "author": "small.space.magic", "followers": 345000},
    ],
    "food_cooking": [
        {"desc": "This 15-minute dinner changed my weeknight game forever #recipe #easy #dinner", "author": "quick.chef", "followers": 567000},
        {"desc": "The viral baked oats recipe but actually good #bakedoats #breakfast #viral", "author": "oat.obsessed", "followers": 234000},
        {"desc": "I tested every air fryer hack on TikTok. Only 3 actually work #airfryer #cooking", "author": "kitchen.scientist", "followers": 890000},
        {"desc": "Meal prep for the entire week in 2 hours (with shopping list) #mealprep #budget", "author": "prep.with.pete", "followers": 345000},
        {"desc": "Why your pasta tastes bland (and the fix is SO simple) #pasta #cooking #tips", "author": "italian.nonna.uk", "followers": 678000},
    ],
    "gardening": [
        {"desc": "March garden jobs that will transform your summer harvest #gardening #spring", "author": "allotment.life", "followers": 189000},
        {"desc": "I grew £500 worth of veg from a £10 seed haul #growyourown #budget #garden", "author": "thrifty.gardener", "followers": 234000},
        {"desc": "The no-dig method explained in 60 seconds #nodig #gardening #organic", "author": "dig.no.more", "followers": 156000},
        {"desc": "5 flowers that attract pollinators like CRAZY #bees #flowers #wildlife", "author": "bee.friendly.garden", "followers": 345000},
        {"desc": "Beginner's guide to composting (it's easier than you think) #compost #garden", "author": "compost.coach", "followers": 123000},
    ],
}

def _random_video(cat: str, idx: int) -> dict:
    sample = SAMPLE_VIDEOS[cat][idx % len(SAMPLE_VIDEOS[cat])]
    views = random.randint(50_000, 5_000_000)
    likes = int(views * random.uniform(0.05, 0.20))
    shares = int(views * random.uniform(0.005, 0.03))
    comments = int(views * random.uniform(0.005, 0.02))
    vid_id = f"dummy_{cat}_{idx}_{random.randint(1000,9999)}"

    return {
        "video_id": vid_id,
        "url": f"https://www.tiktok.com/@{sample['author']}/video/{random.randint(7300000000000000000, 7399999999999999999)}",
        "author": sample["author"],
        "author_followers": sample["followers"],
        "description": sample["desc"],
        "hashtags": [t.strip("#") for t in sample["desc"].split() if t.startswith("#")],
        "sound_name": random.choice(["original sound", "Aesthetic Vibes", "Chill Beats", "Motivational", "Trending Audio 2026"]),
        "sound_author": sample["author"],
        "views": views,
        "likes": likes,
        "shares": shares,
        "comments": comments,
        "created_at": "2026-03-15T12:00:00+00:00",
        "scraped_at": datetime.now(timezone.utc).isoformat(),
        "duration_seconds": random.randint(15, 90),
        "category": cat,
        "engagement_rate": round((likes + comments + shares) / max(views, 1), 4),
        "oembed_html": "",
    }


def _random_analysis(vid_id: str) -> dict:
    return {
        "video_id": vid_id,
        "analyzed_at": datetime.now(timezone.utc).isoformat(),
        "frames_analyzed": random.randint(4, 8),
        "hook_style": random.choice(HOOK_STYLES),
        "hook_text": random.choice([
            "Stop scrolling if you...",
            "Nobody talks about this but...",
            "POV: you just discovered...",
            "3 things I wish I knew sooner",
            "This changed everything for me",
            "Wait for it...",
        ]),
        "visual_format": random.choice(VISUAL_FORMATS),
        "text_overlays": [
            random.choice(["Step 1:", "Did you know?", "Watch this!", "Game changer", "Must try"]),
            random.choice(["Link in bio", "Follow for more", "Save this", "Comment YES"]),
        ],
        "text_placement": random.choice(TEXT_PLACEMENTS),
        "scene_count": random.randint(2, 8),
        "editing_pace": random.choice(EDITING_PACES),
        "cta_style": random.choice(CTA_STYLES),
        "cta_placement": random.choice(["end_card", "text_overlay", "verbal_implied"]),
        "color_palette": random.sample(["#FF6B6B", "#4ECDC4", "#45B7D1", "#96CEB4", "#FFEAA7", "#DDA0DD", "#2C3E50", "#E74C3C", "#F39C12", "#1ABC9C"], 4),
        "aesthetic": random.choice(AESTHETICS),
        "overall_strategy": random.choice([
            "Hook with relatable pain point, demonstrate solution with fast cuts, end with save CTA",
            "Educational listicle with text overlays, clean aesthetic, follow for more CTA",
            "POV format with green screen, high energy editing, engagement bait in comments",
            "Before/after transformation, satisfying b-roll, link in bio monetization",
            "Question hook, talking head with b-roll inserts, share-with-friend CTA",
        ]),
        "transcript": random.choice([
            "Stop what you're doing. I need to tell you about something that completely changed how I approach this. Three weeks ago I was struggling with the same thing you are right now. Then I found this method and everything clicked.",
            "Okay so this is going to sound crazy but hear me out. I've been testing this for the past month and the results speak for themselves. Let me walk you through exactly what I did step by step.",
            "If you're still doing it the old way you're wasting so much time. Here's what the pros actually do and nobody talks about it. First thing, stop overcomplicating it. Second, focus on this one thing.",
            "POV you just discovered the hack that everyone's been sleeping on. I'm going to show you exactly how it works and why it's so effective. Save this because you're going to want to come back to it.",
            "",  # some videos have no voiceover (music only)
        ]),
        "transcript_summary": random.choice([
            "Hook with personal story, walk through method, CTA to save",
            "Bold claim, proof through results, step-by-step walkthrough",
            "Relatable pain point, simple solution, authority positioning",
            "",
        ]),
        "confidence": round(random.uniform(0.7, 0.95), 2),
    }


def _random_patterns(cat: str) -> dict:
    hook_styles = random.sample(HOOK_STYLES, 4)
    visual_formats = random.sample(VISUAL_FORMATS, 3)
    cta_styles = random.sample(CTA_STYLES, 3)
    return {
        "week": "2026-W11",
        "category": cat,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "top_hook_styles": [{"style": s, "pct": round(random.uniform(10, 40), 1)} for s in hook_styles],
        "top_visual_formats": [{"format": f, "pct": round(random.uniform(15, 45), 1)} for f in visual_formats],
        "top_cta_styles": [{"style": s, "pct": round(random.uniform(10, 35), 1)} for s in cta_styles],
        "trending_aesthetics": random.sample(AESTHETICS, 3),
        "summary": f"In {cat.replace('_', ' ')}, problem-agitate hooks dominate at 35% of viral content. "
                   f"Talking head with text overlays is the winning format. "
                   f"Save-this CTAs are outperforming link-in-bio by 2x engagement.",
        "actionable_insights": [
            "Lead with a pain point in the first 1.5 seconds",
            "Use large, bold text overlays — they get 40% more saves",
            "Keep videos under 45 seconds for maximum completion rate",
            "End with a question CTA to boost comments by 3x",
        ],
    }


def seed():
    today = "2026-03-16"
    now = datetime.now(timezone.utc).isoformat()

    for cat in CATEGORIES:
        # Category snapshot with 5 videos
        videos = [_random_video(cat, i) for i in range(5)]
        snapshot = {
            "category": cat,
            "date": today,
            "scraped_at": now,
            "videos": videos,
            "top_hashtags": [{"tag": t, "count": random.randint(2, 5)} for t in
                            list({h for v in videos for h in v["hashtags"]})[:10]],
            "top_sounds": [{"name": "original sound", "author": videos[0]["author"]},
                          {"name": "Trending Audio 2026", "author": "trending.sounds"}],
        }
        cat_dir = STATE_DIR / cat
        cat_dir.mkdir(parents=True, exist_ok=True)
        with open(cat_dir / f"{today}.json", "w") as f:
            json.dump(snapshot, f, indent=2)

        # Analysis for each video
        analysis_dir = STATE_DIR / "analysis"
        analysis_dir.mkdir(parents=True, exist_ok=True)
        for v in videos:
            analysis = _random_analysis(v["video_id"])
            with open(analysis_dir / f"{v['video_id']}.json", "w") as f:
                json.dump(analysis, f, indent=2)

        # Weekly patterns
        pat_dir = STATE_DIR / "patterns"
        pat_dir.mkdir(parents=True, exist_ok=True)
        patterns = _random_patterns(cat)
        with open(pat_dir / f"{cat}_2026-W11.json", "w") as f:
            json.dump(patterns, f, indent=2)

    # Index
    index = {
        "last_run": now,
        "last_run_status": "success",
        "categories": CATEGORIES,
        "total_videos_tracked": 35,
        "total_analyzed": 35,
        "runs_today": 1,
        "daily_cost_usd": 0.31,
    }
    with open(STATE_DIR / "index.json", "w") as f:
        json.dump(index, f, indent=2)

    print(f"Seeded {len(CATEGORIES)} categories x 5 videos = 35 dummy videos + analyses + patterns")


if __name__ == "__main__":
    seed()

"""Phase 9: Marketing agent (Echo) - autonomous content strategy with Larry integration.

Creates a 7-day launch content plan across TikTok/Instagram accounts.
Configures the Larry OpenClaw skill for autonomous posting and self-learning.
"""

import json
import logging

from agents.base import AgentResult, BaseAgent
from config.settings import settings
from orchestrator.dispatcher import register_agent
from orchestrator.session import load_prompt_template, run_api_session

logger = logging.getLogger(__name__)


class MarketingAgent(BaseAgent):
    phase_name = "marketing"
    model = settings.routing_model  # Sonnet for content strategy

    async def execute(self) -> AgentResult:
        self.log("Echo creating marketing launch plan")

        # Load one-pager
        op_path = settings.outputs_dir / self.project.id / "one_pager.json"
        if not op_path.exists():
            return AgentResult(success=False, error="No one-pager found")

        with open(op_path) as f:
            one_pager = json.load(f)

        # Load promo video config
        promo_path = settings.outputs_dir / self.project.id / "promo_video.json"
        promo_data = {}
        if promo_path.exists():
            try:
                with open(promo_path) as f:
                    promo_data = json.load(f)
            except (json.JSONDecodeError, IOError):
                pass

        # Load research data (competitor marketing intel from Sola)
        research_path = settings.outputs_dir / self.project.id / "research.json"
        research_data = {}
        if research_path.exists():
            try:
                with open(research_path) as f:
                    research_data = json.load(f)
            except (json.JSONDecodeError, IOError):
                pass

        # Build competitor intel section from research
        competitor_intel = ""
        if isinstance(research_data, dict):
            apps = research_data.get("existing_apps", [])
            if apps:
                lines = ["## Competitor Marketing Intelligence (from Sola's research)\n"]
                lines.append("These are the revenue-proven competitors. Study their tactics and adapt.\n")
                for app in apps:
                    name = app.get("name", "Unknown")
                    mrr = app.get("estimated_mrr", "unknown")
                    tiktok = app.get("tiktok_marketing", "")
                    weaknesses = app.get("weaknesses", [])
                    lines.append(f"### {name} (~{mrr} MRR)")
                    if tiktok:
                        lines.append(f"- **Their TikTok strategy**: {tiktok}")
                    if weaknesses:
                        lines.append(f"- **User complaints**: {', '.join(weaknesses[:3])}")
                    lines.append("")
                competitor_intel = "\n".join(lines)

        # Load prompt template
        template = load_prompt_template("marketing")
        if not template:
            return AgentResult(success=False, error="Marketing prompt not found")

        # Inject trend intelligence if available
        try:
            from trend_spy.echo_bridge import get_trend_context_for_echo

            trend_context = get_trend_context_for_echo()
        except Exception:
            trend_context = ""

        prompt = (
            template
            .replace("{one_pager_json}", json.dumps(one_pager, indent=2))
            .replace("{promo_json}", json.dumps(promo_data, indent=2))
            .replace("{competitor_intel}", competitor_intel)
            .replace("{trend_context}", trend_context)
        )

        self.log("Generating 7-day launch plan and Larry skill config")

        try:
            response = await run_api_session(
                prompt=prompt,
                model=self.model,
                max_tokens=4096,
                timeout=settings.agent_routing_timeout_seconds,
            )
        except Exception as e:
            return AgentResult(success=False, error=f"Marketing API call failed: {e}")

        self.log_cost("Echo marketing")

        # Parse response
        marketing_data = self.parse_ai_json(response, expected_key="launch_plan")

        # Save output
        output_path = settings.outputs_dir / self.project.id / "marketing.json"
        with open(output_path, "w") as f:
            json.dump(marketing_data, f, indent=2)

        accounts = marketing_data.get("content_accounts", [])
        posts = marketing_data.get("launch_plan", [])
        self.log(
            f"Marketing plan ready: {len(posts)} posts across "
            f"{len(accounts)} content accounts | Larry config generated"
        )

        return AgentResult(
            success=True,
            next_phase="content_production",
            artifacts=[str(output_path)],
        )


register_agent("marketing", MarketingAgent)

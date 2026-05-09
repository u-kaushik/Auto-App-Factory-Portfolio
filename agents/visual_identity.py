"""Phase 3: Visual Identity agent (Luna) - brand color palette for consistent assets.

Runs after ideation and before build. Generates a dual-mode (dark + light) color
palette that flows into:
- Kai's SwiftUI build (theme tokens, accent colors)
- App Store screenshots (promo_video agent)
- App icon generation
- Marketing content production
"""

import json
import logging

from agents.base import AgentResult, BaseAgent
from config.settings import settings
from orchestrator.dispatcher import register_agent
from orchestrator.session import load_prompt_template, run_api_session

logger = logging.getLogger(__name__)


class VisualIdentityAgent(BaseAgent):
    phase_name = "visual_identity"
    model = settings.routing_model  # Sonnet — creative but fast

    async def execute(self) -> AgentResult:
        self.log("Luna designing visual identity palette")

        # Load one-pager
        op_path = settings.outputs_dir / self.project.id / "one_pager.json"
        if not op_path.exists():
            return AgentResult(success=False, error="No one-pager found")

        with open(op_path) as f:
            one_pager = json.load(f)

        # Load prompt template
        template = load_prompt_template("visual_identity")
        if not template:
            return AgentResult(success=False, error="Visual identity prompt not found")

        prompt = template.replace("{one_pager_json}", json.dumps(one_pager, indent=2))

        self.log("Analyzing category and competitors for color differentiation")

        try:
            response = await run_api_session(
                prompt=prompt,
                model=self.model,
                max_tokens=4096,
                timeout=settings.agent_routing_timeout_seconds,
            )
        except Exception as e:
            return AgentResult(success=False, error=f"Visual identity API call failed: {e}")

        self.log_cost("Luna visual identity")

        # Parse response
        vi_data = self.parse_ai_json(response, expected_key="dark")

        # Save output
        output_path = settings.outputs_dir / self.project.id / "visual_identity.json"
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, "w") as f:
            json.dump(vi_data, f, indent=2)

        # Log summary
        dark = vi_data.get("dark", {})
        light = vi_data.get("light", {})
        accent = dark.get("accent_primary", light.get("accent_primary", "?"))
        rationale = vi_data.get("rationale", "")[:80]
        self.log(
            f"Visual identity ready: accent {accent} | "
            f"dark={'yes' if dark else 'no'} light={'yes' if light else 'no'} | "
            f"{rationale}..."
        )

        return AgentResult(
            success=True,
            next_phase="validation",
            artifacts=[str(output_path)],
        )


register_agent("visual_identity", VisualIdentityAgent)

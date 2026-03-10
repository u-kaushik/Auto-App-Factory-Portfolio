"""Phase 1: Research agent (Sola) - scans for pain points and market opportunities."""

import json
import logging

from agents.base import AgentResult, BaseAgent
from config.settings import settings
from orchestrator.dispatcher import register_agent
from orchestrator.session import load_prompt_template, run_api_session

logger = logging.getLogger(__name__)


class ResearchAgent(BaseAgent):
    phase_name = "research"
    model = settings.routing_model

    async def execute(self) -> AgentResult:
        self.log("Sola starting market research")

        # Get the topic from the one-pager's initial research_findings, or use the project name
        topic = self.project.name
        if self.project.one_pager and self.project.one_pager.research_findings:
            topic = self.project.one_pager.research_findings

        # Load and fill the prompt template
        template = load_prompt_template("research")
        if not template:
            return AgentResult(
                success=False,
                error="Research prompt template not found",
            )

        prompt = template.replace("{topic}", topic)

        self.log(f"Topic: {topic}")
        self.log("Scanning pain points, App Store gaps, competitor weaknesses...")
        self.log("Calling Claude — deep research in progress, updates every 10s...")

        try:
            response = await self.run_with_heartbeat(
                run_api_session(
                    prompt=prompt,
                    model=self.model,
                    max_tokens=4096,
                    timeout=settings.agent_routing_timeout_seconds,
                ),
                message="Sola deep-diving market data",
            )
        except Exception as e:
            return AgentResult(success=False, error=f"API call failed: {e}")

        self.log("Response received — parsing research data...")

        # Try to parse the JSON response
        try:
            # Extract JSON from response (it might be wrapped in markdown code blocks)
            json_str = response
            if "```json" in response:
                json_str = response.split("```json")[1].split("```")[0].strip()
            elif "```" in response:
                json_str = response.split("```")[1].split("```")[0].strip()

            research_data = json.loads(json_str)
        except (json.JSONDecodeError, IndexError):
            self.log("Failed to parse research response as JSON, storing raw", "warning")
            research_data = {"raw_response": response}

        # Save research output
        output_path = settings.outputs_dir / self.project.id / "research.json"
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, "w") as f:
            json.dump(research_data, f, indent=2)

        # Update project state with initial research
        if self.project.one_pager is None:
            from orchestrator.project_manager import OnePager
            self.project.one_pager = OnePager()

        self.project.one_pager.research_findings = json.dumps(research_data)
        if isinstance(research_data, dict):
            pain_points = research_data.get("pain_points", [])
            self.project.one_pager.pain_points = pain_points
            self.project.one_pager.target_user = json.dumps(
                research_data.get("target_user", "")
            )
            self.project.one_pager.technical_feasibility = research_data.get(
                "technical_feasibility", ""
            )
            self.project.one_pager.competitive_landscape = json.dumps(
                research_data.get("existing_apps", [])
            )
            demand = research_data.get("estimated_demand", "")
            competition = research_data.get("competition_level", "")
            concept = research_data.get("recommended_app_concept", "")
            if concept:
                self.log(f"Concept: {concept}")
            if demand and competition:
                self.log(f"Demand: {demand} | Competition: {competition} | Pain points found: {len(pain_points)}")

        self.save_state()
        self.log("Research complete — handing off to Archie for ideation")

        return AgentResult(
            success=True,
            next_phase="ideation",
            artifacts=[str(output_path)],
        )


register_agent("research", ResearchAgent)

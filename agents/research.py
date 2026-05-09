"""Phase 1: Research agent (Sola) - revenue-validated market research.

Sola hunts for revenue-proven app niches, validates demand with 3-tier
evidence, and gates bad ideas before they reach Archie.
"""

import json
import logging

from agents.base import AgentResult, BaseAgent
from config.settings import settings
from orchestrator.dispatcher import register_agent
from orchestrator.session import load_prompt_template, run_research_session

logger = logging.getLogger(__name__)


class ResearchAgent(BaseAgent):
    phase_name = "research"
    model = settings.routing_model

    async def execute(self) -> AgentResult:
        self.log("Sola starting revenue-validated market research")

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
        self.log("Revenue hunting — Acquire.com, Sensor Tower, App Store rankings, proxy calcs...")
        self.log("Calling Claude — deep research in progress, updates every 10s...")

        try:
            response = await self.run_with_heartbeat(
                run_research_session(
                    prompt=prompt,
                    model=self.model,
                    max_tokens=4096,
                    timeout=settings.agent_routing_timeout_seconds,
                    max_searches=10,
                ),
                message="Sola deep-diving market data",
            )
        except Exception as e:
            return AgentResult(success=False, error=f"API call failed: {e}")

        self.log_cost("Sola research")
        self.log("Response received — parsing research data...")

        # Parse the JSON response
        research_data = self.parse_ai_json(response, expected_key="revenue_validation")

        # Save research output
        output_path = settings.outputs_dir / self.project.id / "research.json"
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, "w") as f:
            json.dump(research_data, f, indent=2)

        # ── Revenue gate: reject if no revenue evidence found ──────────
        if isinstance(research_data, dict):
            rev = research_data.get("revenue_validation", {})
            verdict = rev.get("verdict", "unproven")
            demand = research_data.get("estimated_demand", "")
            confidence = rev.get("confidence", "low")
            top_competitor = rev.get("top_competitor", {})
            comp_name = top_competitor.get("name", "unknown") if isinstance(top_competitor, dict) else str(top_competitor)
            comp_mrr = top_competitor.get("estimated_mrr", "unknown") if isinstance(top_competitor, dict) else "unknown"

            self.log(f"Revenue verdict: {verdict} | Confidence: {confidence} | Top competitor: {comp_name} (~{comp_mrr})")

            if verdict == "unproven" or demand == "unproven":
                reason = (
                    f"No revenue evidence found for '{topic}'. "
                    f"Sola could not find any competitor making significant money in this niche. "
                    f"We only build in markets where competitors are already making money."
                )
                self.log(f"REJECTED: {reason}", "warning")
                self.project.errors.append(f"Revenue gate: {reason}")
                self.project.status = "failed"
                self.save_state()
                return AgentResult(
                    success=False,
                    error=f"Revenue gate failed: {reason}",
                )

            self.log(f"Revenue gate PASSED — {verdict} revenue in niche")

        # Update project state with research findings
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
            concept = research_data.get("recommended_app_concept", "")
            if concept:
                self.log(f"Concept: {concept}")

        self.save_state()
        self.log("Research validated — handing off to Archie for architecture")

        return AgentResult(
            success=True,
            next_phase="teardown",
            artifacts=[str(output_path)],
        )


register_agent("research", ResearchAgent)

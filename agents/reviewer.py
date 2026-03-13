"""Phase 4: Review agent (Iris) - Independent code review using Codex 5.3.

Uses a DIFFERENT model than the builder to avoid self-review bias.
Doobie: 'If you get the model who wrote the code to also review it,
it'll have a bias and cut corners.'
"""

import json
import logging
import re

from agents.base import AgentResult, BaseAgent
from config.settings import settings
from orchestrator.dispatcher import register_agent
from orchestrator.session import load_prompt_template, run_api_session

logger = logging.getLogger(__name__)


class ReviewerAgent(BaseAgent):
    phase_name = "review"
    model = settings.review_model  # Codex 5.3 (independent from Opus builder)

    def _collect_code_files(self) -> str:
        """Read all Swift files from the app directory into a single string."""
        app_dir = settings.outputs_dir / self.project.id / "app"
        if not app_dir.exists():
            return ""

        parts = []
        for swift_file in sorted(app_dir.rglob("*.swift")):
            relative = swift_file.relative_to(app_dir)
            content = swift_file.read_text(errors="replace")
            parts.append(f"// === FILE: {relative} ===\n{content}")

        return "\n\n".join(parts)

    async def execute(self) -> AgentResult:
        self.log("Iris starting independent code review")

        # Load one-pager for feature cross-reference
        op_path = settings.outputs_dir / self.project.id / "one_pager.json"
        if not op_path.exists():
            return AgentResult(success=False, error="No one-pager found")

        with open(op_path) as f:
            one_pager = json.load(f)

        # Collect all code files
        code_files = self._collect_code_files()
        if not code_files:
            return AgentResult(success=False, error="No code files found to review")

        # Load prompt template
        template = load_prompt_template("review")
        if not template:
            return AgentResult(success=False, error="Review prompt template not found")

        prompt = (
            template
            .replace("{one_pager_json}", json.dumps(one_pager, indent=2))
            .replace("{code_files}", code_files)
        )

        self.log(f"Reviewing code with {self.model} (independent from builder)")

        try:
            response = await run_api_session(
                prompt=prompt,
                model=self.model,
                max_tokens=4096,
                timeout=settings.agent_routing_timeout_seconds,
            )
        except Exception as e:
            return AgentResult(success=False, error=f"Review API call failed: {e}")

        self.log_cost("Iris review")

        # Parse review response
        review_data = None
        try:
            json_str = response
            if "```json" in response:
                json_str = response.split("```json")[1].split("```")[0].strip()
            elif "```" in response:
                json_str = response.split("```")[1].split("```")[0].strip()

            review_data = json.loads(json_str)
        except (json.JSONDecodeError, IndexError):
            # Try regex extraction for JSON buried in markdown/text
            json_match = re.search(r'\{[\s\S]*"overall_score"[\s\S]*\}', response)
            if json_match:
                try:
                    review_data = json.loads(json_match.group())
                except json.JSONDecodeError:
                    pass

        if review_data is None:
            self.log("Failed to parse review response as JSON — flagging for retry", "warning")
            review_data = {
                "raw_response": response[:2000],
                "overall_score": None,
                "pass": False,
                "parse_failed": True,
                "issues": ["Review AI returned unparseable response — needs retry"],
                "critical_issues": ["Review parse failure — code not actually reviewed"],
            }

        # Save review output
        output_path = settings.outputs_dir / self.project.id / "review.json"
        with open(output_path, "w") as f:
            json.dump(review_data, f, indent=2)

        score = review_data.get("overall_score", 0)
        critical = review_data.get("critical_issues", [])
        missing = review_data.get("missing_features", [])

        self.log(
            f"Review complete: {score}/10 | "
            f"{len(critical)} critical issues | "
            f"{len(missing)} missing features"
        )

        # Always advance to quality gates - they make the pass/fail decision
        return AgentResult(
            success=True,
            next_phase="quality_gates",
            artifacts=[str(output_path)],
        )


register_agent("review", ReviewerAgent)

"""Phase 5: Quality gates (Iris) - 6 automated checks, score/10, RALP logic.

Score >= 8: PASS -> monetization
Score < 8, attempts < 3: RETRY -> back to build with feedback
Score < 8, attempts >= 3: ESCALATE -> flag for human review
"""

import json
import logging

from agents.base import AgentResult, BaseAgent
from config.settings import settings
from orchestrator.dispatcher import register_agent
from orchestrator.project_manager import fail_quality_gate
from orchestrator.session import load_prompt_template, run_api_session

logger = logging.getLogger(__name__)


class QualityGatesAgent(BaseAgent):
    phase_name = "quality_gates"
    model = settings.routing_model  # Sonnet for fast evaluation

    def _collect_code_files(self) -> str:
        """Read all Swift files from the app directory."""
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
        self.log("Iris running quality gates (6 automated checks)")

        # Load one-pager
        op_path = settings.outputs_dir / self.project.id / "one_pager.json"
        if not op_path.exists():
            return AgentResult(success=False, error="No one-pager found")

        with open(op_path) as f:
            one_pager = json.load(f)

        # Load review results
        review_path = settings.outputs_dir / self.project.id / "review.json"
        review_data = {}
        if review_path.exists():
            try:
                with open(review_path) as f:
                    review_data = json.load(f)
            except (json.JSONDecodeError, IOError):
                pass

        # Collect code
        code_files = self._collect_code_files()
        if not code_files:
            return AgentResult(success=False, error="No code files found")

        # Load prompt template
        template = load_prompt_template("quality_gates")
        if not template:
            return AgentResult(success=False, error="Quality gates prompt not found")

        prompt = (
            template
            .replace("{one_pager_json}", json.dumps(one_pager, indent=2))
            .replace("{review_json}", json.dumps(review_data, indent=2))
            .replace("{code_files}", code_files)
        )

        self.log("Running 6 quality checks")

        try:
            response = await run_api_session(
                prompt=prompt,
                model=self.model,
                max_tokens=4096,
                timeout=settings.agent_routing_timeout_seconds,
            )
        except Exception as e:
            return AgentResult(success=False, error=f"Quality gates API call failed: {e}")

        # Parse response
        try:
            json_str = response
            if "```json" in response:
                json_str = response.split("```json")[1].split("```")[0].strip()
            elif "```" in response:
                json_str = response.split("```")[1].split("```")[0].strip()

            qg_data = json.loads(json_str)
        except (json.JSONDecodeError, IndexError):
            self.log("Failed to parse quality gates response", "warning")
            qg_data = {"total_score": 0, "pass": False, "blocking_issues": ["Parse error"]}

        # Save quality gates output
        output_path = settings.outputs_dir / self.project.id / "quality_gates.json"
        with open(output_path, "w") as f:
            json.dump(qg_data, f, indent=2)

        score = qg_data.get("total_score", 0)
        threshold = settings.quality_gate_pass_threshold
        blocking = qg_data.get("blocking_issues", [])

        self.log(f"Quality score: {score}/10 (threshold: {threshold})")

        # Update project quality score
        self.project.quality_score = score
        self.save_state()

        # RALP decision logic
        if score >= threshold:
            self.log(f"PASS - Score {score} >= {threshold}. Advancing to monetization.")
            return AgentResult(
                success=True,
                next_phase="monetization",
                artifacts=[str(output_path)],
            )
        else:
            # Fail - use RALP logic via project_manager
            reasons = blocking or [f"Score {score} below threshold {threshold}"]
            self.log(
                f"FAIL - Score {score} < {threshold}. "
                f"Attempt {self.project.quality_attempts + 1}/{settings.quality_gate_max_attempts}",
                "warning",
            )

            updated = fail_quality_gate(self.project.id, score, reasons)

            if updated.status == "needs_human_review":
                self.log(
                    f"ESCALATE - {settings.quality_gate_max_attempts} failed attempts. "
                    "Flagging for human review.",
                    "warning",
                )
                return AgentResult(
                    success=True,
                    next_phase="needs_human_review",
                    artifacts=[str(output_path)],
                )
            else:
                self.log("RETRY - Sending back to builder with feedback")
                return AgentResult(
                    success=True,
                    next_phase="build",
                    artifacts=[str(output_path)],
                )


register_agent("quality_gates", QualityGatesAgent)

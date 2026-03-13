"""Phase 5: Quality gates (Iris) - 6 automated checks, score/10, RALP logic.

Score >= 8: PASS -> monetization
Score < 8, attempts < 3: RETRY -> back to build with feedback
Score < 8, attempts >= 3: ESCALATE -> flag for human review
"""

import json
import logging
import re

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

        self.log_cost("Iris quality gates")

        # Parse response
        qg_data = None
        try:
            json_str = response
            if "```json" in response:
                json_str = response.split("```json")[1].split("```")[0].strip()
            elif "```" in response:
                json_str = response.split("```")[1].split("```")[0].strip()

            qg_data = json.loads(json_str)
        except (json.JSONDecodeError, IndexError):
            # Try regex extraction for JSON buried in text
            json_match = re.search(r'\{[\s\S]*"total_score"[\s\S]*\}', response)
            if json_match:
                try:
                    qg_data = json.loads(json_match.group())
                except json.JSONDecodeError:
                    pass

        if qg_data is None:
            self.log("Failed to parse quality gates response — forcing retry", "warning")
            qg_data = {
                "total_score": 0,
                "pass": False,
                "parse_failed": True,
                "blocking_issues": ["Quality gates AI returned unparseable response — needs rebuild"],
            }

        # Save quality gates output
        output_path = settings.outputs_dir / self.project.id / "quality_gates.json"
        with open(output_path, "w") as f:
            json.dump(qg_data, f, indent=2)

        score = qg_data.get("total_score", 0) or 0
        threshold = settings.quality_gate_pass_threshold
        blocking = qg_data.get("blocking_issues", [])

        # Sanity check: cross-reference review score to prevent rubber-stamping
        review_score = review_data.get("overall_score")
        if review_score is not None and isinstance(review_score, (int, float)):
            if review_score < 7 and score >= threshold:
                capped = min(score, review_score + 1)
                self.log(
                    f"SANITY CHECK: Review scored {review_score}/10 but QG scored {score}/10. "
                    f"Capping QG score to {capped}.",
                    "warning",
                )
                score = capped
                qg_data["total_score"] = score
                qg_data["sanity_capped"] = True
            # Also flag if review had parse failures
            if review_data.get("parse_failed"):
                self.log("Review had parse failure — QG cannot trust review data, forcing retry", "warning")
                score = 0
                qg_data["total_score"] = 0
                blocking.append("Review data was unparseable — code not actually reviewed")

        self.log(f"Quality score: {score}/10 (threshold: {threshold})")

        # Update project quality score
        self.project.quality_score = score
        self.save_state()

        # RALP decision logic
        if score >= threshold:
            self.log(f"PASS - Score {score} >= {threshold}. Advancing to monetization.")

            # Push quality-approved code to GitHub
            try:
                from orchestrator.github_sync import push_to_github
                app_name = one_pager.get("app_name", self.project.name)
                repo_url = push_to_github(self.project.id, app_name)
                if repo_url:
                    self.log(f"Code pushed to GitHub: {repo_url}")
                    self.project.assets["github_repo"] = repo_url
                    self.save_state()
            except Exception as e:
                self.log(f"GitHub push failed (non-blocking): {e}", "warning")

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

            next_phase = fail_quality_gate(self.project.id, score, reasons)

            if next_phase == "needs_human_review":
                self.log(
                    f"ESCALATE - {settings.quality_gate_max_attempts} failed attempts. "
                    "Flagging for human review.",
                    "warning",
                )
            else:
                self.log("RETRY - Sending back to builder with feedback")

            return AgentResult(
                success=True,
                next_phase=next_phase,
                artifacts=[str(output_path)],
            )


register_agent("quality_gates", QualityGatesAgent)

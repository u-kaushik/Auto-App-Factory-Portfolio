"""Phase 4: Unified review agent (Iris) — single-pass code review + RALP decision.

Replaces the old separate review + quality_gates phases.
Uses Codex (independent from Opus builder) for bias removal.
Makes PASS/FAIL decision directly: zero blocking issues = PASS.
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


class ReviewerAgent(BaseAgent):
    phase_name = "review"
    model = settings.review_model  # Codex — independent from Opus builder for bias removal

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
        self.log("Iris starting unified code review")

        # Load one-pager for feature cross-reference
        op_path = settings.outputs_dir / self.project.id / "one_pager.json"
        if not op_path.exists():
            return AgentResult(success=False, error="No one-pager found")

        with open(op_path) as f:
            one_pager = json.load(f)

        app_name = one_pager.get("app_name", self.project.name)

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

        self.log(f"Reviewing code with {self.model}")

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
        review_data = self._parse_response(response)

        # Save review output
        output_path = settings.outputs_dir / self.project.id / "review.json"
        with open(output_path, "w") as f:
            json.dump(review_data, f, indent=2)

        # If parse failed, force retry
        if review_data.get("parse_failed"):
            self.log("Failed to parse review response — forcing retry", "warning")
            reasons = ["Review AI returned unparseable response — needs rebuild"]
            next_phase = fail_quality_gate(self.project.id, 0, reasons)
            return AgentResult(success=True, next_phase=next_phase, artifacts=[str(output_path)])

        # RALP decision
        verdict = review_data.get("verdict", "FAIL")
        blocking = review_data.get("blocking_issues", [])
        critical = review_data.get("critical_issues", [])
        missing = review_data.get("missing_features", [])

        self.log(
            f"Review complete: {verdict} | "
            f"{len(blocking)} blocking | {len(critical)} critical | "
            f"{len(missing)} missing features"
        )

        # Don't trust a PASS verdict if there are blocking, critical, or missing issues
        if verdict == "PASS" and (blocking or critical or missing):
            self.log("Verdict says PASS but issues exist — overriding to FAIL", "warning")
            verdict = "FAIL"
            review_data["verdict"] = "FAIL"
            review_data["verdict_overridden"] = True
            with open(output_path, "w") as f:
                json.dump(review_data, f, indent=2)

        if verdict == "PASS":
            self.log("PASS — advancing to monetization")

            # Record passing score
            self.project.quality_score = 10.0
            self.project.quality_attempts += 1
            self.save_state()

            # Push quality-approved code to GitHub
            try:
                from orchestrator.github_sync import push_to_github
                repo_url = push_to_github(self.project.id, app_name)
                if repo_url:
                    self.log(f"Code pushed to GitHub: {repo_url}")
                    self.project.assets["github_repo"] = repo_url
                    self.save_state()
            except Exception as e:
                self.log(f"GitHub push failed (non-blocking): {e}", "warning")

            return AgentResult(
                success=True,
                next_phase="app_store_prep",  # monetization now handled by Archie in ideation
                artifacts=[str(output_path)],
            )
        else:
            # FAIL — use RALP retry logic
            reasons = [i.get("issue", str(i)) for i in blocking]
            reasons += [i.get("issue", str(i)) for i in critical]
            reasons += [f"Missing feature: {f}" for f in missing]

            # Compute a rough score: start at 10, deduct 2 per blocker, 1.5 per critical, 1 per missing
            score = max(0.0, 10.0 - len(blocking) * 2.0 - len(critical) * 1.5 - len(missing) * 1.0)

            attempt = self.project.quality_attempts + 1
            max_attempts = settings.quality_gate_max_attempts
            self.log(
                f"FAIL — {len(blocking)} blocking + {len(critical)} critical + "
                f"{len(missing)} missing. Attempt {attempt}/{max_attempts}",
                "warning",
            )

            next_phase = fail_quality_gate(self.project.id, score, reasons)

            if next_phase == "needs_human_review":
                self.log(
                    f"ESCALATE — {max_attempts} failed attempts. Flagging for human review.",
                    "warning",
                )
            else:
                self.log("RETRY — sending back to builder with structured feedback")

            return AgentResult(
                success=True,
                next_phase=next_phase,
                artifacts=[str(output_path)],
            )

    def _parse_response(self, response: str) -> dict:
        """Parse the review JSON response with multiple fallback strategies."""
        # Strategy 1: Direct JSON parse
        try:
            return json.loads(response.strip())
        except json.JSONDecodeError:
            pass

        # Strategy 2: Extract from markdown code block
        try:
            if "```json" in response:
                json_str = response.split("```json")[1].split("```")[0].strip()
                return json.loads(json_str)
            elif "```" in response:
                json_str = response.split("```")[1].split("```")[0].strip()
                return json.loads(json_str)
        except (json.JSONDecodeError, IndexError):
            pass

        # Strategy 3: Regex extraction for JSON with verdict key
        json_match = re.search(r'\{[\s\S]*"verdict"[\s\S]*\}', response)
        if json_match:
            try:
                return json.loads(json_match.group())
            except json.JSONDecodeError:
                pass

        # All strategies failed
        return {
            "raw_response": response[:2000],
            "verdict": "FAIL",
            "parse_failed": True,
            "blocking_issues": [{"file": "N/A", "category": "parse_failure",
                                 "issue": "Review AI returned unparseable response",
                                 "fix": "Rebuild and re-review"}],
            "warnings": [],
            "missing_features": [],
            "summary": "Could not parse review response.",
        }


register_agent("review", ReviewerAgent)

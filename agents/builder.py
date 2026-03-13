"""Phase 3: Builder agent (Kai) - Opus builds the complete Swift/SwiftUI app."""

import json
import logging
from pathlib import Path

from agents.base import AgentResult, BaseAgent
from config.settings import settings
from orchestrator.dispatcher import register_agent
from orchestrator.session import load_prompt_template, run_cli_session

logger = logging.getLogger(__name__)


class BuilderAgent(BaseAgent):
    phase_name = "build"
    model = settings.build_model  # Claude Opus 4.6

    def _load_templates(self) -> dict[str, str]:
        """Load Swift code templates that get injected into the build prompt."""
        templates = {}
        template_dir = settings.templates_dir
        for name in ("storekit_paywall", "onboarding", "gemini_ai_wrapper", "claude_ai_wrapper"):
            path = template_dir / f"{name}.swift"
            if path.exists():
                templates[name] = path.read_text()
            else:
                templates[name] = f"// Template {name} not found"
                self.log(f"Template not found: {path}", "warning")
        return templates

    def _detect_ai_backend(self, one_pager: dict) -> str:
        """Detect which AI backend the one-pager specifies from its apis and features."""
        apis = one_pager.get("technical_requirements", {}).get("apis", [])
        apis_text = " ".join(str(a) for a in apis).lower()

        if "claude" in apis_text or "anthropic" in apis_text:
            return "claude"
        elif "gemini" in apis_text or "google ai" in apis_text:
            return "gemini"
        elif "openai" in apis_text or "gpt" in apis_text:
            return "openai"

        # Also check feature descriptions for AI mentions
        for feature in one_pager.get("core_features", []):
            desc = str(feature.get("description", "")).lower()
            if "claude" in desc or "anthropic" in desc:
                return "claude"
            if "gemini" in desc:
                return "gemini"

        return "none"

    def _gather_feedback(self) -> str:
        """Collect structured feedback from previous review/quality gate failures.

        Returns an explicit numbered fix list so the builder addresses specific issues
        rather than regenerating from scratch.
        """
        feedback_parts = []
        fix_items = []

        # Check for review results from previous attempts
        review_path = settings.outputs_dir / self.project.id / "review.json"
        if review_path.exists():
            try:
                with open(review_path) as f:
                    review = json.load(f)

                review_score = review.get("overall_score", "?")
                feedback_parts.append(f"Previous review score: {review_score}/10")

                for issue in review.get("critical_issues", []):
                    fix_items.append(issue)
                for issue in review.get("issues", []):
                    if issue not in fix_items:
                        fix_items.append(issue)
                for feature in review.get("missing_features", []):
                    fix_items.append(f"Missing feature: {feature}")
            except (json.JSONDecodeError, IOError):
                pass

        # Check for quality gate results
        qg_path = settings.outputs_dir / self.project.id / "quality_gates.json"
        if qg_path.exists():
            try:
                with open(qg_path) as f:
                    qg = json.load(f)

                qg_score = qg.get("total_score", "?")
                feedback_parts.append(f"Quality gate score: {qg_score}/10")

                for issue in qg.get("blocking_issues", []):
                    if issue not in fix_items:
                        fix_items.append(issue)
            except (json.JSONDecodeError, IOError):
                pass

        if fix_items:
            feedback_parts.insert(0,
                "THIS IS A RETRY BUILD. You MUST fix every issue listed below. "
                "Do NOT regenerate from scratch — modify the existing code files.\n"
                "IMPORTANT: The existing Swift files in this directory are from your previous build. "
                "Read them first with the Read tool, then edit only the parts that need fixing."
            )
            feedback_parts.append("\n## MUST FIX — Numbered issues to resolve:")
            for i, issue in enumerate(fix_items, 1):
                feedback_parts.append(f"{i}. {issue}")
            return "\n".join(feedback_parts)

        if self.project.errors:
            return "Previous errors:\n" + "\n".join(f"- {e}" for e in self.project.errors[-5:])

        return "First build attempt. No prior feedback."

    async def execute(self) -> AgentResult:
        self.log("Kai starting build phase")

        # Load the one-pager
        op_path = settings.outputs_dir / self.project.id / "one_pager.json"
        if not op_path.exists():
            return AgentResult(success=False, error="No one-pager found. Run ideation first.")

        with open(op_path) as f:
            one_pager = json.load(f)

        one_pager_json = json.dumps(one_pager, indent=2)
        app_name = one_pager.get("app_name", self.project.name).replace(" ", "")

        # Load templates
        templates = self._load_templates()

        # Detect AI backend from one-pager
        ai_backend = self._detect_ai_backend(one_pager)
        if ai_backend == "claude":
            ai_template = templates.get("claude_ai_wrapper", "// Claude AI template not found")
            ai_filename = "ClaudeAIService.swift"
        elif ai_backend == "gemini":
            ai_template = templates.get("gemini_ai_wrapper", "// Gemini AI template not found")
            ai_filename = "GeminiAIService.swift"
        else:
            ai_template = "// No AI service needed for this app"
            ai_filename = ""

        self.log(f"AI backend detected: {ai_backend} -> {ai_filename or 'none'}")

        # Build the prompt
        template = load_prompt_template("build")
        if not template:
            return AgentResult(success=False, error="Build prompt template not found")

        prompt = (
            template
            .replace("{one_pager_json}", one_pager_json)
            .replace("{app_name}", app_name)
            .replace("{feedback}", self._gather_feedback())
            .replace("{monetization_strategy}", one_pager.get("monetization_strategy", "free_trial_7day"))
            .replace("{storekit_template}", templates.get("storekit_paywall", ""))
            .replace("{ai_service_template}", ai_template)
            .replace("{ai_service_filename}", ai_filename)
            .replace("{onboarding_template}", templates.get("onboarding", ""))
        )

        # Working directory for the app code
        app_dir = settings.outputs_dir / self.project.id / "app"
        app_dir.mkdir(parents=True, exist_ok=True)

        attempt = self.project.quality_attempts + 1
        self.log(f"Build attempt #{attempt} for {app_name}")

        try:
            result = await run_cli_session(
                prompt=prompt,
                working_dir=app_dir,
                timeout=settings.agent_timeout_seconds,
                model=self.model,
            )
        except Exception as e:
            return AgentResult(success=False, error=f"CLI session failed: {e}")

        # CLI sessions don't return granular token counts — log output size as proxy
        output_len = len(result.get("output", ""))
        self.log(f"Kai build CLI done (~{output_len:,} chars output, model={self.model})")

        if not result["success"]:
            self.log(f"Build failed: {result.get('error', 'unknown')}", "error")
            return AgentResult(
                success=False,
                error=f"Build failed: {result.get('error', 'unknown')}",
            )

        # Verify files were created
        swift_files = list(app_dir.rglob("*.swift"))
        if not swift_files:
            self.log("No Swift files generated", "error")
            return AgentResult(success=False, error="Build produced no Swift files")

        self.log(f"Build complete: {len(swift_files)} Swift files generated")

        # Save build metadata
        build_meta = {
            "app_name": app_name,
            "files_generated": [str(f.relative_to(app_dir)) for f in swift_files],
            "file_count": len(swift_files),
            "attempt": attempt,
            "model": self.model,
            "cli_output_length": len(result.get("output", "")),
        }
        meta_path = settings.outputs_dir / self.project.id / "build_meta.json"
        with open(meta_path, "w") as f:
            json.dump(build_meta, f, indent=2)

        return AgentResult(
            success=True,
            next_phase="review",
            artifacts=[str(f) for f in swift_files],
        )


register_agent("build", BuilderAgent)

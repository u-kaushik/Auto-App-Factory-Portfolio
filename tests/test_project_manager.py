"""Tests for project state CRUD, transitions, and queue management."""

import json
import pytest
from orchestrator.project_manager import (
    ProjectState,
    create_project,
    load_project,
    save_project,
    list_projects,
    list_active_projects,
    transition_phase,
    fail_quality_gate,
    append_log,
    active_count,
    add_to_queue,
    load_queue,
    promote_from_queue,
    PHASES,
    VALID_TRANSITIONS,
)


class TestCreateProject:
    def test_creates_project_with_defaults(self, mock_settings):
        p = create_project("TestApp")
        assert p.name == "TestApp"
        assert p.current_phase == "research"
        assert p.status == "active"
        assert len(p.phase_history) == 1
        assert p.phase_history[0].phase == "research"

    def test_creates_project_with_idea(self, mock_settings):
        p = create_project("TestApp", idea_summary="A fitness tracking app")
        assert p.one_pager is not None
        assert p.one_pager.research_findings == "A fitness tracking app"

    def test_creates_output_directory(self, mock_settings):
        p = create_project("TestApp")
        output_dir = mock_settings.outputs_dir / p.id
        assert output_dir.exists()
        assert (output_dir / "app").exists()


class TestLoadSaveProject:
    def test_round_trip(self, mock_settings):
        p = create_project("TestApp")
        loaded = load_project(p.id)
        assert loaded is not None
        assert loaded.id == p.id
        assert loaded.name == "TestApp"

    def test_load_nonexistent(self, mock_settings):
        assert load_project("nonexistent") is None

    def test_save_updates_timestamp(self, mock_settings):
        p = create_project("TestApp")
        old_updated = p.updated_at
        p.name = "UpdatedApp"
        save_project(p)
        loaded = load_project(p.id)
        assert loaded.name == "UpdatedApp"
        assert loaded.updated_at >= old_updated


class TestListProjects:
    def test_list_all(self, mock_settings):
        create_project("App1")
        create_project("App2")
        projects = list_projects()
        assert len(projects) == 2

    def test_list_by_status(self, mock_settings):
        p1 = create_project("App1")
        p2 = create_project("App2")
        p2.status = "completed"
        save_project(p2)

        active = list_projects(status="active")
        assert len(active) == 1
        assert active[0].name == "App1"

    def test_list_active(self, mock_settings):
        create_project("App1")
        p2 = create_project("App2")
        p2.status = "failed"
        save_project(p2)

        active = list_active_projects()
        assert len(active) == 1

    def test_active_count(self, mock_settings):
        create_project("App1")
        create_project("App2")
        assert active_count() == 2


class TestPhaseTransitions:
    def test_valid_transition(self, mock_settings):
        p = create_project("TestApp")
        updated = transition_phase(p.id, "ideation")
        assert updated.current_phase == "ideation"
        assert len(updated.phase_history) == 2
        assert updated.phase_history[0].completed_at is not None

    def test_invalid_transition_raises(self, mock_settings):
        p = create_project("TestApp")
        with pytest.raises(ValueError, match="Invalid transition"):
            transition_phase(p.id, "build")  # Can't skip ideation and validation

    def test_completed_transition(self, mock_settings):
        # Walk through all phases to completion
        p = create_project("TestApp")
        for i, phase in enumerate(PHASES[1:]):  # Skip research (already there)
            prev_phase = PHASES[i]
            valid_next = VALID_TRANSITIONS.get(prev_phase, [])
            if phase in valid_next:
                p = transition_phase(p.id, phase)

        # After marketing -> completed
        assert p.status == "completed"

    def test_nonexistent_project_raises(self, mock_settings):
        with pytest.raises(ValueError, match="not found"):
            transition_phase("nonexistent", "ideation")


class TestReviewRALP:
    """Test the RALP retry/escalate logic (unified review phase)."""

    def test_fail_sends_back_to_build(self, mock_settings):
        p = create_project("TestApp")
        # Advance to review phase
        transition_phase(p.id, "ideation")
        transition_phase(p.id, "visual_identity")
        transition_phase(p.id, "validation")
        transition_phase(p.id, "build")
        transition_phase(p.id, "review")

        # fail_quality_gate returns the next phase as a string
        next_phase = fail_quality_gate(p.id, 0, ["Missing features"])
        assert next_phase == "build"

        loaded = load_project(p.id)
        assert loaded.quality_attempts == 1

    def test_three_failures_flags_for_human(self, mock_settings):
        p = create_project("TestApp")
        transition_phase(p.id, "ideation")
        transition_phase(p.id, "visual_identity")
        transition_phase(p.id, "validation")
        transition_phase(p.id, "build")
        transition_phase(p.id, "review")

        # Fail until the configured max-attempt threshold escalates
        for i in range(mock_settings.quality_gate_max_attempts):
            next_phase = fail_quality_gate(p.id, 0, [f"Failure {i+1}"])
            if i < mock_settings.quality_gate_max_attempts - 1:
                # Until the final failure, goes back to build
                assert next_phase == "build"
                # Re-advance to review
                transition_phase(p.id, "build")
                transition_phase(p.id, "review")

        # Third failure escalates
        assert next_phase == "needs_human_review"
        loaded = load_project(p.id)
        assert loaded.quality_attempts == mock_settings.quality_gate_max_attempts

    def test_review_can_advance_to_monetization(self, mock_settings):
        """Review PASS advances directly to monetization (no quality_gates phase)."""
        p = create_project("TestApp")
        transition_phase(p.id, "ideation")
        transition_phase(p.id, "visual_identity")
        transition_phase(p.id, "validation")
        transition_phase(p.id, "build")
        transition_phase(p.id, "review")
        p = transition_phase(p.id, "monetization")
        assert p.current_phase == "monetization"


class TestLogs:
    def test_append_log(self, mock_settings):
        p = create_project("TestApp")
        append_log(p.id, "research", "Starting research")
        loaded = load_project(p.id)
        assert len(loaded.logs) == 1
        assert loaded.logs[0].message == "Starting research"
        assert loaded.logs[0].phase == "research"

    def test_log_truncation(self, mock_settings):
        p = create_project("TestApp")
        for i in range(120):
            append_log(p.id, "test", f"Log {i}")
        loaded = load_project(p.id)
        assert len(loaded.logs) == 100  # Truncated to 100


class TestQueue:
    def test_add_and_load(self, mock_settings):
        add_to_queue("Idea1", "A cool app idea")
        add_to_queue("Idea2", "Another idea")
        queue = load_queue()
        assert len(queue) == 2
        assert queue[0]["name"] == "Idea1"

    def test_promote_from_queue(self, mock_settings):
        add_to_queue("QueuedApp", "An app from the queue")
        project = promote_from_queue()
        assert project is not None
        assert project.name == "QueuedApp"
        assert project.status == "active"
        queue = load_queue()
        assert len(queue) == 0

    def test_promote_respects_max(self, mock_settings):
        # Fill up active projects
        for i in range(mock_settings.max_active_projects):
            create_project(f"App{i}")

        add_to_queue("Overflow", "Too many projects")
        result = promote_from_queue()
        assert result is None
        assert len(load_queue()) == 1

    def test_promote_empty_queue(self, mock_settings):
        assert promote_from_queue() is None

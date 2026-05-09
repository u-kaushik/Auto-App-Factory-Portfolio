"""Tests for the dispatcher routing logic."""

import pytest
from unittest.mock import AsyncMock, patch, MagicMock

from agents.base import AgentResult, BaseAgent
from orchestrator.dispatcher import (
    PHASE_AGENT_MAP,
    register_agent,
    dispatch_project,
    dispatch_all,
)
from orchestrator.project_manager import create_project, load_project, transition_phase


class MockAgent(BaseAgent):
    phase_name = "research"

    async def execute(self) -> AgentResult:
        return AgentResult(success=True, next_phase="teardown")


class FailingAgent(BaseAgent):
    phase_name = "research"

    async def execute(self) -> AgentResult:
        return AgentResult(success=False, error="Something went wrong")


class TestRegisterAgent:
    def test_register_and_retrieve(self):
        register_agent("test_phase", MockAgent)
        assert PHASE_AGENT_MAP.get("test_phase") == MockAgent
        # Cleanup
        del PHASE_AGENT_MAP["test_phase"]


class TestDispatchProject:
    def test_dispatches_correct_agent(self, mock_settings):
        register_agent("research", MockAgent)
        p = create_project("TestApp")
        import asyncio
        result = asyncio.get_event_loop().run_until_complete(dispatch_project(p))
        assert result is not None
        assert result.success is True

        # Check that the project was transitioned
        loaded = load_project(p.id)
        assert loaded.current_phase == "teardown"

    def test_skips_completed_projects(self, mock_settings):
        p = create_project("TestApp")
        p.current_phase = "completed"
        p.status = "completed"
        from orchestrator.project_manager import save_project
        save_project(p)

        import asyncio
        result = asyncio.get_event_loop().run_until_complete(dispatch_project(p))
        assert result is None

    def test_handles_agent_failure(self, mock_settings):
        register_agent("research", FailingAgent)
        p = create_project("TestApp")

        import asyncio
        result = asyncio.get_event_loop().run_until_complete(dispatch_project(p))
        assert result is not None
        assert result.success is False

    def test_no_agent_registered(self, mock_settings):
        p = create_project("TestApp")
        p.current_phase = "unregistered_phase"
        from orchestrator.project_manager import save_project
        save_project(p)

        import asyncio
        result = asyncio.get_event_loop().run_until_complete(dispatch_project(p))
        assert result is None

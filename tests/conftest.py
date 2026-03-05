"""Shared fixtures for tests."""

import json
import os
import tempfile
from pathlib import Path
from unittest.mock import patch

import pytest

from config.settings import Settings


@pytest.fixture
def tmp_data_dir(tmp_path):
    """Create a temporary data directory structure."""
    projects_dir = tmp_path / "state" / "projects"
    locks_dir = tmp_path / "state" / "locks"
    outputs_dir = tmp_path / "outputs"

    projects_dir.mkdir(parents=True)
    locks_dir.mkdir(parents=True)
    outputs_dir.mkdir(parents=True)

    return tmp_path


@pytest.fixture
def mock_settings(tmp_data_dir):
    """Patch settings to use temporary directories."""
    test_settings = Settings(
        anthropic_api_key="test-key",
        data_dir=tmp_data_dir / "state",
        outputs_dir=tmp_data_dir / "outputs",
        prompts_dir=Path(__file__).parent.parent / "prompts",
        orchestrator_interval_seconds=5,
        max_active_projects=3,
    )

    with patch("config.settings.settings", test_settings):
        with patch("orchestrator.project_manager.settings", test_settings):
            yield test_settings

"""Minimal fixtures for the Module 03 test suite."""
from __future__ import annotations

import os

os.environ["USE_MEMORY_STORE"] = "true"
os.environ["DEBUG"] = "true"
os.environ["ENABLE_DEV_FIXTURES"] = "true"
os.environ.setdefault("JWT_SECRET", "test-secret-for-module-tests")
os.environ.setdefault("CRAWLER_ADMIN_SECRET", "test-crawler-admin-secret")

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client():
    from main import app

    with TestClient(app) as test_client:
        yield test_client

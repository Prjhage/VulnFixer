"""Tests for the vulnerable-python-app fixture."""


def test_greet():
    from main import greet
    assert greet("World") == "Hello, World!"

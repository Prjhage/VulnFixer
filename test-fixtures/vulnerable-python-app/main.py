"""Minimal safe Python app for VulnFixer testing."""


def greet(name: str) -> str:
    return f"Hello, {name}!"


if __name__ == "__main__":
    print(greet("VulnFixer"))

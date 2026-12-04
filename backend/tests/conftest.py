import pytest


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--local-llm", action="store_true", help="also run tests that call the local Ollama model"
    )


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    if config.getoption("--local-llm"):
        return
    skip = pytest.mark.skip(reason="needs Ollama; run with --local-llm")
    for item in items:
        if "local_llm" in item.keywords:
            item.add_marker(skip)

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

from bootstrap import ensure_paths

_ROOT = Path(__file__).resolve().parent
_SERVER_ROOT = _ROOT.parent / "server"

ensure_paths()

# from app.core.config import Settings as ServerSettings  # noqa: E402
# from app.core.logging import setup_logging  # noqa: E402
# from app.services.github_service import GitHubRepositoryService  # noqa: E402

from agents.planner.config import PlannerConfig  # noqa: E402
from engine import Engine  # noqa: E402
from events.types import Event  # noqa: E402
from repository import (  # noqa: E402
    DEFAULT_REPO_PATH,
    RepowiseRepository,
    read_index_embedder,
)
from settings import get_settings  # noqa: E402

DEFAULT_REPO_URL = "https://github.com/UvYadav04/Architekt-AI---server"
DEFAULT_QUERY = "Can you please add an media upload feature to the server."


def show(text: str = "") -> None:
    sys.stdout.buffer.write(f"{text}\n".encode("utf-8", errors="replace"))
    sys.stdout.buffer.flush()


def _print_event(event: Event) -> None:
    show(f"  [{event.type.value}] ({event.agent}) {event.message}")


def _quiet_noisy_loggers() -> None:
    import logging

    for name in ("httpx", "httpcore", "openai", "autogen_core", "autogen_agentchat", "mcp", "asyncio"):
        logging.getLogger(name).setLevel(logging.WARNING)


def _env_file() -> Path | None:
    candidate = _SERVER_ROOT / ".env"
    return candidate if candidate.is_file() else None


def _bootstrap_settings() -> None:
    get_settings(env_file=_env_file())


# def _server_settings() -> ServerSettings:
#     env_file = _env_file()
#     if env_file is not None:
#         return ServerSettings(_env_file=str(env_file))  # type: ignore[call-arg]
#     return ServerSettings()


async def _run(
    provider: RepowiseRepository,
    query: str,
    *,
    interactive: bool,
    reindex: bool,
    verbose: bool = False,
) -> None:
    planner_config = PlannerConfig.load()
    if interactive:
        planner_config = planner_config.with_clarification_mode("cli")

    engine = Engine(planner_config=planner_config)
    if verbose:
        engine.events.subscribe(_print_event)

    try:
        show("\n=== Attaching repository (starting Repowise MCP) ===")
        await engine.attach_repository(provider, reindex=reindex)

        show(f"\n=== Running engine for query: {query!r} ===")
        result = await engine.run(query)

        show("\n=== Engineering Objective ===")
        show(result.objective.as_prompt())

        show(f"\n=== Tasks Created ({len(result.tasks)}) ===")
        if not result.tasks:
            show("  (no tasks created)")
        for task in result.tasks:
            show(f"  - {task['id']} [{task['type']}] {task['target'] or task['path']}")
            show(f"      objective: {task['objective']}")
            for requirement in task["requirements"]:
                show(f"        * {requirement}")

        show(f"\n=== Event count: {len(result.events)} ===")
    finally:
        await provider.close()


async def _run_with_local_path(
    repo_path: Path,
    query: str,
    *,
    interactive: bool,
    reindex: bool,
    assume_indexed: bool,
    embedder: str | None,
    verbose: bool = False,
) -> None:
    settings = get_settings()
    resolved_embedder = embedder
    if resolved_embedder is None and assume_indexed:
        resolved_embedder = read_index_embedder(repo_path)
    provider = RepowiseRepository(
        repo_path,
        command=settings.repowise_command,
        init_index_only=settings.repowise_init_index_only,
        embedder=resolved_embedder or settings.repowise_embedder,
        assume_indexed=assume_indexed,
    )
    await _run(provider, query, interactive=interactive, reindex=reindex, verbose=verbose)


async def _run_with_repo_url(
    repo_url: str,
    query: str,
    *,
    interactive: bool,
    reindex: bool,
    verbose: bool = False,
) -> None:
    settings = get_settings()
    github_service = GitHubRepositoryService(_server_settings())

    show(f"Cloning {repo_url}...")
    async with github_service.workspace(repo_url, reindex=reindex) as workspace:
        show(f"Workspace: {workspace.local_path}")
        provider = RepowiseRepository(
            workspace.local_path,
            command=settings.repowise_command,
            init_index_only=settings.repowise_init_index_only,
            embedder=settings.repowise_embedder,
        )
        await _run(provider, query, interactive=interactive, reindex=reindex, verbose=verbose)


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(description="Run the CloudBridge engine workflow.")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--repo-path", type=Path, default=None, help="Path to a local git repository")
    source.add_argument(
        "--repo-url",
        default=None,
        help=f"GitHub repository URL to clone and analyze (default: {DEFAULT_REPO_URL})",
    )
    parser.add_argument("--query", default=DEFAULT_QUERY, help="The user request to plan for")
    parser.add_argument(
        "--interactive",
        action="store_true",
        help="Answer the Planner's clarifying questions on the terminal",
    )
    parser.add_argument(
        "--reindex",
        action="store_true",
        help="Force re-clone and re-index of the repository",
    )
    parser.add_argument(
        "--assume-indexed",
        action="store_true",
        help="Skip Repowise init/update and just start the MCP server against an "
        "already-indexed local path",
    )
    parser.add_argument(
        "--embedder",
        default=None,
        help="Repowise embedder to use for queries (must match how the index was "
        "built, e.g. 'llm'). Defaults to the server's REPOWISE_EMBEDDER setting.",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Print every engine event and enable INFO logs (off by default)",
    )
    parser.add_argument(
        "--log-level",
        default=None,
        help="Logging level (default: WARNING, or INFO when --verbose)",
    )
    args = parser.parse_args()

    log_level = args.log_level or ("INFO" if args.verbose else "WARNING")
    # setup_logging(log_level)
    _quiet_noisy_loggers()
    _bootstrap_settings()

    if args.repo_path is None and args.repo_url is None:
        if not DEFAULT_REPO_PATH.exists():
            show(f"Default repository path does not exist: {DEFAULT_REPO_PATH}")
            raise SystemExit(1)
        show(f"Using already-indexed repository: {DEFAULT_REPO_PATH}")
        asyncio.run(
            _run_with_local_path(
                DEFAULT_REPO_PATH,
                args.query,
                interactive=args.interactive,
                reindex=args.reindex,
                assume_indexed=True,
                embedder=args.embedder,
                verbose=args.verbose,
            )
        )
        return

    if args.repo_path is not None:
        repo_path = args.repo_path.resolve()
        if not repo_path.exists():
            show(f"Repository path does not exist: {repo_path}")
            raise SystemExit(1)
        asyncio.run(
            _run_with_local_path(
                repo_path,
                args.query,
                interactive=args.interactive,
                reindex=args.reindex,
                assume_indexed=args.assume_indexed,
                embedder=args.embedder,
                verbose=args.verbose,
            )
        )
        return

    repo_url = args.repo_url or DEFAULT_REPO_URL
    asyncio.run(
        _run_with_repo_url(
            repo_url,
            args.query,
            interactive=args.interactive,
            reindex=args.reindex,
            verbose=args.verbose,
        )
    )


if __name__ == "__main__":
    main()

"""Repository intelligence for the engine.

This module defines two things:

* :class:`RepositoryIntelligence` — the structural contract the engine depends
  on. The server's ``RepowiseProvider`` also satisfies it, so either can be
  injected.
* :class:`RepowiseRepository` — a concrete, self-contained Repowise
  implementation (mirroring ``server/app/integrations/repowise/provider.py``)
  so the engine can talk to a repository without importing the server.

The Repowise operations map to the MCP tools described in the architecture:
``get_overview``, ``search_codebase``, ``get_context``, ``get_symbol`` and
``get_answer``.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import shutil
import sys
from contextlib import AsyncExitStack
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from exceptions import RepositoryIntelligenceError

logger = logging.getLogger("engine.repository")

# A repository that is already indexed on disk. When pointed here (or any path
# that already has a ``.repowise`` index) with ``assume_indexed=True``, the
# engine skips init/update and just starts the MCP server against it.
DEFAULT_REPO_PATH = Path(r"D:/Web-development/Veda AI/server")


# The reason this Protocol exists is to define a contract (interface) that any repository intelligence provider must satisfy for use in the engine.
# Even though the concrete implementation (RepowiseRepository) provides all these methods,
# using a Protocol allows for flexibility: other implementations (or mocks) can be injected anywhere this interface is expected.
# For example, in testing or future enhancements, a different implementation could be used so long as it implements these methods.
# This separation is a standard Python practice for dependency injection and type checking,
# even if today only RepowiseRepository uses it.

@runtime_checkable
class RepositoryIntelligence(Protocol):
    """Contract for repository intelligence providers used by the engine."""

    async def ensure_indexed(self, *, reindex: bool = False) -> None:
        """Prepare (or refresh) the repository index before querying."""
        ...

    async def get_repository_overview(self) -> str:
        """Return a high-level architecture overview of the repository."""
        ...

    async def search_code(self, query: str, mode: str = "hybrid", limit: int = 10) -> str:
        """Search the repository. mode: symbol | path | concept | hybrid."""
        ...

    async def get_context(self, target: str) -> str:
        """Retrieve structural context for a file or module path (no '::')."""
        ...

    async def get_symbol(self, symbol: str, context_lines: int = 0) -> str:
        """Retrieve source for a symbol id or a line-range slice of a file."""
        ...

    async def ask(self, question: str) -> str:
        """Ask a natural-language question about the repository."""
        ...

    async def close(self) -> None:
        """Release any resources held by the provider."""
        ...
   


def resolve_repowise_command(command: str) -> str:
    """Resolve a repowise command name or filesystem path to an executable."""
    normalized = command.strip().strip('"').strip("'")
    if not normalized:
        raise RepositoryIntelligenceError(
            "Repowise command is empty. Provide `repowise` or an absolute path to repowise."
        )

    candidate = Path(normalized)
    if candidate.is_file():
        return str(candidate.resolve())

    resolved = shutil.which(normalized)
    if resolved:
        return resolved

    if os.name == "nt" and not normalized.lower().endswith(".exe"):
        resolved = shutil.which(f"{normalized}.exe")
        if resolved:
            return resolved

    raise RepositoryIntelligenceError(
        f"Repowise CLI not found: {command!r}. "
        "Install with `uv tool install repowise`, add it to PATH, "
        "or pass the full path to repowise.exe."
    )


def _remove_tree(path: Path) -> None:
    if path.exists():
        shutil.rmtree(path, ignore_errors=True)


def read_index_embedder(repo_path: Path | str) -> str | None:
    """Read the embedder a repository was indexed with from ``.repowise/config.yaml``.

    Semantic search only works when queries use the same embedder that built the
    index, so this lets callers auto-match it instead of guessing. Returns
    ``None`` if there is no index or no embedder recorded.
    """
    config_path = Path(repo_path) / ".repowise" / "config.yaml"
    if not config_path.is_file():
        return None
    for line in config_path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if stripped.startswith("embedder:"):
            value = stripped.split(":", 1)[1].strip().strip("'\"")
            return value or None
    return None


class RepowiseRepository:


    def __init__(
        self,
        repo_path: Path | str | None = None,
        *,
        command: str = "repowise",
        init_index_only: bool = True,
        embedder: str = "mock",
        assume_indexed: bool = False,
        quiet_mcp: bool = True,
    ) -> None:
        self._repo_path = Path(repo_path or DEFAULT_REPO_PATH).resolve()
        self._command = resolve_repowise_command(command)
        self._init_index_only = init_index_only
        self._embedder = embedder
        self._assume_indexed = assume_indexed
        self._quiet_mcp = quiet_mcp
        self._exit_stack = AsyncExitStack()
        self._session: ClientSession | None = None
        self._devnull: Any = None
        self._indexed = False

        logger.info("Using Repowise CLI at: %s", self._command)

    async def ensure_indexed(self, *, reindex: bool = False) -> None:
        if self._indexed:
            return

        # The repository is already indexed on disk — skip init/update and just
        # start the MCP server against it.
        if self._assume_indexed and not reindex:
            logger.info("assume_indexed=True; skipping init/update for %s", self._repo_path)
            await self._connect_session()
            self._indexed = True
            return

        repowise_dir = self._repo_path / ".repowise"
        state_path = repowise_dir / "state.json"

        if reindex and repowise_dir.exists():
            logger.info("Reindex requested; removing Repowise index at %s", repowise_dir)
            await asyncio.to_thread(_remove_tree, repowise_dir)
            state_path = self._repo_path / ".repowise" / "state.json"

        if state_path.exists():
            await self._run_repowise_update()
        else:
            await self._run_repowise_init()

        await self._connect_session()
        self._indexed = True

    async def _run_repowise_init(self) -> None:
        args = ["init", str(self._repo_path), "-y"]
        if self._init_index_only:
            args.append("--index-only")
        await self._run_repowise_command(args, action="init")

    async def _run_repowise_update(self) -> None:
        args = ["update", str(self._repo_path)]
        if self._init_index_only:
            args.append("--index-only")
        await self._run_repowise_command(args, action="update")

    async def _run_repowise_command(self, args: list[str], *, action: str) -> None:
        env = os.environ.copy()
        env.setdefault("REPOWISE_EMBEDDER", self._embedder)

        logger.info("Running Repowise %s for %s", action, self._repo_path)
        process = await asyncio.create_subprocess_exec(
            self._command,
            *args,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            env=env,
        )
        stdout, stderr = await process.communicate()

        if stdout:
            logger.info("Repowise %s stdout:\n%s", action, stdout.decode().strip())
        if stderr:
            logger.warning("Repowise %s stderr:\n%s", action, stderr.decode().strip())

        if process.returncode != 0:
            detail = stderr.decode().strip() or stdout.decode().strip() or f"Repowise {action} failed"
            raise RepositoryIntelligenceError(detail)

    async def _connect_session(self) -> None:
        if self._session is not None:
            return

        env = os.environ.copy()
        # Queries must be embedded with the same embedder used to build the
        # index, so propagate it to the MCP server process.
        env.setdefault("REPOWISE_EMBEDDER", self._embedder)

        server_params = StdioServerParameters(
            command=self._command,
            args=["mcp", str(self._repo_path)],
            env=env,
        )

        # The Repowise MCP server logs (rich INFO lines) to its stderr; redirect
        # it to devnull so it doesn't clutter the engine's output.
        errlog = sys.stderr
        if self._quiet_mcp:
            self._devnull = open(os.devnull, "w", encoding="utf-8")
            errlog = self._devnull

        read, write = await self._exit_stack.enter_async_context(
            stdio_client(server_params, errlog=errlog)
        )
        session = await self._exit_stack.enter_async_context(ClientSession(read, write))
        await session.initialize()
        self._session = session

    async def _call_tool(
        self,
        name: str,
        arguments: dict[str, Any] | None = None,
        *,
        prefer_structured: bool = False,
    ) -> str:
        if self._session is None:
            raise RepositoryIntelligenceError("Repowise MCP session is not initialized")

        args = arguments or {}

        # ── MCP REQUEST ──────────────────────────────────────────────────────
        print(f"\n{'─'*60}")
        print(f"MCP → repowise  tool={name!r}  args={json.dumps(args)}")

        result = await self._session.call_tool(name, arguments=args)

        # ── MCP RESPONSE ─────────────────────────────────────────────────────
        text_chunks: list[str] = []
        for content in result.content:
            text = getattr(content, "text", None)
            if text:
                text_chunks.append(text)

        has_structured = bool(result.structuredContent)
        total_text_chars = sum(len(c) for c in text_chunks)
        print(
            f"MCP ← repowise  tool={name!r}  "
            f"text_chunks={len(text_chunks)}  text_chars={total_text_chars}  "
            f"structured={has_structured}"
        )
        if text_chunks:
            preview = text_chunks[0][:300]
            print(f"  text preview: {preview}" + ("…" if len(text_chunks[0]) > 300 else ""))
        if has_structured:
            structured_preview = json.dumps(result.structuredContent)[:300]
            print(
                f"  structured preview: {structured_preview}"
                + ("…" if len(json.dumps(result.structuredContent)) > 300 else "")
            )
        print(f"{'─'*60}")

        # When the caller wants the structured payload (e.g. get_overview), check
        # it first so we don't accidentally surface a truncated text fallback.
        if prefer_structured and result.structuredContent:
            return json.dumps(result.structuredContent, indent=2)

        if text_chunks:
            return "\n".join(text_chunks)

        if result.structuredContent:
            return json.dumps(result.structuredContent, indent=2)

        return ""

    async def get_repository_overview(self) -> str:
        return await self._call_tool("get_overview", prefer_structured=True)

    async def search_code(self, query: str, mode: str = "hybrid", limit: int = 10) -> str:
        args: dict[str, Any] = {"query": query, "limit": limit, "mode": mode}
        return await self._call_tool("search_codebase", args)

    async def get_context(self, target: str) -> str:
        return await self._call_tool("get_context", {"targets": [target], "compact": True})

    async def get_symbol(self, symbol: str, context_lines: int = 0) -> str:
        args: dict[str, Any] = {"symbol_id": symbol}
        if context_lines > 0:
            args["context_lines"] = context_lines
        return await self._call_tool("get_symbol", args)

    async def ask(self, question: str) -> str:
        return await self._call_tool("get_answer", {"question": question})

    async def close(self) -> None:
        self._session = None
        await self._exit_stack.aclose()
        if self._devnull is not None:
            self._devnull.close()
            self._devnull = None

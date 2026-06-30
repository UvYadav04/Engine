"""Repository exploration tools for the Execution Planner."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from agents.types import AgentType
from events.bus import EventBus
from events.types import EventType
from memory.manager import MemoryManager
from repository import RepositoryIntelligence


def build_repository_tools(
    *,
    repository: RepositoryIntelligence,
    memory: MemoryManager,
    events: EventBus,
    agent_name: str,
    agent_type: AgentType,
) -> list[Callable[..., Any]]:
    """Build repository-exploration tools backed by ``repository``."""

    def _log_call(tool: str, **args: Any) -> None:
        events.emit_event(
            EventType.TOOL_CALLED,
            agent=agent_name,
            message=f"Calling {tool}({', '.join(f'{k}={v!r}' for k, v in args.items())})",
            tool=tool,
            arguments=args,
        )

    def _ingest(tool: str, label: str, raw: str) -> str:
        # Check for a cache hit BEFORE ingesting so we can detect duplicates.
        cache_hit = memory.memory.find_by_label(label) is not None
        events.emit_event(
            EventType.TOOL_RESULT,
            agent=agent_name,
            message=(
                f"{tool} cache hit for '{label}'" if cache_hit
                else f"{tool} returned {len(raw)} chars (stored in memory)"
            ),
            tool=tool,
            raw_length=len(raw),
        )
        node = memory.ingest(source_tool=tool, label=label, raw=raw)
        return memory.project_tool_result(agent_type, node, cache_hit=cache_hit)

    async def get_overview() -> str:
        """Get the repository's full architecture overview — call ONCE at session start.

        Returns code_health scores, architecture layers, module clusters,
        entry points, git health, knowledge map, and — critically — a
        tool_guide section with repo-specific recipes for chaining tools.

        Read the tool_guide section before planning any retrieval strategy;
        it tells you which tools to call first and how to pipe results.

        Do NOT call this more than once per session.
        """
        _log_call("get_overview")
        raw = await repository.get_repository_overview()
        return _ingest("get_overview", "repository-overview", raw)

    async def search_codebase(
        query: str,
        mode: str = "hybrid",
        limit: int = 10,
    ) -> str:
        """Search the repository for symbols, files, or concepts — first retrieval step.

        mode controls the KIND of results returned, not how the query is written:

          mode="symbol"  — results are functions, classes, methods, constants.
                           Use when you want code symbols back.
                           Example: query="paper generation", mode="symbol"
                           → returns functions/classes related to paper generation.
          mode="path"    — results are file and directory paths.
                           Example: query="services/ai", mode="path"
          mode="concept" — results are wiki/documentation/concept pages.
                           Example: query="authentication flow", mode="concept"
          mode="hybrid"  — default; blends symbol + concept results. Use when
                           unsure what form the answer will take.

        Piping results:
          • Symbol hits carry `symbol_id` and line bounds → pipe to get_symbol().
          • Path/file hits → pipe to get_context().
          • Concept hits carry `search_method`; if it says "bm25" treat results
            as approximate and consider a follow-up mode="symbol" search.

        Deriving the query:
          Translate the user's phrasing into code-level terms the repo would
          actually contain. "add media upload" → "upload multipart storage",
          not the raw phrase.

        Args:
            query: Search query. Derive code-level terms, not raw user phrasing.
            mode:  "symbol" | "path" | "concept" | "hybrid". Set explicitly
                   when you know the shape of the target; default "hybrid".
            limit: Max results. Default 10. Increase to 20–30 for broad concept
                   searches or when the first page looks incomplete.
        """
        _log_call("search_codebase", query=query, mode=mode, limit=limit)
        raw = await repository.search_code(query, mode=mode, limit=limit)
        return _ingest("search_codebase", f"search:{mode}:{query}", raw)

    async def ask_repository(question: str) -> str:
        """Ask a natural-language question about the repository — for synthesis questions.

        Use this when the question is conceptual or relational and cannot be
        answered by reading a single symbol or file:
          - "What pattern do controllers follow in this codebase?"
          - "How is authentication validated across requests?"
          - "Which files would need to change to add a new storage backend?"

        Prefer search_codebase(mode="concept") for open discovery. Use
        ask_repository when you need a synthesised prose answer drawing on
        multiple sources.

        Returns a confidence-rated answer. If confidence is low, follow up
        with search_codebase or get_context on the best_guesses files mentioned.

        Args:
            question: A natural-language question about the codebase.
        """
        _log_call("ask_repository", question=question)
        raw = await repository.ask(question)
        return _ingest("ask_repository", f"ask:{question}", raw)

    async def get_context(target: str) -> str:
        """Get structural context (imports, exports, signatures) for a FILE or MODULE.

        Use this for path/file hits from search_codebase — NOT for reading
        symbol bodies.

        IMPORTANT: Pass a plain file path with NO '::' separator.
        Passing a symbol reference like "file.ts::ClassName" here will
        silently return empty or irrelevant output. For a symbol, use
        get_symbol(symbol_id) instead.

        Args:
            target: A file path (e.g. "src/services/aiService.ts") or a
                    directory. Must NOT contain '::'. Use get_symbol for symbols.
        """
        _log_call("get_context", target=target)
        raw = await repository.get_context(target)
        return _ingest("get_context", f"context:{target}", raw)

    async def get_symbol(symbol_id: str, context_lines: int = 0) -> str:
        """Read ONE symbol's source by id, or read a line-range slice of any file.

        TWO forms:
          1. Symbol read:  symbol_id="src/services/ai.ts::generatePaper"
                           Returns the exact function/class/method body.
                           Use the symbol_id from a search_codebase hit.
          2. Range read:   symbol_id="src/config/schema.json:140-180"
                           Returns the specified lines of any file. Use this
                           for large non-symbol files (JSON, CSV, fixtures)
                           where you want a window around a hit, not the whole
                           file. Start with ~10 lines and expand as needed.

        Do NOT pass a symbol reference to get_context — that silently fails.
        Do NOT invent symbol ids; use exactly what search_codebase returns.

        `verified` flag in the result:
          true          — bounds confirmed; content is current.
          "approximate" — symbol may have moved; re-fetch if content looks
                          stale or the bounds seem wrong.

        Args:
            symbol_id:     A symbol reference ("file.ts::name") or a
                           line-range ("file.json:start-end"). Must be the
                           exact id from a search hit, not a constructed path.
            context_lines: Extra lines above and below the symbol. Default 0.
                           Increase (e.g. 5–15) to see calling context or to
                           widen a range-read window recursively.
        """
        _log_call("get_symbol", symbol_id=symbol_id, context_lines=context_lines)
        raw = await repository.get_symbol(symbol_id, context_lines=context_lines)
        return _ingest("get_symbol", f"symbol:{symbol_id}", raw)

    async def recall_memory(node_id: str) -> str:
        """Re-expand the full content of a previously stored memory node by id.

        Tool results are stored in memory and returned as a projection
        (possibly truncated). When a result was truncated and you need the
        full content, call recall_memory with the node id shown in the
        '[memory:...]' prefix of the earlier result.

        Do NOT call a search tool again to "get more" when you already have
        a memory node — that causes duplicate searches. Use recall_memory
        instead.

        Args:
            node_id: The hex node id from a previous result, e.g. "a3f9c1d2b0e4".
        """
        _log_call("recall_memory", node_id=node_id)
        return memory.recall(node_id, agent=agent_name)

    return [get_overview, search_codebase, ask_repository, get_context, get_symbol, recall_memory]

"""Repository Memory: the durable store of every memory node.

This is the "complete knowledge" half of the context-management split described
in the architecture. It stores raw payloads once and is queried by id or label.
The complementary "working context" is produced on demand by the
:class:`~engine.memory.manager.MemoryManager`.
"""

from __future__ import annotations

from memory.nodes import MemoryNode, MemoryNodeType


class RepositoryMemory:
    def __init__(self) -> None:
        self._nodes: dict[str, MemoryNode] = {}
        self._order: list[str] = []

    def add(self, node: MemoryNode) -> MemoryNode:
        self._nodes[node.id] = node
        self._order.append(node.id)
        return node

    def get(self, node_id: str) -> MemoryNode | None:
        return self._nodes.get(node_id)

    def all(self) -> list[MemoryNode]:
        return [self._nodes[node_id] for node_id in self._order]

    def of_type(self, node_type: MemoryNodeType) -> list[MemoryNode]:
        return [node for node in self.all() if node.type == node_type]

    def find_by_label(self, label: str) -> MemoryNode | None:
        for node in reversed(self.all()):
            if node.label == label:
                return node
        return None

    def __len__(self) -> int:
        return len(self._nodes)

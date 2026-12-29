"""Conservative, explainable consolidation previews; never merge implicitly."""

from itertools import combinations

from backend.app.models.memory import Memory


def _normalized(value: str) -> str:
    return " ".join(value.casefold().split())


def analyze_memories(memories: list[Memory]) -> dict[str, list[dict[str, int | str]]]:
    """Identify exact duplicates and same-title/content conflicts only.

    Similarity guesses are intentionally excluded; users provide the final
    consolidated content and explicit action before any source is archived.
    """
    duplicates: list[dict[str, int | str]] = []
    conflicts: list[dict[str, int | str]] = []
    ordered = sorted(memories, key=lambda memory: memory.id)
    for first, second in combinations(ordered, 2):
        same_title = _normalized(first.title) == _normalized(second.title)
        same_content = _normalized(first.content) == _normalized(second.content)
        if same_title and same_content and first.memory_kind == second.memory_kind:
            duplicates.append({"first_id": first.id, "second_id": second.id, "reason": "exact_normalized_match"})
    # Report one conflict per pair of distinct content groups. Exact duplicate
    # copies should not multiply the same conflict in the preview.
    groups: dict[tuple[str, str], dict[str, Memory]] = {}
    for memory in ordered:
        key = (_normalized(memory.title), memory.memory_kind)
        groups.setdefault(key, {}).setdefault(_normalized(memory.content), memory)
    for content_groups in groups.values():
        representatives = list(content_groups.values())
        for first, second in combinations(representatives, 2):
            conflicts.append({
                "first_id": first.id,
                "second_id": second.id,
                "reason": "same_title_different_content",
            })
    return {"duplicates": duplicates, "conflicts": conflicts}

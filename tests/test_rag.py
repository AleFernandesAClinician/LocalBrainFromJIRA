from local_jira_brain.assistant.rag import collect_context, extract_links_from_chunks, unique_issue_keys
from local_jira_brain.core.models import BrainChunk


def test_collect_context_includes_doc_markers_and_metadata() -> None:
    chunks = [
        BrainChunk(
            chunk_id="CP2025-1:ticket:0",
            issue_key="CP2025-1",
            source="ticket",
            content="STATUS: Done",
            metadata={},
        )
    ]

    context = collect_context(chunks, [(0, 0.95)])

    assert "[DOC 1]" in context
    assert "issue_key: CP2025-1" in context
    assert "STATUS: Done" in context


def test_extract_links_from_chunks_deduplicates_urls() -> None:
    chunks = [
        BrainChunk(
            chunk_id="CP2025-2:ticket:0",
            issue_key="CP2025-2",
            source="ticket",
            content="See https://github.com/org/repo/pull/10 and https://github.com/org/repo/pull/10",
            metadata={},
        )
    ]

    links = extract_links_from_chunks(chunks, [(0, 0.77)])
    assert links == ["https://github.com/org/repo/pull/10"]


def test_unique_issue_keys_preserves_first_seen_order() -> None:
    chunks = [
        BrainChunk(chunk_id="a", issue_key="CP2025-3", source="ticket", content="A", metadata={}),
        BrainChunk(chunk_id="b", issue_key="CP2025-4", source="ticket", content="B", metadata={}),
        BrainChunk(chunk_id="c", issue_key="CP2025-3", source="comment-1", content="C", metadata={}),
    ]

    keys = unique_issue_keys(chunks, [(0, 0.9), (1, 0.8), (2, 0.7)])
    assert keys == ["CP2025-3", "CP2025-4"]
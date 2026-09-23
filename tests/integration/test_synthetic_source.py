from __future__ import annotations

import pytest

from urbanflow.ingestion.synthetic import SyntheticIntersectionSource


async def _first_two(seed: int) -> list[tuple[int, list[dict[str, object]]]]:
    source = SyntheticIntersectionSource(
        camera_id="camera",
        fps=10,
        width=640,
        height=360,
        seed=seed,
        realtime=False,
        duration_s=0.3,
    )
    output = []
    try:
        async for frame in source:
            output.append((frame.frame_index, frame.metadata["truth_detections"]))
            if len(output) == 2:
                break
    finally:
        await source.close()
    return output


@pytest.mark.integration
@pytest.mark.asyncio
async def test_synthetic_source_is_deterministic() -> None:
    first = await _first_two(17)
    second = await _first_two(17)
    assert first == second
    assert [item[0] for item in first] == [1, 2]

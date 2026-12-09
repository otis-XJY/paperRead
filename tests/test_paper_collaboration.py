import pytest

from paper_collaboration import (
    collaboration_angle_lines,
    normalize_collaboration_angle,
)


def collaboration_response():
    return {
        "evidence": "原方法用分层路由减少长任务的工具调用。",
        "hypothesis": "在交接时共享独立证据，或可减少共识判断中的重复信息。",
        "experiment": "固定总 token，对比共享和独立检索，记录共识错误率。",
        "score_components": {"necessity": 4, "discovery": 2, "feasibility": 2},
        "confidence": "中",
        "confidence_reason": "摘要说明了路由机制，协作收益待验证。",
    }


def test_collaboration_score_is_derived_from_three_components():
    response = collaboration_response()
    response["score"] = 10
    angle = normalize_collaboration_angle(response)

    assert angle["score"] == 8
    assert collaboration_angle_lines(angle, compact=True) == [
        "8/10 · Confidence 中",
        response["hypothesis"],
    ]


@pytest.mark.parametrize("points", [-1, 5, True, "4"])
def test_invalid_scores_are_not_replaced_by_an_invented_rating(points):
    response = collaboration_response()
    response["score_components"]["necessity"] = points

    assert collaboration_angle_lines(normalize_collaboration_angle(response)) == [
        "本次未生成完整的协作分析。"
    ]


def test_abstention_preserves_evidence_and_never_generates_an_experiment():
    response = collaboration_response()
    response.update(hypothesis=None, experiment=None, confidence="低")
    angle = normalize_collaboration_angle(response)

    assert collaboration_angle_lines(angle, compact=True) == [
        "0/10 · Confidence 低",
        "暂无值得验证的协作假设。",
    ]
    assert f"论文依据　{response['evidence']}" in collaboration_angle_lines(angle)
    assert not any(line.startswith("最小对照实验") for line in collaboration_angle_lines(angle))


def test_legacy_and_partial_output_are_safe_to_render():
    assert collaboration_angle_lines(None) == []
    assert collaboration_angle_lines({"score": 8}) == ["本次未生成完整的协作分析。"]

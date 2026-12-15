import pytest

from paper_collaboration import (
    collaboration_angle_lines,
    normalize_collaboration_angle,
)


def collaboration_response():
    return {
        "evidence": "原方法用分层路由减少长任务的工具调用。",
        "research_idea": "研究证据相关性如何决定信息交换的边际收益。路由器按可见的证据重叠度分配固定通信预算。",
        "novelty_check": "核查证据重叠度是否已被用于学习跨 Agent 路由，并比较所需状态与监督信号。",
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
    assert f"研究构想　{response['research_idea']}" in collaboration_angle_lines(angle)
    assert f"新颖性待核　{response['novelty_check']}" in collaboration_angle_lines(angle)


@pytest.mark.parametrize("field", ["research_idea", "novelty_check"])
def test_new_scored_ideas_require_a_research_contribution_and_novelty_check(field):
    response = collaboration_response()
    del response[field]

    assert normalize_collaboration_angle(response) == {}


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
        "暂无足以独立立项的协作研究构想。",
    ]
    assert f"论文依据　{response['evidence']}" in collaboration_angle_lines(angle)
    assert not any(line.startswith("最小对照实验") for line in collaboration_angle_lines(angle))
    assert "research_idea" not in angle and "novelty_check" not in angle


def test_legacy_and_partial_output_are_safe_to_render():
    assert collaboration_angle_lines(None) == []
    assert collaboration_angle_lines({"score": 8}) == ["本次未生成完整的协作分析。"]
    legacy_angle = normalize_collaboration_angle(collaboration_response())
    del legacy_angle["research_idea"]
    del legacy_angle["novelty_check"]
    assert collaboration_angle_lines(legacy_angle)[2:] == [
        f"待验证假设　{legacy_angle['hypothesis']}",
        f"最小对照实验　{legacy_angle['experiment']}",
    ]

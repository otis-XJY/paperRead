"""Shared prompt, validation, and display for a paper's collaboration angle."""

from html import escape


COLLABORATION_ANGLE_TITLE = "【协作角度】"

COLLABORATION_ANGLE_POLICY = """
collaboration_angle 给出一个基于当前论文的后续研究假设。
- evidence 写标题或摘要明确支持的一项机制或发现，作为假设的依据。历史笔记中的协作假设和拟议实验只能作为灵感，不能引用为论文结论。
- hypothesis 用一句话写出要改变的协作机制和可以检验的预测。已有多体方法选一个交互机制来改进或分析。单体方法先说明哪些观测、动作或资源依赖值得用多个主体处理。
- experiment 给出最小对照和主要指标。对照保留原方法或相同团队规模下的原有协作方式，并控制计算、工具或通信预算等会影响结果的变量。把预期结果写成假设。
- score_components 给出三个整数。necessity 评估协作必要性（0–4），discovery 评估能否得到可区分的新发现（0–3），feasibility 评估最小实验可行性（0–3）。
- confidence 只取高、中、低。高表示当前材料直接支持关键机制或瓶颈，中表示原机制明确且协作推演仍有假设，低表示关键条件缺少证据。confidence_reason 用一句话说明证据和缺口。
如果有依据表明暂无合理的协作假设，保留 evidence 和 confidence_reason，把 hypothesis 和 experiment 设为 null，三个分项设为 0，confidence 为低。
"""

COLLABORATION_ANGLE_EXAMPLE = {
    "evidence": "摘要明确支持的机制或发现",
    "hypothesis": "一句包含具体协作改动和可检验预测的中文句子",
    "experiment": "最小对照、控制变量及主要指标",
    "score_components": {"necessity": 3, "discovery": 2, "feasibility": 2},
    "confidence": "中",
    "confidence_reason": "一句说明关键证据和待核假设的中文句子",
}

_CONFIDENCE_LEVELS = ("高", "中", "低")
_SCORE_LIMITS = {"necessity": 4, "discovery": 3, "feasibility": 3}
_TEXT_FIELDS = ("evidence", "hypothesis", "experiment", "confidence", "confidence_reason")
_NO_HYPOTHESIS = "暂无值得验证的协作假设。"


def normalize_collaboration_angle(value):
    """Validate a model response and derive the total without guessing scores."""
    if not isinstance(value, dict):
        return {}

    angle = {
        field: " ".join(value[field].split())
        for field in _TEXT_FIELDS
        if isinstance(value.get(field), str)
    }
    if not angle.get("evidence") or not angle.get("confidence_reason"):
        return {}

    if value.get("hypothesis", "") is None and value.get("experiment", "") is None:
        angle.update(hypothesis=None, experiment=None, score=0, confidence="低")
        return angle

    if (
        not angle.get("hypothesis")
        or not angle.get("experiment")
        or angle.get("confidence") not in _CONFIDENCE_LEVELS
    ):
        return {}

    components = value.get("score_components")
    if not isinstance(components, dict):
        return {}
    score = 0
    for field, limit in _SCORE_LIMITS.items():
        points = components.get(field)
        if type(points) is not int or not 0 <= points <= limit:
            return {}
        score += points
    angle["score"] = score
    return angle


def collaboration_angle_lines(angle, *, compact=False):
    """Format the full note or the two-line notification from one judgment."""
    if angle is None:
        return []
    if not isinstance(angle, dict) or any(field not in angle for field in ("score", *_TEXT_FIELDS)):
        return ["本次未生成完整的协作分析。"]

    rating = f"{angle['score']}/10 · Confidence {angle['confidence']}"
    hypothesis = angle["hypothesis"] or _NO_HYPOTHESIS
    if compact:
        return [rating, hypothesis]

    lines = [
        f"{rating}（{angle['confidence_reason']}）",
        f"论文依据　{angle['evidence']}",
        f"待验证假设　{hypothesis}",
    ]
    if angle["experiment"]:
        lines.append(f"最小对照实验　{angle['experiment']}")
    return lines


def collaboration_angle_html(angle):
    """Render the complete block as escaped HTML for a Zotero note."""
    lines = collaboration_angle_lines(angle)
    if not lines:
        return ""
    heading = f'<h3 style="color:#2980b9;">{COLLABORATION_ANGLE_TITLE}</h3>'
    return heading + "".join(f"<p>{escape(line)}</p>" for line in lines)

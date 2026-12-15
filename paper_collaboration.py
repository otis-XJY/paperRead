"""Shared prompt, validation, and display for a paper's collaboration angle."""

from html import escape


COLLABORATION_ANGLE_TITLE = "【协作角度】"

COLLABORATION_ANGLE_POLICY = """
collaboration_angle 以 NeurIPS、ICML 或 ICLR 主会的原创性、研究价值和证据严谨性为目标，给出一个基于当前论文、可独立立项的机器学习研究构想。
- evidence 写标题或摘要明确支持的一项机制或发现。历史笔记中的协作假设和拟议实验仅作为灵感。原论文结论以材料中的证据为准。
- research_idea 用两到三句话说明一个科学问题、可干预的协作机制，以及它解决的是哪一类问题。说明主体如何交互、改变哪个信息或决策变量，以及如果成立会带来的新算法、理论解释或可泛化发现。单纯增加 Agent 数量、换模型或多轮投票的方案应放弃。
- novelty_check 对照原方法和最接近的已有方法，指出实质差异及可能重复的部分。材料不足时写出要查的相关工作方向，以及哪类已有结果会否定这项贡献的新颖性。引用限于输入支持的文献。
- hypothesis 用一句话写出在什么条件下改变哪项协作机制会产生可测量的效果，并指出预期适用边界。该句会直接用于飞书推送。
- experiment 给出最小验证。选最接近的强基线和同规模下移除核心机制的对照，控制相关预算及可见信息，给出主要指标和足以否证假设的结果。用另一类任务或改变团队规模、观测条件等检验贡献的适用边界。理论构想也应给出可证明的命题或可构造的反例。
- 对依赖连通性、可行性或安全约束的原方法，保留这些条件作为可比基准。提出放宽或替换条件时，写明新的假设、待验证的保证及相应失效指标。
- score_components 填写三个独立的整数。necessity（0–4）按能否归因于具体协作机制评分，单纯增员得 0 分。discovery（0–3）按贡献区别和可证伪的新发现评分，笼统性能提升得 0 分。feasibility（0–3）按最小验证是否具备可运行的对照、指标和否证判据评分。
- confidence 只取高、中、低，表示当前材料对关键机制和前提的支撑程度。confidence_reason 用一句话给出已有依据和最大缺口。评分依据本篇论文和对应构想单独判断。
JSON 模板中的计分空值和 Confidence 空字符串为占位，按取值规则填入整数和等级。
如找不到可独立立项且可验证的协作构想，保留 evidence 和 confidence_reason，把 research_idea、novelty_check、hypothesis 和 experiment 设为 null，三个分项设为 0，confidence 为低。
"""

COLLABORATION_ANGLE_EXAMPLE = {
    "evidence": "摘要明确支持的机制或发现",
    "research_idea": "一个科学问题、对应的协作机制和潜在的机器学习贡献",
    "novelty_check": "与最接近的方法的差异及需要核验的相关工作",
    "hypothesis": "一句包含具体协作改动、预测和适用条件的中文句子",
    "experiment": "最小对照、指标、否证判据及适用边界的验证",
    "score_components": {"necessity": None, "discovery": None, "feasibility": None},
    "confidence": "",
    "confidence_reason": "一句说明关键证据和待核假设的中文句子",
}

_CONFIDENCE_LEVELS = ("高", "中", "低")
_SCORE_LIMITS = {"necessity": 4, "discovery": 3, "feasibility": 3}
_TEXT_FIELDS = ("evidence", "hypothesis", "experiment", "confidence", "confidence_reason")
_RESEARCH_FIELDS = ("research_idea", "novelty_check")
_NO_HYPOTHESIS = "暂无足以独立立项的协作研究构想。"


def normalize_collaboration_angle(value):
    """Validate a model response and derive the total without guessing scores."""
    if not isinstance(value, dict):
        return {}

    angle = {
        field: " ".join(value[field].split())
        for field in (*_TEXT_FIELDS, *_RESEARCH_FIELDS)
        if isinstance(value.get(field), str)
    }
    if not angle.get("evidence") or not angle.get("confidence_reason"):
        return {}

    if value.get("hypothesis", "") is None and value.get("experiment", "") is None:
        for field in _RESEARCH_FIELDS:
            angle.pop(field, None)
        angle.update(hypothesis=None, experiment=None, score=0, confidence="低")
        return angle

    if (
        any(not angle.get(field) for field in ("hypothesis", "experiment", *_RESEARCH_FIELDS))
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
    ]
    if angle.get("research_idea"):
        lines.append(f"研究构想　{angle['research_idea']}")
    if angle.get("novelty_check"):
        lines.append(f"新颖性待核　{angle['novelty_check']}")
    lines.append(f"待验证假设　{hypothesis}")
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

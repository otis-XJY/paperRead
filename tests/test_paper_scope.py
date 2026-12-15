import asyncio
import importlib.util
import json
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest


@pytest.fixture
def workflow(monkeypatch):
    monkeypatch.setattr("dotenv.load_dotenv", lambda: None)
    monkeypatch.setattr("openai.OpenAI", Mock())
    for name in ("ZOTERO_USER_ID", "FEISHU_APP_ID"):
        monkeypatch.setenv(name, "")
    monkeypatch.setenv("MODELSCOPE_API_KEY", "offline-test")
    monkeypatch.setitem(sys.modules, "llm_client", SimpleNamespace(llm=Mock()))

    spec = importlib.util.spec_from_file_location(
        "paper_scope_workflow", Path(__file__).resolve().parents[1] / "main.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def model_response(payload):
    message = SimpleNamespace(content=json.dumps(payload, ensure_ascii=False))
    return SimpleNamespace(choices=[SimpleNamespace(message=message)])


def prepare_workflow(workflow, first_run, papers):
    category = "LLM_Agent_Workflow_Long_Horizon"
    workflow.CONFIG["categories"] = {category: workflow.CONFIG["categories"][category]}
    workflow.load_state = Mock(return_value={
        "is_first_run": first_run,
        "initialized_categories": [] if first_run else [category],
        "last_date": "2026-12-01T00:00:00Z",
    })
    workflow.fetch_arxiv = AsyncMock(return_value=(papers, "2026-12-05T00:00:00Z", []))
    workflow.fetch_public_sources = AsyncMock(return_value=([], {}, []))
    workflow.ensure_knowledge_base = Mock(return_value={category: []})
    workflow.load_json_file = Mock(return_value=[])
    workflow.deduplicate_zotero_papers = Mock(return_value=0)
    workflow.get_daily_zotero_paper_records = Mock(return_value=[])
    workflow.get_or_create_collection = Mock(return_value="collection")
    workflow.save_history_checkpoint = Mock()
    workflow.save_state = Mock()
    workflow.ENABLE_NOTIFICATION = False
    return category


@pytest.mark.parametrize("first_run", [True, False], ids=["cold-start", "incremental"])
def test_both_paths_check_scope_before_deep_analysis(workflow, first_run, capsys):
    papers = [
        {"id": "2612.00001", "title": "Tool Use in Agent Teams",
         "summary": "We benchmark prompt injection against tool-using agent teams."},
        {"id": "2612.00002", "title": "Agent Workflow for Clinical Coding",
         "summary": "We apply an existing agent pipeline to a hospital coding protocol."},
        {"id": "2612.00003", "title": "Dynamic Routing for Chemistry Workflows",
         "summary": "We introduce a task-agnostic routing policy and validate it in chemistry."},
    ]
    for paper in papers:
        paper["published"] = "2026-12-05T00:00:00Z"
    prepare_workflow(workflow, first_run, papers)
    workflow.DRY_RUN = True
    workflow.llm.call.side_effect = [
        model_response({"scope": {"decision": "exclude_security", "reason": "核心是攻击评测。"},
                        "is_relevant": True, "score": 10}),
        model_response({"scope": {"decision": "exclude_domain", "reason": "仅适配医院编码。"}}),
        model_response({"scope": {"decision": "keep", "reason": "路由策略可以独立复用。"},
                        "is_relevant": True, "score": 8, "matched_titles": []}),
    ]
    workflow.analyze_first_run_paper = Mock(return_value={"recommendation": "值得看"})
    workflow.deep_analyze_phase_two = Mock(return_value={"recommendation": "值得看"})

    asyncio.run(workflow._main_impl())

    called = workflow.analyze_first_run_paper if first_run else workflow.deep_analyze_phase_two
    skipped = workflow.deep_analyze_phase_two if first_run else workflow.analyze_first_run_paper
    called.assert_called_once()
    assert called.call_args.args[0]["title"] == papers[2]["title"]
    skipped.assert_not_called()
    workflow.save_history_checkpoint.assert_not_called()
    workflow.save_state.assert_not_called()
    for call in workflow.llm.call.call_args_list:
        prompt = call.kwargs["messages"][0]["content"]
        assert workflow.PAPER_SCOPE_POLICY in prompt
        assert ("【已读库简述】" in prompt) == (not first_run)
    logs = capsys.readouterr().out
    assert "[Scope] exclude_security arxiv:2612.00001 Tool Use in Agent Teams | 核心是攻击评测。" in logs
    assert "[Scope] exclude_domain arxiv:2612.00002 Agent Workflow for Clinical Coding | 仅适配医院编码。" in logs


def test_missing_scope_keeps_cold_start_pending_while_uncertain_gets_logged(workflow, capsys):
    papers = [
        {"id": "2612.00001", "title": "An Agent Routing Study", "summary": "We study routing.",
         "published": "2026-12-04T00:00:00Z"},
        {"id": "2612.00002", "title": "An Agent Architecture", "summary": "We study architecture.",
         "published": "2026-12-05T00:00:00Z"},
    ]
    category = prepare_workflow(workflow, True, papers)
    workflow.DRY_RUN = False
    workflow.zot = Mock()
    workflow.llm.call.side_effect = [
        model_response({"scope": {"decision": "uncertain", "reason": "摘要未说明独立方法。"}}),
        model_response({"is_relevant": True}),
    ]
    workflow.analyze_first_run_paper = Mock()

    asyncio.run(workflow._main_impl())

    workflow.analyze_first_run_paper.assert_not_called()
    assert workflow.save_history_checkpoint.call_args.args[0] == ["arxiv:2612.00001"]
    assert category not in workflow.save_state.call_args.args[1]
    logs = capsys.readouterr().out
    assert "[Scope] uncertain arxiv:2612.00001" in logs
    assert "保留待重试: An Agent Architecture" in logs


@pytest.mark.parametrize("first_run", [True, False], ids=["cold-start", "incremental"])
def test_workflow_renders_collaboration_after_the_review(workflow, first_run):
    from notifier import NotificationManager

    paper = {
        "id": "2612.00007",
        "title": "A Routing Method for Agent Teams",
        "summary": "The method routes context between agents based on relevance.",
        "published": "2026-12-05T00:00:00Z",
    }
    category = prepare_workflow(workflow, first_run, [paper])
    workflow.DRY_RUN = False
    workflow.ENABLE_NOTIFICATION = True
    workflow.notifier = Mock()
    workflow.feishu_wiki_client = Mock()
    workflow.feishu_wiki_client.mirror_paper_to_wiki.return_value = "https://example.com/wiki/sample"
    workflow.zot = Mock()
    workflow.zot.create_items.return_value = {"successful": {"0": {"key": "item"}}}
    workflow.get_zotero_item_template = Mock(side_effect=lambda *_: {})
    workflow.ensure_item_in_collection = Mock()
    angle_response = {
        "evidence": "论文使用相关性分数 < 1 的信号来路由上下文。",
        "research_idea": "刻画接收方观测重叠时，通信如何压缩重复证据。用接收方已知信息估计边际贡献。",
        "novelty_check": "核查已有相关性路由是否建模了接收方的证据覆盖情况。",
        "hypothesis": "让不同 Agent 只转发互补证据，有望降低重复检索。",
        "experiment": "固定总 token，对比原路由与选择性转发，比较成功率。",
        "score_components": {"necessity": 4, "discovery": 2, "feasibility": 2},
        "confidence": "中",
        "confidence_reason": "路由机制明确，互补证据的收益仍待验证。",
    }
    workflow.llm.call.side_effect = [
        model_response({"scope": {"decision": "keep", "reason": "属于 Agent 编排。"},
                        "is_relevant": True, "score": 8, "matched_titles": []}),
        model_response({"recommendation": "必读", "sharp_review": "需要确认路由对长任务的收益。",
                        "collaboration_angle": angle_response}),
    ]

    asyncio.run(workflow._main_impl())

    deep_prompt = workflow.llm.call.call_args.kwargs["messages"][0]["content"]
    assert workflow.COLLABORATION_ANGLE_POLICY in deep_prompt
    assert "暂不分析 agent/multi-agent" not in deep_prompt
    zotero_note = workflow.zot.create_items.call_args.args[0][0]["note"]
    assert zotero_note.index("锐评") < zotero_note.index("【协作角度】")
    assert "&lt; 1" in zotero_note
    assert angle_response["research_idea"] in zotero_note
    assert angle_response["novelty_check"] in zotero_note
    assert angle_response["experiment"] in zotero_note

    wiki_input = workflow.feishu_wiki_client.mirror_paper_to_wiki.call_args.args[1]
    wiki_client = workflow.FeishuWikiClient.__new__(workflow.FeishuWikiClient)
    wiki = json.dumps(wiki_client._paper_info_to_blocks(wiki_input), ensure_ascii=False)
    assert wiki.index("锐评") < wiki.index("【协作角度】")
    assert angle_response["evidence"] in wiki
    assert angle_response["research_idea"] in wiki
    assert angle_response["novelty_check"] in wiki
    assert angle_response["experiment"] in wiki
    assert angle_response["confidence_reason"] in wiki

    stats = workflow.notifier.send_papers_detail.call_args.args[0]
    notification_input = stats["papers"][category][0]
    manager = NotificationManager.__new__(NotificationManager)
    sections = manager._build_paper_section(notification_input, category, 1, 1)
    post = "".join(element.get("text", "") for row in sections for element in row)
    assert post.index("锐评") < post.index("【协作角度】")
    assert post.split("【协作角度】\n")[1].splitlines() == [
        "8/10 · Confidence 中",
        angle_response["hypothesis"],
    ]

"""Run three fixed arXiv cases against the Actions model pool without archive writes."""

import contextlib
import io
import json
import sys
from pathlib import Path

import feedparser
import requests
from bs4 import BeautifulSoup

import main
from notifier import NotificationManager
from paper_collaboration import COLLABORATION_ANGLE_TITLE


CASES = (
    ("2612.10320", "LLM_Agent_Self_Evolution"),
    ("2612.09006", "LLM_Agent_Workflow_Long_Horizon"),
    ("2612.09235", "MARL"),
)


def fetch_paper(arxiv_id):
    abstract_url = f"https://arxiv.org/abs/{arxiv_id}v1"
    try:
        response = requests.get(abstract_url, timeout=20)
        response.raise_for_status()
        page = BeautifulSoup(response.content, "html.parser")
        title = page.select_one('meta[name="citation_title"]')
        abstract = page.select_one('meta[name="citation_abstract"]')
        if title and abstract and title.get("content") and abstract.get("content"):
            return {"title": title["content"], "summary": abstract["content"], "url": abstract_url}
    except requests.RequestException:
        pass

    response = requests.get(
        "https://export.arxiv.org/api/query",
        params={"id_list": f"{arxiv_id}v1", "max_results": 1},
        timeout=25,
    )
    response.raise_for_status()
    for entry in feedparser.parse(response.content).entries:
        if entry.id.rsplit("/", 1)[-1] == f"{arxiv_id}v1" and entry.get("title") and entry.get("summary"):
            return {"title": entry.title, "summary": entry.summary, "url": abstract_url}
    raise ValueError(f"arXiv did not return title and abstract for {arxiv_id}v1")


def generate(paper, category, route):
    """Use the configured real providers; give malformed replies one live retry."""
    for attempt in range(1, 3):
        diagnostics = io.StringIO()
        with contextlib.redirect_stdout(diagnostics):
            with contextlib.redirect_stderr(diagnostics):
                try:
                    if route == "incremental":
                        analysis = main.deep_analyze_phase_two(paper, category, [])
                    else:
                        analysis = main.analyze_first_run_paper(paper, category)
                except RuntimeError:
                    analysis = None

        angle = (analysis or {}).get("collaboration_angle")
        if isinstance(angle, dict) and "score" in angle:
            model = main.llm.endpoints[main.llm.current_idx]
            return analysis, f"{model.provider}/{model.model}", attempt

    return None, None, 2


def render(paper, category, analysis):
    """Exercise the three renderers without creating a live client."""
    angle = analysis["collaboration_angle"]
    html = BeautifulSoup(main.collaboration_angle_html(angle), "html.parser")
    heading = html.find("h3")
    full = [heading.get_text(strip=True)] + [
        paragraph.get_text(strip=True) for paragraph in heading.find_next_siblings("p")
    ]
    payload = {
        **paper,
        "arxiv_id": paper["source_id"],
        "sharp_review": analysis.get("sharp_review", ""),
        "collaboration_angle": angle,
    }

    wiki = main.FeishuWikiClient.__new__(main.FeishuWikiClient)
    wiki_lines = [
        "".join(el["text_run"]["content"] for el in value["elements"])
        for block in wiki._paper_info_to_blocks(payload)
        for value in block.values()
        if isinstance(value, dict) and "elements" in value
    ]
    wiki_start = wiki_lines.index(COLLABORATION_ANGLE_TITLE)
    if wiki_lines[wiki_start:] != full:
        raise ValueError("Zotero and Wiki collaboration blocks differ")

    manager = NotificationManager.__new__(NotificationManager)
    sections = manager._build_paper_section(payload, category, 1, 1)
    push = next(
        element["text"].splitlines()
        for row in sections
        for element in row
        if element.get("text", "").startswith(COLLABORATION_ANGLE_TITLE)
    )
    if len(push) != 3 or push[1] != f"{angle['score']}/10 · Confidence {angle['confidence']}":
        raise ValueError("Feishu preview does not match the collaboration score")
    return full, push


def run_preview(destination):
    if not main.DRY_RUN or main.ENABLE_NOTIFICATION or main.zot is not None or main.feishu_wiki_client:
        raise RuntimeError("The preview requires absent archive clients and disabled notifications")

    results = []
    for arxiv_id, category in CASES:
        try:
            paper = main.normalize_candidate(
                {**fetch_paper(arxiv_id), "source_id": arxiv_id}, "arxiv"
            )
        except (requests.RequestException, ValueError):
            print(f"arXiv metadata unavailable for {arxiv_id}v1", flush=True)
            results.append({"arxiv_id": arxiv_id, "error": "could not fetch arXiv metadata"})
            continue

        for route in ("incremental", "cold_start"):
            record = {"arxiv_id": arxiv_id, "title": paper["title"], "url": paper["url"], "route": route}
            try:
                analysis, model, attempts = generate(paper, category, route)
                record["attempts"] = attempts
                if analysis is None:
                    record["error"] = "model did not return a complete collaboration judgment"
                else:
                    record["model"] = model
                    record["full"], record["push"] = render(paper, category, analysis)
            except (KeyError, ValueError, StopIteration):
                record["error"] = "could not render a consistent collaboration preview"
            results.append(record)
            print(
                f"Preview {arxiv_id} {route}: "
                f"{record.get('error', 'rendered')} (model={record.get('model', 'unavailable')})",
                flush=True,
            )

    destination.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    complete = sum("full" in record and "push" in record for record in results)
    print(f"Rendered complete previews: {complete}/{len(CASES) * 2}", flush=True)
    return 0 if complete == len(CASES) * 2 else 1


if __name__ == "__main__":
    sys.exit(run_preview(Path(sys.argv[1])))

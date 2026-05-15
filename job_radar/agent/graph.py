from langgraph.graph import StateGraph, END
from job_radar.agent.state import JobSearchState
from job_radar.agent.resume_loader import resume_loader_node
from job_radar.agent.scraper import scraper_node
from job_radar.agent.scorer import scorer_node
from job_radar.agent.llm_filter import llm_filter_node
from job_radar.agent.filter_store import filter_store_node


def _route_after_filter(state: JobSearchState) -> str:
    """Continue scraping next page, or stop if we have enough jobs or no more pages."""
    if state.get("stop", False):
        return END
    return "scraper"


def build_graph():
    graph = StateGraph(JobSearchState)

    graph.add_node("resume_loader", resume_loader_node)
    graph.add_node("scraper", scraper_node)
    graph.add_node("scorer", scorer_node)
    graph.add_node("llm_filter", llm_filter_node)
    graph.add_node("filter_store", filter_store_node)

    graph.set_entry_point("resume_loader")
    graph.add_edge("resume_loader", "scraper")
    graph.add_edge("scraper", "scorer")
    graph.add_edge("scorer", "llm_filter")
    graph.add_edge("llm_filter", "filter_store")
    graph.add_conditional_edges("filter_store", _route_after_filter, {END: END, "scraper": "scraper"})

    return graph.compile()

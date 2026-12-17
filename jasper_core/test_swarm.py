"""Offline tests for the JASPER 7-Stage Swarm (no Ollama/LLM calls)."""
import os

import jasper_core.swarm as sw


def test_general_and_lab_have_seven_stages():
    assert len(sw.GENERAL_STAGES) == 7
    assert len(sw.LAB_STAGES) == 7


def test_stage_keys_unique_per_mode():
    assert len({s["key"] for s in sw.GENERAL_STAGES}) == 7
    assert len({s["key"] for s in sw.LAB_STAGES}) == 7


def test_every_stage_is_well_formed():
    for stages in (sw.GENERAL_STAGES, sw.LAB_STAGES):
        for st in stages:
            assert st["key"] and st["role"]
            assert st["prompt"] and st["task"]
            assert isinstance(st["tools"], list) and st["tools"]
            assert isinstance(st["steps"], int) and st["steps"] > 0
            assert "{goal}" in st["task"]


def test_general_tool_whitelists_resolve():
    for st in sw.GENERAL_STAGES:
        for tool in st["tools"]:
            assert tool in sw.jv3.TOOL_MAP, f"missing tool {tool} in stage {st['key']}"


def test_lab_tool_whitelists_resolve():
    schema, tool_map = sw._lab_registry()
    names = {s["function"]["name"] for s in schema}
    assert names == set(tool_map.keys())
    for st in sw.LAB_STAGES:
        for tool in st["tools"]:
            assert tool in tool_map, f"missing lab tool {tool} in stage {st['key']}"


def test_lab_registry_contains_lab_specific_tools():
    _, tool_map = sw._lab_registry()
    for tool in ("search_arxiv", "search_openalex", "search_patents",
                 "solve_physics_math", "rag_search_memory", "get_project_graph",
                 "check_confidence_entropy", "red_team_audit",
                 "run_static_security_audit"):
        assert tool in tool_map


def test_verify_stage_artifacts_reports_missing():
    check = sw.verify_stage_artifacts({"research": "definitely_missing_file_xyz.md"})
    assert check["research"]["exists"] is False
    assert check["research"]["bytes"] == 0


def test_verify_stage_artifacts_reports_existing():
    rel = "swarm_test_artifact_tmp.md"
    path = os.path.join(sw.WORKSPACE, rel)
    try:
        with open(path, "w", encoding="utf-8") as f:
            f.write("artifact\n")
        check = sw.verify_stage_artifacts({"research": rel})
        assert check["research"]["exists"] is True
        assert check["research"]["bytes"] > 0
    finally:
        if os.path.isfile(path):
            os.remove(path)


def test_entry_points_callable():
    assert callable(sw.run_swarm)
    assert callable(sw.run_lab_swarm)
    assert callable(sw.swarm_status)
    assert callable(sw.verify_stage_artifacts)


def test_report_file_points_into_workspace():
    assert sw.REPORT_FILE.startswith(sw.WORKSPACE + os.sep)


def test_swarm_status_returns_string():
    status = sw.swarm_status()
    assert isinstance(status, str) and len(status) > 0

import json
from pathlib import Path

from delivery import BASE_END, LIMIT, render_brief, render_prompt


ROOT = Path(__file__).parent / "evidence"


def archived(path):
    return json.loads((ROOT / path / "hints.json").read_bytes())


def test_zipkin_matches_and_polarity():
    report = archived("zipkin")
    brief = render_brief(report)
    assert brief == render_brief(report)
    assert len(brief.encode()) <= LIMIT
    assert brief.count("Target Outcome:") == 2
    assert "Path 1 [matches L41, L42]" in brief
    assert "Path 2 [matches L41]" in brief
    assert brief.index("L94 loop") < brief.index("assertFalse(L96") < brief.index("assertTrue(L97")
    assert 'L100 `entry.getKey()`, `entry.getValue().getCassandraVersion()`' in brief
    assert brief.count("loop limited") == 1


def test_no_observation_or_only_incidental_events():
    report = archived("zipkin")
    obs = report["observations"][0]
    report["observations"] = [obs]
    base = (b"base\n\nInput:\n" + json.dumps({k: report[k] for k in ("case_id", "language")}).encode()
            + BASE_END)
    obs["paths"] = [dict(outcome="L20:5  returns null", conditions=[],
                         context=["L19:7  on path normal completion · logger.info(message)"])]
    assert render_prompt(base, report) == base
    obs["paths"][0]["conditions"] = ["L10:5  requires true · enabled"]
    assert render_prompt(base, report) != base
    obs["observation"] = None
    assert render_prompt(base, report) == base


def test_compaction_keeps_boundaries_and_exact_exits():
    brief = render_brief(archived("druid-try-normal-path/after/apollo"))
    assert len(brief.encode()) <= LIMIT
    assert "NOT_FOUND_RESPONSE" in brief and "HttpStatus.OK" in brief
    assert "accessor/conversion unknown" in brief and "candidate paths omitted" in brief
    assert "shared with path" not in brief
    report = archived("zipkin")
    for obs in report["observations"]:
        for path in obs["paths"]:
            path["outcome"] += "字" * 600
    brief = render_brief(report)
    assert brief.count("Target Outcome:") == 1
    assert "Boundary:" in brief and len(brief.encode()) <= 2000


def test_explicit_return_precedes_propagation_even_when_observations_differ():
    report = archived("zipkin")
    for obs in report["observations"]:
        for index, path in enumerate(obs["paths"]):
            path["outcome"] = ("L10:1  may propagate if dep() raises" if index == 0
                               else "L20:1  returns result")
    brief = render_brief(report)
    assert "returns result" in brief and "implicit propagation paths folded" in brief
    assert "may propagate" not in brief


def test_python_gate_preserves_real_task_bytes_including_line_endings():
    from delivery import render_workspace_task
    report = dict(schema="mock-spec.causal-chain/3", case_id="case", language="python", observations=[])
    base = b"You are editing one Python benchmark test case: case.\r\n\r\nTask\r\n"
    assert render_workspace_task(base, report) == base


def test_python_workspace_appends_guidance_after_the_unmodified_slot_contract():
    from delivery import render_workspace_task, TASK_GUIDANCE
    report = archived("flask")
    base = f"You are editing one Python benchmark test case: {report['case_id']}.\n".encode()
    brief = render_brief(report)
    assert brief
    assert render_workspace_task(base, report) == base + b"\n\n" + TASK_GUIDANCE.encode() + brief.encode() + b"\n"

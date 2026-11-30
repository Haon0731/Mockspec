"""Single-case, reviewed-input entry point for the backward causal-chain prototype."""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for folder in (ROOT, ROOT / "spoon-preflight", ROOT / "path-pilot"):
    sys.path.insert(0, str(folder))

from mock_spec.adapters.frozen_dataset import FrozenDataset
from mock_spec.adapters.python import load_task
from chain import Slicer
from hints import hint
from java_front import Java, parse_units
from python_front import Python
from observe import render, trace
from source_selection import _is_product_source


def analyze(front, language, selector, limit, *, agent_view=False):
    engine = Slicer(front.methods, limit, language)
    observations = []
    for query in front.queries(selector):
        record = trace(engine, query)
        if agent_view:
            method = front.methods[query.invocation.key] if query.invocation else None
            record = hint(record, method.declaration if method else None)
        observations.append(record)
    if agent_view and not observations:
        observations.append(dict(observation=None, invocation=None, method=None, paths=[],
                                 unknowns=["No supported observation or CUT invocation in the selected test."]))
    return observations


def load_inputs(args):
    if args.snapshot:
        task = load_task(args.snapshot, case_id=args.case)
        return task.masked_test, task.mut_source, "python", task.masked_test.symbol, args.snapshot.name
    if not args.inventory or not args.jdk or not args.jar:
        raise ValueError("Java requires --inventory, --jdk and --jar")
    dataset = FrozenDataset(args.registry, dataset="java-bechmark-strong", inventory_revision=args.inventory)
    with dataset.load_case(args.case) as case:
        path = Path(case.masked_test.logical_path)
        # A same-package test naming convention selects a candidate source unit.
        # Entry binding still requires a call on its actual declared owner.
        if args.cut:
            cut = args.cut
        else:
            suffix = str(path.with_name(path.stem.removesuffix("Test") + ".java")).replace("/test/java/", "/main/java/")
            matches = [p for p in case.source_paths if p == suffix and p != str(path)]
            if len(matches) != 1:
                raise ValueError("no unique CUT from test path; supply its reviewed logical path with --cut")
            cut = matches[0]
        if cut not in case.source_paths or not _is_product_source(cut, str(path)):
            raise ValueError("CUT must be a product source in the frozen case")
        source = case.read_source(cut)
        return case.masked_test, source, case.language, case.target_selector, case.snapshot_id


def run(args):
    test, source, language, selector, snapshot = load_inputs(args)
    front = Python(test, source) if language == "python" else Java(parse_units([test, source], args.jdk, args.jar))
    observations = analyze(front, language, selector, args.limit, agent_view=args.agent_view)
    version = 3 if args.agent_view else 1
    report = dict(schema=f"mock-spec.causal-chain/{version}", case_id=args.case, snapshot=snapshot,
                  language=language, observations=observations)
    args.output.mkdir(parents=True, exist_ok=True)
    filename = "hints.json" if args.agent_view else "chains.json"
    (args.output / filename).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    if not args.agent_view:
        (args.output / "chains.md").write_text(render(report))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--snapshot", type=Path, help="reviewed Python snapshot")
    group.add_argument("--registry", type=Path, help="trusted Java frozen registry")
    p.add_argument("--case", required=True)
    p.add_argument("--inventory")
    p.add_argument("--cut", help="explicit Java CUT logical path")
    p.add_argument("--jdk", type=Path, help="JDK bin directory")
    p.add_argument("--jar", type=Path, help="Spoon jar including dependencies")
    p.add_argument("--limit", type=int, default=4)
    p.add_argument("--agent-view", action="store_true", help="emit the v3 path hints for a Coding Agent")
    p.add_argument("--output", required=True, type=Path)
    run(p.parse_args())


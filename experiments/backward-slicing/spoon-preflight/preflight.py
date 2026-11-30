"""Offline engineering acceptance. No generation or target execution."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from acceptance import verify

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "navigation-v2"))
from mock_spec.adapters.frozen_dataset import FrozenDataset
from preflight165 import build_prompt
from slice_paths import Paths, Value, children, short, walk


def analyze(test, method_name, methods, owner):
    engine = Paths(methods, owner)
    nodes = list(walk(next(m["body"] for m in test if m["name"] == method_name)))
    calls = [n for n in nodes if n["kind"] == "Invocation"]
    entries = [n for n in calls if (n.get("owner") == owner or n["receiver"] == owner)
               and engine.binding(n)]
    observations = []
    archive = []
    for entry in entries:
        method = engine.binding(entry)
        effects = [dict(line=n["line"], expression=short(n["expr"])) for n in walk(method["body"])
                   if n["kind"] == "Invocation" and n.get("role") == "STATEMENT" and "line" in n]
        archive.append(dict(line=entry["line"], method=method["name"], candidate_calls=effects))

    for assertion in calls:
        if assertion["name"] not in {"assertThrows", "assertEquals", "assertTrue"}:
            continue
        args = children(assertion, "ARGUMENT")
        actual = args[-1]
        names = {n["name"] for n in walk(actual) if n["kind"] == "VariableRead"}
        observations.append(obs := dict(line=assertion["line"], assertion=assertion["name"], expression=short(assertion["expr"]), paths=[]))
        for entry in entries:
            # Resolve the directly referenced local definition in this straight-line test.
            definitions = [n for n in nodes if n["kind"] == "LocalVariable" and
                           n["line"] <= assertion["line"] and n.get("name") in names
                           and any(x is entry for x in walk(n))]
            direct = any(n is entry for n in walk(actual))
            if not direct and not definitions:
                continue
            throws = next((a for a in calls if a["name"] == "assertThrows"
                           and any(n is entry for arg in children(a, "ARGUMENT")
                                   if arg["kind"] == "Lambda" for n in walk(arg))), None)
            arg_values = [Value(short(a["expr"])) for a in children(entry, "ARGUMENT")]
            for end in engine.execute(engine.binding(entry), arg_values):
                if end.end != ("Throw" if throws else "Return"):
                    continue
                if throws:
                    typ = children(throws, "ARGUMENT")[0]["expr"].removesuffix(".class")
                    if not end.value.text.startswith("new " + short(typ) + "("):
                        continue
                    if assertion is not throws:
                        if not any(n.get("name") == "getMessage" for n in walk(actual)):
                            continue
                        if not message_matches(args[0], end.value.text):
                            continue
                elif args[0]["kind"] == "FieldRead":
                    if not re.search(r"\b" + re.escape(args[0]["name"]) + r"\b", end.value.text):
                        continue
                elif any(n.get("name") == "getBody" for n in walk(actual)) and not end.value.text.startswith("new "):
                    continue
                elif end.value.text == "null":
                    continue
                path = dict(entry=entry["line"], facts=end.value.facts)
                if path not in obs["paths"]:
                    obs["paths"].append(path)
    return dict(entries=archive, observations=observations)


def message_matches(expected, constructor):
    # Only support the explicit literal or String.format template in this pilot.
    match = re.search(r'String\.format\("([^"]*)"', constructor)
    if expected["kind"] != "Literal":
        return False
    if match:
        pattern = ".*?".join(re.escape(s) for s in match[1].split("%s"))
        return bool(re.fullmatch(pattern, json.loads(expected["expr"])))
    return constructor.endswith("(" + expected["expr"] + ")")


def briefing(record):
    groups = {}
    for obs in record["observations"]:
        paths = [p for p in obs["paths"] if any(f[0] in {"guard", "call"} and f[1] > 0 for f in p["facts"])]
        # Prefer the deepest witnessed helper path, then the smallest branch witness.
        if paths:
            if any(f[0] == "helper" for p in paths for f in p["facts"]):
                paths = [min(paths, key=lambda p: len(p["facts"]))]
            for p in paths:
                groups.setdefault((p["entry"], p["facts"]), []).append(obs["line"])
    if not groups:
        return None
    lines = ["## Navigation hints", "Static candidate paths. Each group belongs to the listed test observations.",
             record["source"]]
    for (entry, facts), observations in groups.items():
        block = [f"- Test {','.join(map(str, observations))} via test {entry}"]
        bindings = {(line, detail.partition(" = ")[2]) for kind, line, detail in facts if kind == "bind"}
        block.extend(f"  - {line} {kind} {detail}" for kind, line, detail in facts
                     if kind != "call" or (line, detail) not in bindings)
        if len("\n".join(lines + block).encode()) <= 2048:
            lines.extend(block)
    return "\n".join(lines) if len(lines) > 3 else None


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def frozen_payload(directory, token, pinned):
    raw = (directory / "prompts" / (token + ".base.txt")).read_bytes()
    if digest(raw) != pinned:
        raise ValueError("Stage 1 Base identity mismatch")
    payload = json.loads(raw.split(b"\n\nInput:\n")[1].rsplit(b"\n\nNavigation evidence:\n", 1)[0])
    if build_prompt(**payload, navigation_view=None)[0].encode() != raw:
        raise ValueError("Base builder differs from pinned Stage 1 bytes")
    return payload


def negative():
    def source(name, body):
        return dict(source_id=name, logical_path=name + ".java", start_line=1,
                    end_line=len(body.splitlines()), text=body)
    return dict(case_id="synthetic#runOnly", language="java", slot_ids=["mock_stub_001"],
                masked_test=source("SampleTest", "class SampleTest { void runOnly() {\n Sample s = new Sample();\n s.refresh();\n} }"),
                permitted_cut_sources=[source("Sample", "class Sample { Store store;\n void refresh() {\n store.update();\n } }")])


def run(args):
    cases = [
        ("apollo", "48f44adc989500649ec1", "d9d8393b19aff10a4b6d2c585f7dc4c1c848295f440eb9b7a77a0b8c4b97e410", "ConfigFileController"),
        ("zipkin", "a433f8c599c118695328", "1790aaceaf345e26962e020a6620718400aa470c7e7ad5af4fd929aa1ce9e641", "Schema"),
        ("no-observation", "", "", "Sample"),
        ("unrelated-observation", "", "", "Sample"),
    ]
    dataset = FrozenDataset(args.registry, dataset="java-bechmark-strong",
                            inventory_revision="e8ed1a717304ae6437602a4da6389aae46d96f4a805bc140883d0a626742811f")
    with TemporaryDirectory() as tmp:
        subprocess.run([args.jdk / "javac", "-cp", args.jar, "-d", tmp, HERE / "SliceAst.java"], check=True)
        def parse(source):
            name = Path(source["logical_path"]).stem
            return json.loads(subprocess.check_output([args.jdk / "java", "-cp", f"{tmp}:{args.jar}",
                              "SliceAst", name], input=source["text"].encode()))
        for label, token, pinned, owner in cases:
            payload = frozen_payload(args.inputs, token, pinned) if token else negative()
            if label == "unrelated-observation":
                test = payload["masked_test"]
                test["text"] = test["text"].replace(" s.refresh();", " s.refresh();\n Assert.assertTrue(true);")
                test["end_line"] += 1
            cut = next(s for s in payload["permitted_cut_sources"] if Path(s["logical_path"]).stem == owner)
            if token:
                with dataset.load_case(payload["case_id"]) as case:
                    if (case.masked_test.text != payload["masked_test"]["text"]
                            or case.read_source(cut["logical_path"]).text != cut["text"]):
                        raise ValueError("admitted source differs from frozen prompt")
                    snapshot = case.snapshot_id
            method = payload["case_id"].split("#")[1].split("@")[0]
            record = analyze(parse(payload["masked_test"]), method, parse(cut), owner)
            record.update(case_id=payload["case_id"], source=cut["logical_path"], test=payload["masked_test"]["logical_path"])
            if token:
                record["snapshot_id"] = snapshot
            brief = briefing(record)
            base = build_prompt(**payload, navigation_view=None)[0].encode()
            prompt = build_prompt(**payload, navigation_view=brief)[0].encode()
            record.update(base_sha256=digest(base), prompt_sha256=digest(prompt), prompt_equals_base=prompt == base,
                          brief_bytes=len(brief.encode()) if brief else 0)
            verify(label, record, brief, prompt, base)
            # Archive shared fact rows once, preserving the full ordered path per observation.
            table = {}
            for observation in record["observations"]:
                for path in observation["paths"]:
                    path["fact_ids"] = [table.setdefault(f, len(table)) for f in path.pop("facts")]
            record["fact_table"] = list(table)
            directory = args.output / label
            directory.mkdir(parents=True, exist_ok=True)
            (directory / "facts.json").write_text(json.dumps(record, indent=2) + "\n")
            if brief:
                (directory / "brief.md").write_text(brief)
            print(label, record["brief_bytes"], record["prompt_equals_base"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--jdk", type=Path, required=True, help="JDK bin directory")
    parser.add_argument("--jar", type=Path, required=True, help="Spoon jar with dependencies")
    parser.add_argument("--registry", type=Path, required=True)
    parser.add_argument("--inputs", type=Path, required=True, help="frozen Stage 1 prompt package")
    parser.add_argument("--output", type=Path, required=True)
    run(parser.parse_args())

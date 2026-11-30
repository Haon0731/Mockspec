"""Independent witnesses for the three retained experiment results; never imported by the slicer."""
import argparse
import json
from pathlib import Path


def line(row):
    return int(row["at"].rsplit(":", 2)[1])


def paths(o):
    return [[o["facts"][str(idx)] for idx in p["steps"]] for p in o["paths"]]


def throws(o):
    return {line(x) for steps in paths(o) for x in steps if x["kind"] == "throw"}


def verify(root):
    reports = {k: json.loads((root / k / "chains.json").read_text()) for k in ("zipkin", "apollo", "flask")}
    obs = {k: {line(o["observation"]): o for o in r["observations"]} for k, r in reports.items()}
    for report in reports.values():
        assert len(report["snapshot"]) == 64
        for o in report["observations"]:
            for p in o["paths"]:
                assert 0 < len(p["steps"])
                ids = set(p["steps"])
                assert all(a in ids and b in ids for a, _, b in p["edges"])
                assert all(line(o["facts"][str(i)]) > 0 for i in ids)
    z = obs["zipkin"]
    assert throws(z[41]) == {96, 98} and throws(z[42]) == {98}
    assert line(z[41]["invocation"]) == line(z[42]["invocation"]) == 41
    for steps in paths(z[42]):
        assert any(x["kind"] == "guard" and line(x) == 96 and x["text"].startswith("false") for x in steps)
        assert any(x["kind"] == "guard" and line(x) == 97 and x["text"].startswith("true") for x in steps)
        assert {95, 100} <= {line(x) for x in steps if x["kind"] == "call" and "getCassandraVersion" in x["text"]}
    assert all("loop limited" in u["text"] for o in z.values() for u in o["unknowns"])
    a = obs["apollo"]
    for n in (104, 105):
        assert line(a[n]["invocation"]) == 80
        assert any({155, 162, 179, 185, 187, 234, 237, 243, 250, 254} <= {line(x) for x in steps}
                   and any(line(x) == 185 and x["text"].startswith("true") for x in steps)
                   for steps in paths(a[n]))
    for n in (106, 107):
        assert not a[n]["paths"] and any("getField" in u["text"] for u in a[n]["unknowns"])
    f = obs["flask"]
    assert set(f) == {102, 120, 126}
    for n in f.values():
        assert line(n["invocation"]) == 103
        assert not n["unknowns"]
        assert any(any(line(x) == 283 and x["kind"] == "propagate" for x in steps)
                   and all(line(x) != 285 for x in steps) for steps in paths(n))
        assert any(any(line(x) == 285 and x["kind"] == "propagate" for x in steps)
                   and any(line(n["facts"][str(i)]) == 283 for i in p["on_path"])
                   for p, steps in zip(n["paths"], paths(n)))
    assert f[120]["observation"]["conditions"][0]["text"].startswith("true")
    assert f[126]["observation"]["conditions"][0]["text"].startswith("false")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    verify(parser.parse_args().directory)
    print("Zipkin, Apollo and Flask evidence verified")


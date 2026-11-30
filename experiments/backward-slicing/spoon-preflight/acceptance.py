"""Independent case-specific preflight oracles, outside of path inference."""
import re


def verify(label, record, brief, prompt, base):
    if label in {"no-observation", "unrelated-observation"}:
        assert record["entries"] == [dict(line=3, method="refresh",
                                          candidate_calls=[dict(line=3, expression="store.update()")])]
        if label == "no-observation":
            assert not record["observations"]
        else:
            assert [o["paths"] for o in record["observations"]] == [[]]
        assert brief is None and prompt == base
        return
    assert brief and len(brief.encode()) <= 2048
    prefix = base.removesuffix(b"null\n")
    assert prompt == prefix + brief.encode() + b"\n"
    assert not re.search(r'\b(verify|times|never|atLeast|atMost)\s*\(|\b(must|exactly)\b|L\?', brief, re.I)
    by_line = {o["line"]: o["paths"] for o in record["observations"]}
    if label == "apollo":
        assert set(by_line) == {104, 105, 106, 107}
        assert not by_line[106] and not by_line[107]
        assert {p["entry"] for paths in by_line.values() for p in paths} == {80}
        assert [e["line"] for e in record["entries"]] == [80, 91]
        for fragment in ["Test 104,105 via test 80", "155 helper queryConfig",
                         "170 bind namespace = namespaceUtil.filterNamespaceName",
                         "172 bind namespace = namespaceUtil.normalizeNamespace",
                         "179 bind hasGrayReleaseRule", "185 guard true", "187 helper loadConfig",
                         "234 bind apolloConfig = configController.queryConfig", "237 guard false",
                         "243 guard outputFormat = JSON", "250 bind result", "254 return result",
                         "158 guard false", "162 return new ResponseEntity"]:
            assert fragment in brief, fragment
    elif label == "zipkin":
        exits = {obs: {line for path in paths for kind, line, _ in path["facts"] if kind == "throw"}
                 for obs, paths in by_line.items()}
        assert exits == {41: {96, 98}, 42: {98}}
        assert "Test 41 via test 41" in brief and "Test 41,42 via test 41" in brief
        for fragment in ["93 bind metadata", "94 iteration", "95 bind version", "96 guard false",
                         "97 guard true", "96 throw", "98 throw"]:
            assert fragment in brief, fragment
    else:
        raise ValueError(label)

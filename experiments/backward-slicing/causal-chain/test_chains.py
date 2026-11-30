"""Behavior at the same masked-test + CUT seam used by the single-case runner."""
import os
from pathlib import Path
from types import SimpleNamespace
from textwrap import dedent

import pytest
from run import Java, Python, analyze, parse_units


def source(path, text):
    return SimpleNamespace(logical_path=path, text=dedent(text).strip() + "\n", start_line=1)


def py(cut, test, limit=8, *, agent_view=False):
    front = Python(source("test_unit.py", "from unit import target\n" + dedent(test).strip()),
                   source("unit.py", cut))
    return analyze(front, "python", "test_unit.py::test_it", limit, agent_view=agent_view)


def facts(o, path, field="steps"):
    return [o["facts"][str(i)] for i in path[field]]


def test_python_rebinding_and_observation_switch():
    cut = """
        def target(dep):
            value = dep.old()
            value = dep.fresh()
            return value
    """
    body = """
        def test_it():
            first = target(a)
            second = target(b)
            assert READ == 7
    """
    first, = py(cut, body.replace("READ", "first"))
    second, = py(cut, body.replace("READ", "second"))
    assert first["invocation"]["call"] == "target(a)"
    assert second["invocation"]["call"] == "target(b)"
    steps = facts(first, first["paths"][0])
    assert any(v["text"] == "dep.fresh()" for v in steps)
    assert all("old" not in v["text"] for v in steps)
    assert not first["unknowns"]


def test_escapes_catch_and_helper_return():
    cut = """
        def helper(flag):
            try:
                raise ValueError("caught")
            except ValueError:
                pass
            if flag:
                raise TypeError("escaped")
            return 7

        def target(flag):
            return helper(flag)
    """
    raised, = py(cut, """
        def test_it():
            with pytest.raises(TypeError):
                target(flag)
    """)
    assert len(raised["paths"]) == 1
    thrown = [v for v in facts(raised, raised["paths"][0]) if v["kind"] == "throw"]
    assert [v["text"] for v in thrown] == ["raise TypeError('escaped')"]
    returned, = py(cut, """
        def test_it():
            assert target(flag) == 7
    """)
    assert any(v["text"] == "return 7" for v in facts(returned, returned["paths"][0]))
    assert any(v["text"].startswith("false · flag") for v in facts(returned, returned["paths"][0]))


def test_entry_only_and_external_effect_on_state():
    test = """
        def test_it():
            target(order)
            assert order.code == 7
    """
    state, = py("def target(order):\n    order.code = 7", test)
    assert not state["unknowns"]
    assert any(v["kind"] == "bind" for v in facts(state, state["paths"][0]))
    state, = py("def target(order):\n    dep.prepare(order)", test)
    assert any("write" in v["text"] for v in state["unknowns"])
    assert any("prepare" in v["text"] for v in facts(state, state["paths"][0], "on_path"))
    entry, = py("def target(order):\n    if enabled:\n        dep.prepare(order)",
                "def test_it():\n    target(order)")
    assert entry["observation"]["channel"] == "entry"
    assert any(v["text"] == "true · enabled" for v in entry["facts"].values())
    assert not entry["unknowns"]


def test_branch_limit_and_loop():
    cut = """
        def target(items):
            for item in items:
                if item:
                    return 1
            return 2
    """
    obs, = py(cut, "def test_it():\n    assert target(items)", limit=1)
    assert len(obs["paths"]) == 1
    assert any("observation path limit" in i["text"] for i in obs["unknowns"])
    assert any("loop limited" in i["text"] for i in obs["unknowns"])


def test_external_exception_paths():
    cut = """
        def target(dep):
            if dep.ready():
                dep.primary()
            dep.fallback()
    """
    obs, = py(cut, "def test_it():\n    with pytest.raises(Exception):\n        target(dep)")
    paths = [(facts(obs, p), facts(obs, p, "on_path")) for p in obs["paths"]]
    assert any(any("fallback" in s["text"] for s in steps) and any("primary" in n["text"] for n in notes)
               for steps, notes in paths)
    assert any(any("primary" in s["text"] for s in steps) and all("fallback" not in s["text"] for s in steps)
               for steps, _ in paths)
    assert not obs["unknowns"]


def test_java_same_line_reassignment_and_lambda():
    if not os.getenv("CAUSAL_JDK") or not os.getenv("CAUSAL_JAR"):
        pytest.skip("set CAUSAL_JDK and CAUSAL_JAR for the Spoon integration test")
    test = source("UnitTest.java", """
        import static org.junit.Assert.*;
        class UnitTest { void testIt() {
            Unit u = new Unit();
            int x = u.read(1); x = u.read(2);
            assertEquals(7, x);
            assertThrows(RuntimeException.class, () -> u.fail());
            Order order = new Order();
            u.fill(order);
            assertEquals(7, order.code);
        } }
    """)
    cut = source("Unit.java", """
        class Unit {
            Store store;
            int read(int i) { int x = store.old(); x = store.fresh(i); return x; }
            void fill(Order order) { order.code = 7; }
            void fail() { helper(); }
            void helper() { throw new RuntimeException("failed"); }
        }
    """)
    front = Java(parse_units([test, cut], Path(os.environ["CAUSAL_JDK"]), Path(os.environ["CAUSAL_JAR"])))
    normal, thrown, state = analyze(front, "java", "UnitTest#testIt", 8)
    assert normal["invocation"]["call"] == "u.read(2)"
    assert all("old" not in v["text"] for v in facts(normal, normal["paths"][0]))
    assert any(v["kind"] == "throw" for v in facts(thrown, thrown["paths"][0]))
    assert state["observation"]["channel"] == "state" and not state["unknowns"]
    assert any("order.code = 7" in v["text"] for v in facts(state, state["paths"][0]))


def test_changing_cut_guard_changes_the_chain():
    test = "def test_it():\n    assert target(flag)"
    cut = "def target(flag):\n    if CONDITION:\n        return dep.a()\n    return dep.b()"
    for condition in ("flag", "not flag"):
        obs, = py(cut.replace("CONDITION", condition), test)
        chosen = next(facts(obs, path) for path in obs["paths"]
                      if any(v["text"] == "dep.a()" for v in facts(obs, path)))
        assert any(v["kind"] == "guard" and v["text"] == "true · " + condition for v in chosen)


def test_many_branches_bound_before_delivery():
    branches = "".join(f"    if flags[{i}]:\n        dep.f({i})\n" for i in range(16))
    obs, = py("def target(flags):\n" + branches + "    return 1",
              "def test_it():\n    assert target(flags) == 1", limit=2)
    assert 0 < len(obs["paths"]) <= 2
    assert any("expansion limit" in x["text"] for x in obs["unknowns"])
    assert all("dep.f" not in x["text"] for x in obs["unknowns"])

def test_visible_expected_literal_selects_exit():
    cut = "def target(flag):\n    if flag:\n        return 7\n    return 8"
    for expected in (7, 8):
        obs, = py(cut, f"def test_it():\n    assert target(flag) == {expected}")
        path, = obs["paths"]
        assert [s["text"] for s in facts(obs, path) if s["kind"] == "return"] == [f"return {expected}"]


def test_agent_view_distinguishes_boundary_raise_and_normal_fallthrough():
    cut = """
        def target(dep):
            dep.first()
            dep.second()
    """
    test = """
        def test_it():
            with pytest.raises(Exception):
                target(dep)
    """
    observed, = py(cut, test, agent_view=True)
    assert observed["method"] == "unit.py:1  def target(dep)"
    assert observed["invocation"].startswith("test_unit.py:4:")
    assert "unknowns" not in observed
    first, second = sorted(observed["paths"], key=lambda p: p["outcome"])
    assert first["outcome"].startswith("L2:5  may propagate if dep.first() raises")
    assert second["outcome"].startswith("L3:5  may propagate if dep.second() raises")
    assert second["context"] == ["L2:5  on path normal completion · dep.first()"]


def test_apollo_status_order_and_independent_body_observation():
    """Read the reviewed case, then change just the status expectation in memory."""
    from dataclasses import replace
    from run import load_inputs

    required = ("CAUSAL_REGISTRY", "CAUSAL_INVENTORY", "CAUSAL_JDK", "CAUSAL_JAR")
    if not all(os.environ.get(key) for key in required):
        pytest.skip("requires the reviewed Java registry, inventory, JDK and Spoon jar")
    args = SimpleNamespace(case="com.ctrip.framework.apollo.configservice.controller.ConfigFileControllerTest"
                                "#testQueryConfigWithGrayRelease@67a78efb",
                           snapshot=None, cut=None, registry=Path(os.environ["CAUSAL_REGISTRY"]),
                           inventory=os.environ["CAUSAL_INVENTORY"], jdk=Path(os.environ["CAUSAL_JDK"]),
                           jar=Path(os.environ["CAUSAL_JAR"]))
    test, cut, language, selector, _ = load_inputs(args)
    lines = test.text.splitlines(keepends=True)
    idx = 104 - test.start_line
    assert "HttpStatus.OK, response.getStatusCode()" in lines[idx]
    lines[idx] = lines[idx].replace("HttpStatus.OK", "HttpStatus.NOT_FOUND", 1)
    variant = replace(test, text="".join(lines))

    def observe(mask):
        front = Java(parse_units([mask, cut], args.jdk, args.jar))
        return analyze(front, language, selector, 4, agent_view=True)

    original, changed = observe(test), observe(variant)
    status, other = original[0], changed[0]
    assert original[1:] == changed[1:]
    assert ":105:" in original[1]["observation"] and "response.getBody()" in original[1]["observation"]
    assert status["invocation"] == other["invocation"] and ":80:" in status["invocation"]
    assert status["unknowns"] == other["unknowns"]
    for observation, expected in [(status, [162, 162, 159, 159]), (other, [159, 159, 162, 162])]:
        exits = [int(path["outcome"].split(":")[0][1:]) for path in observation["paths"]]
        print(observation["observation"], exits)
        assert exits == expected

    def path_guards(observation):
        return sorted((p["outcome"], tuple(p["conditions"])) for p in observation["paths"])

    assert path_guards(status) == path_guards(other)


def test_shared_context_keeps_path_specific_calls_and_uses_a_full_source():
    from hints import compact_contexts

    common = ["L2:1  value a = src()", "L3:1  value b = use(a)"]
    first_call = "L4:1  on path normal completion · dep.first()"
    next_call = "L4:1  on path normal completion · dep.second()"
    paths = [
        {"outcome": "L6:1  returns b", "context": [*common, call]}
        for call in (first_call, next_call, next_call)
    ]
    paths.append({"outcome": "L7:1  returns c", "context": [*common, next_call]})
    compact_contexts(paths)
    assert paths[0]["context"] == [*common, first_call]
    assert paths[1]["context"] == paths[2]["context"] == ["L2:1  shared with path 1, context 1–2", next_call]
    assert paths[3]["context"] == [*common, next_call]


def test_java_try_tracks_selected_operand_without_inventing_buffer_state():
    if not os.getenv("CAUSAL_JDK") or not os.getenv("CAUSAL_JAR"):
        pytest.skip("requires JDK and Spoon jar")
    test = source("ReaderTest.java", """
        import static org.junit.Assert.*;
        class ReaderTest { void check() {
            Buf input = Buf.create().putToken(42).putData();
            input.rewind();
            new Noise().unrelated();
            Reader decoder = new Reader();
            Record out = decoder.decode(input);
            assertEquals(7, out.field("key"));
        } }
    """)
    cut = source("Reader.java", """
        class Reader {
            Provider dep;
            Record decode(Buf input) {
                try {
                    input.skip();
                    int token = input.take();
                    Object format = dep.lookup(token);
                    Object descriptor = format instanceof Special ? ((Special) format).unwrap() : null;
                    Codec reader = new Codec(descriptor);
                    return reader.read(input);
                } catch (Exception e) {
                    return new Record();
                }
            }
        }
    """)
    front = Java(parse_units([test, cut], Path(os.environ["CAUSAL_JDK"]), Path(os.environ["CAUSAL_JAR"])))
    observed, = analyze(front, "java", "ReaderTest#check", 4)
    assert observed["invocation"]["at"].startswith("ReaderTest.java:7:")
    assert len(observed["paths"]) == 2
    for p in observed["paths"]:
        rows = facts(observed, p)
        assert any(f["kind"] == "return" and f["text"] == "reader.read(input)" for f in rows)
        assert not any("new Record()" in f["text"] for f in rows)
        assert any("input.skip()" in f["text"] for f in facts(observed, p, "on_path"))
        assert any("putToken(42)" in f["text"] and f["at"].startswith("ReaderTest.java:3:") for f in rows)
        assert any("input.rewind()" in f["text"] and f["at"].startswith("ReaderTest.java:4:") for f in rows)
        assert not any("unrelated" in f["text"] for f in rows)
        guard, = [f for f in rows if f["kind"] == "guard"]
        assert "format instanceof" in guard["text"]
        assert any("unwrap()" in f["text"] for f in rows if f["kind"] == "call") == guard["text"].startswith("true")
        by_text = {f["text"]: i for i, f in observed["facts"].items() if int(i) in p["steps"]}
        assert [int(by_text["dep.lookup(token)"]), "operand", int(by_text["token = input.take()"])] in p["edges"]
    reasons = observed["unknowns"]
    assert any(v["at"].startswith("Reader.java:6:") and "receiver state" in v["text"] for v in reasons)
    assert any(v["at"].startswith("ReaderTest.java:8:") and 'out.field("key")' in v["text"] for v in reasons)
    assert any("catch dispatch" in v["text"] for v in reasons)


def test_java_try_does_not_bypass_finally_or_claim_throw_escapes():
    if not os.getenv("CAUSAL_JDK") or not os.getenv("CAUSAL_JAR"):
        pytest.skip("requires JDK and Spoon jar")
    test = source("UnitTest.java", """
        import static org.junit.Assert.*;
        class UnitTest { void check() {
            Unit u = new Unit();
            assertEquals(2, u.finalized());
            assertThrows(IllegalStateException.class, () -> u.handled());
        } }
    """)
    cut = source("Unit.java", """
        class Unit {
            int finalized() { try { return 1; } finally { return 2; } }
            int handled() { try { throw new IllegalStateException(); }
                catch (IllegalStateException e) { return 3; } }
        }
    """)
    front = Java(parse_units([test, cut], Path(os.environ["CAUSAL_JDK"]), Path(os.environ["CAUSAL_JAR"])))
    finalized, handled = analyze(front, "java", "UnitTest#check", 4, agent_view=True)
    assert not finalized["paths"] and any("finally" in reason for reason in finalized["unknowns"])
    assert not handled["paths"] and any("catch dispatch" in reason for reason in handled["unknowns"])


def test_java_frozen_druid_reaches_avro_reader_and_preserves_external_boundaries():
    from run import load_inputs

    required = ("CAUSAL_REGISTRY", "CAUSAL_INVENTORY", "CAUSAL_JDK", "CAUSAL_JAR")
    if not all(os.environ.get(key) for key in required):
        pytest.skip("requires the reviewed Java registry, inventory, JDK and Spoon jar")
    args = SimpleNamespace(
        case="org.apache.druid.data.input.avro.SchemaRegistryBasedAvroBytesDecoderTest#testParse@99198c02",
        snapshot=None, cut=None, registry=Path(os.environ["CAUSAL_REGISTRY"]),
        inventory=os.environ["CAUSAL_INVENTORY"], jdk=Path(os.environ["CAUSAL_JDK"]),
        jar=Path(os.environ["CAUSAL_JAR"]))
    test, cut, language, selector, snapshot = load_inputs(args)
    assert snapshot == "e8dabd94929cdcb8e12fb5cd9b37495a9c697a7d3672f999872ed9f58d8125e0"
    front = Java(parse_units([test, cut], args.jdk, args.jar))
    reports = analyze(front, language, selector, 4)
    hints = analyze(front, language, selector, 4, agent_view=True)
    assert len(reports) == len(hints) == 4
    assert all(h["paths"] == hints[0]["paths"] for h in hints)
    for o, h, n, field in zip(reports, hints, range(53, 57), ("id", "eventType", "someInt", "someLong")):
        assert o["invocation"]["at"].startswith(test.logical_path + ":52:")
        assert o["observation"]["at"].startswith(test.logical_path + f":{n}:")
        assert f'actual.get("{field}")' in o["observation"]["read"]
        assert len(o["paths"]) == 2
        assert all(p["outcome"].startswith("L81:") and "returns reader.read(" in p["outcome"] for p in h["paths"])
        assert any(u.startswith("L75:") and "receiver state" in u for u in h["unknowns"])
        assert any(f":{n}:" in u and f'actual.get("{field}")' in u and "semantics unavailable" in u
                   for u in h["unknowns"])
        assert any(u.startswith("L81:") and "external result semantics unavailable" in u for u in h["unknowns"])
        for p in o["paths"]:
            rows = {int(i): o["facts"][i] for i in map(str, p["steps"])}
            def find(kind, line, snippet):
                result, = (i for i, r in rows.items() if r["kind"] == kind
                           and int(r["at"].rsplit(":", 2)[1]) == line and snippet in r["text"])
                return result
            ret = find("return", 81, "reader.read")
            read = find("call", 81, "reader.read")
            ctor = find("bind", 80, "new GenericDatumReader")
            schema = find("bind", 79, "schema =")
            parsed = find("bind", 78, "parsedSchema =")
            registry = find("call", 78, "registry.getSchemaById")
            id_value = find("bind", 75, "id = bytes.getInt")
            read_int = find("call", 75, "bytes.getInt")
            actual_arg = find("test_argument", 52, "bb")
            written = find("input_origin", 48, "putInt(1234)")
            rewind = find("input_context", 49, "bb.rewind()")
            expected_edges = [
                [ret, "reads", read], [read, "operand", ctor], [ctor, "reads", schema],
                [parsed, "reads", registry], [registry, "operand", id_value], [id_value, "reads", read_int],
                [read_int, "operand", actual_arg], [actual_arg, "argument_origin", written],
                [actual_arg, "prior_receiver_context", rewind],
            ]
            for edge in expected_edges:
                assert edge in p["edges"]
            assert all([read_int, rel, i] not in p["edges"] for i in (written, rewind) for rel in ("reads", "operand"))
            guard, = (v["text"] for v in rows.values() if v["kind"] == "guard")
            assert "parsedSchema instanceof AvroSchema" in guard
            if guard.startswith("true"):
                arm = find("selection", 79, "rawSchema()")
                raw = find("call", 79, "rawSchema()")
                assert [schema, "reads", arm] in p["edges"] and [arm, "reads", raw] in p["edges"]
                assert [raw, "operand", parsed] in p["edges"]
            else:
                arm = find("selection", 79, "null")
                assert [schema, "reads", arm] in p["edges"]
                assert not any(v["kind"] == "call" and "rawSchema()" in v["text"] for v in rows.values())
            assert any("bytes.get()" in v["text"] for v in facts(o, p, "on_path"))


@pytest.mark.parametrize("op", ["in", "not in", "is", "is not"])
def test_loader_comparison_in_loop_requires_matching_product_path(op):
    cut = source("pkg/feature.py", "def target(dep): return dep.items()")
    text = f"""
        from test_utils import load_function_from_source_ast
        def test_it():
            target = load_function_from_source_ast("pkg/feature.py", "target")
            result = target(dep)
            for item in expected:
                assert item {op} result
    """
    def query(body):
        return Python(source("test_unit.py", body), cut).queries("test_unit.py::test_it")[0]
    assert query(text).invocation.key == "target"
    assert query(text.replace("pkg/feature.py", "pkg/other.py")).invocation is None
    assert query(text.replace("result = target(dep)", "target = other\n            result = target(dep)")).invocation is None

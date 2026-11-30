"""Evaluator-only Dubbo replay and probes. Call with completed trial identifiers."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

from generate import CASE, CUT, OUTPUT, SNAP, WORK, PINS

EVAL_TOOLS = Path("/tmp/mockspec-8java/scorer")
sys.path.insert(0, str(EVAL_TOOLS))
from scripts.test_support_metadata import candidate_runner as runner
from scripts.eval.RQ3.rq3_interaction_graph_report import analyze_case, RQ3InputPair, layer_case_payload

GOLD = Path("/mnt/data/users/ninghao/rq4-candidate/java-gold/org.apache.dubbo.rpc.filter.GenericFilterTest_testInvokeWithDefault_ebafc18c_054af5a9e4.json")
TEST = Path("repo/src/test/java/org/apache/dubbo/rpc/filter/GenericFilterTest.java")
TRACE = Path("/tmp/mockspec-path-audit/lines.jar")
OWNER = "org/apache/dubbo/rpc/filter/GenericFilter"


def replay(w, command, out, trace=False):
    argv = ["docker", "run", "--rm", "--network", "none", "--user", f"{os.getuid()}:{os.getgid()}",
            "-e", "STUBTESTER_CANDIDATE_RUNTIME=1", "-v", f"{w}:/workspace", "-w", "/workspace"]
    if trace:
        argv += ["-v", f"{TRACE}:/tmp/lines.jar:ro"]
    proc = subprocess.run(argv + [PINS["image_id"], "timeout", "-k", "2", "150", "sh", "-c", command], capture_output=True, timeout=175)
    out.write_bytes(proc.stdout + proc.stderr)
    if proc.returncode == 124:
        with out.open("ab") as stream:
            stream.write(b"\nIsolated replay reached its 150-second deadline.\n")
    return proc.returncode


def score(trial):
    raw = OUTPUT/"runs"/trial
    dest = OUTPUT/"evaluation"/trial
    dest.mkdir(parents=True, exist_ok=True)
    w = WORK/"evaluator"/trial
    assert (raw/"attempt.json").exists()
    manifest = json.loads((SNAP/"control/tree-manifest.json").read_bytes())
    for e in manifest["entries"]:
        rel = e["relpath"]
        source = raw/rel if rel in ("mock_stub.txt","verify.txt") else SNAP/"tree"/rel
        target = w/rel
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            target.chmod(0o600)
        shutil.copy2(source, target)
    for folder in ("control_outputs","scratch"):
        (w/folder).mkdir(exist_ok=True)
    rc = replay(w,"python3 apply_regions.py && python3 run_target_test.py",dest/"original.log")
    test = w/TEST
    uid = json.loads(GOLD.read_text())
    assert uid["case_id"] == CASE
    cut = w/"repo"/CUT
    os.environ["TEST_SUPPORT_METADATA_ARTIFACT_ROOT"] = str(dest/"ast")
    os.environ["TEST_SUPPORT_METADATA_SPOON_COMMAND"] = "/tmp/mockspec-step5b-tools/jdk/bin/java -jar /home/haon/projects/Stub-Tester/scripts/test_support_metadata/spoon_backend/target/spoon-metadata-helper-0.1.0.jar"
    ex = runner.invoke_candidate_backend_extractor(runner.TestSupportMetadataExtractor(backend="spoon"),
        case_root=w/"repo", test_file=test, test_method="testInvokeWithDefault", cut_file=cut,
        dependency_files=[], case_id=CASE)
    meta = runner.coerce_case_metadata(ex.metadata, cut_file=str(cut),related_dependency_files=[])
    meta.benchmark_case_path = uid["benchmark_case_path"]
    projected, logs, _ = runner.project_metadata_from_semantic_facts(fallback_metadata=meta,
        fallback_logs=ex.log_records, semantic_facts=ex.semantic_facts)
    regions = runner.find_generated_regions_oneshot(test)
    filtered, _ = runner.rebuild_generated_region_metadata_dual(projected, logs, regions)
    candidate = dest/"candidate_metadata.json"
    obj = filtered.to_dict()
    obj.update(candidate_scope=runner.GENERATED_REGION_SCOPE, pre_rebuild_semantic_facts=dict(ex.semantic_facts or {}))
    candidate.write_text(json.dumps(obj,indent=2))
    report = analyze_case(RQ3InputPair(CASE, GOLD, candidate, test_passed=rc==0))
    (dest/"fine.json").write_text(json.dumps(dict(test=rc==0,components=report.to_dict(),layers=layer_case_payload(report)),indent=2))

    # One diagnostic replay preserves all original assertions. Measure each predicate independently before them.
    source = test.read_text()
    listener = "genericFilter.listener().onResponse(appResponse, invoker, invocation);"
    assert source.count(listener) == 1
    after = """
    System.out.println("DUBBO_PROBE listener=true");
    Object measured = appResponse.getValue();
    System.out.println("DUBBO_PROBE type=" + (measured != null && measured.getClass() == HashMap.class));
    System.out.println("DUBBO_PROBE age=" + (measured instanceof HashMap && java.util.Objects.equals(((HashMap) measured).get("age"), 10)));
    System.out.println("DUBBO_PROBE name=" + (measured instanceof HashMap && java.util.Objects.equals(((HashMap) measured).get("name"), "person")));
    """
    test.chmod(0o600)
    test.write_text(source.replace(listener,'System.out.println("DUBBO_PROBE response=" + (appResponse != null));\n    '+listener+after))
    helper = w/"run_target_test.py"
    opts = ["--add-exports=java.base/jdk.internal.org.objectweb.asm=ALL-UNNAMED",
            "--add-exports=java.base/jdk.internal.org.objectweb.asm.tree=ALL-UNNAMED","-javaagent:/tmp/lines.jar="+OWNER]
    needle = "code, out = _run(cmd, REPO_ROOT)"
    helper.chmod(0o600)
    script = helper.read_text()
    assert needle in script
    java = (["timeout", "-k", "2", "18", "java"] if rc == 124 else ["java"])
    helper.write_text(script.replace(needle,"code, out = _run(("+repr(java)+" + "+repr(opts)+" + cmd[1:]) if cmd[0] == 'java' else cmd, REPO_ROOT)"))
    probe_rc = replay(w,"python3 run_target_test.py",dest/"probe.log",trace=True)
    log = (dest/"probe.log").read_text()
    seen = dict(re.findall(r"^DUBBO_PROBE (\w+)=(true|false)$",log,re.M))
    reached = [line for line in log.splitlines() if line.startswith("PATH "+OWNER)]
    result = {k:(seen[k]=="true" if k in seen else None) for k in ("response","listener","type","age","name")}
    result.update(rewrite_141=f"PATH {OWNER} invoke 141" in reached if reached else None,
                  generalize_194=f"PATH {OWNER}$GenericListener onResponse 194" in reached if reached else None,
                  probe_code=probe_rc, original_code=rc)
    # Separate perturbation for argument breadth. Its JUnit verdict is not an outcome.
    mismatch = """
    if (Mockito.mockingDetails(invoker).isMock()) {
        RpcInvocation other = new RpcInvocation("__unrelated__", new Class<?>[0], new Object[0]);
        try {
            invoker.invoke(other);
        } catch (Throwable diagnosticFailure) {
            System.out.println("DUBBO_OTHER threw=" + diagnosticFailure.getClass().getName());
        }
        for (org.mockito.invocation.Invocation call : Mockito.mockingDetails(invoker).getInvocations()) {
            if (call.getMethod().getName().equals("invoke") && call.getArguments().length == 1
                    && call.getArguments()[0] == other) {
                System.out.println("DUBBO_OTHER matched=" + (call.stubInfo() != null));
            }
        }
    }
    """
    location = listener if rc != 124 else "Result asyncResult = genericFilter.invoke(invoker, invocation);"
    assert source.count(location) == 1
    test.write_text(source.replace(location, location + mismatch))
    helper.write_text(script.replace(needle, "code, out = _run(("+repr(java)+" + cmd[1:]) if cmd[0] == 'java' else cmd, REPO_ROOT)"))
    result["unrelated_probe_location"] = "after CUT return" if rc == 124 else "after listener return"
    replay(w, "python3 run_target_test.py", dest/"unrelated-invocation.log")
    other = re.search(r"^DUBBO_OTHER matched=(true|false)$",
                      (dest/"unrelated-invocation.log").read_text(), re.M)
    result["matches_unrelated_invocation"] = other.group(1) == "true" if other else None
    (dest/"behavior.json").write_text(json.dumps(result,indent=2)+"\n")
    print(trial,result,flush=True)


if __name__ == "__main__":
    for trial_id in sys.argv[1:]:
        score(trial_id)

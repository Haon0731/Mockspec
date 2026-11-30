"""Launch only the twelve preregistered Dubbo sessions on the study host."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

from mock_spec.adapters.frozen_dataset import FrozenDataset

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[4]
OUTPUT = PROJECT / "out/mockbench-study/dubbo-behavior-constraints"
WORK = Path("/tmp/mockspec-dubbo-constraints-1130")
REGISTRY = Path("/home/haon/projects/Stub-Tester/.omx/developer-realistic-registry-max")
DATASET = "java-bechmark-strong"
INVENTORY = "e8ed1a717304ae6437602a4da6389aae46d96f4a805bc140883d0a626742811f"
CASE = "org.apache.dubbo.rpc.filter.GenericFilterTest#testInvokeWithDefault@ebafc18c"
CUT = "src/main/java/org/apache/dubbo/rpc/filter/GenericFilter.java"
RUNNER = Path("/home/haon/projects/Stub-Tester/outputs/RQ4/candidate_migration_20260913/relocated candidate proof 01/repo")
BINARY = Path("/tmp/mockspec-8java/tools/opencode")
IMAGE = "stubtester-feedback-java-agent:11"
ARMS = ["Base", "Observation", "Evidence", "Constraint"]
ORDER = [ARMS, ARMS[2:] + ARMS[:2], [ARMS[i] for i in (1, 3, 0, 2)]]
PINS = json.loads((HERE.parent / "java8-path-audit/protocol.json").read_text())
PIN = next(c for c in PINS["cases"] if c["id"] == CASE)
SNAP = REGISTRY / "formal-snapshots" / DATASET / PIN["snapshot"]


def digest(blob):
    return hashlib.sha256(blob).hexdigest()


def texts():
    db = FrozenDataset(REGISTRY, dataset=DATASET, inventory_revision=INVENTORY)
    with db.load_case(CASE) as case:
        assert case.snapshot_id == PIN["snapshot"]
        lines = case.read_source(CUT).text.splitlines()
        assert 'get("name")' in case.masked_test.text.splitlines()[71]
    evidence = ["Relevant CUT evidence (GenericFilter.java, original source line numbers)"]
    for first, last in [(58, 60), (63, 73), (77, 86), (141, 142), (148, 148),
                        (154, 168), (172, 172), (179, 181), (187, 187), (193, 196)]:
        evidence.extend(f"L{i} {lines[i-1]}" for i in range(first, last + 1))
    evidence.append("Data flow: on the guarded rewrite, the method and args flow into the new invocation at L141; the fallback L148 passes the original invocation. The result of the chosen dependency call flows back to the test at L66, through get() at L68, and into onResponse at L69. If the listener guard holds and its serialization predicates select the final else, L194 reads, transforms and writes the response value before the test reads it at L70-72. External operations including reflection, realization and generalization have unknown implementations here.")
    base = (SNAP / "tree/TASK.md").read_bytes()
    assert digest(base) == PIN["base"]
    result = {"Base": base}
    for i, fragment in enumerate([(HERE / "observation.txt").read_bytes(), ("\n".join(evidence) + "\n").encode(), (HERE / "constraint.txt").read_bytes()], 1):
        result[ARMS[i]] = result[ARMS[i-1]] + b"\n" + fragment
    return result


def main():
    os.umask(0o077)
    prompts = texts()
    tools = RUNNER / "scripts/test_support_metadata"
    for path, pin in [(BINARY, "opencode_sha256"), (tools/"candidate_runner.py", "runner_sha256"), (tools/"feedback_repo_broker.py", "broker_sha256")]:
        assert digest(path.read_bytes()) == PINS[pin]
    assert subprocess.check_output(["docker", "image", "inspect", "--format", "{{.Id}}", IMAGE], text=True).strip() == PINS["image_id"]
    files = json.loads((SNAP / "control/tree-manifest.json").read_text())["entries"]
    for e in files:
        p = Path(e["relpath"])
        assert not p.is_absolute() and ".." not in p.parts and (SNAP/"tree"/p).is_file()
    # The frozen loader checked test, CUT and control identity. No dependency hash scan.
    for arm, task in prompts.items():
        p = OUTPUT / "tasks" / arm / "TASK.md"
        p.parent.mkdir(exist_ok=True, parents=True)
        if p.exists():
            assert p.read_bytes() == task
        else:
            p.write_bytes(task)
    sys.path.insert(0, str(RUNNER))
    from scripts.test_support_metadata import candidate_runner as runner
    original = runner._write_opencode_broker_config
    def configure(**kwargs):
        kwargs["provider_api_key"] = "{env:DEEPSEEK_API_KEY}"
        return original(**kwargs)
    runner._write_opencode_broker_config = configure
    keyline, = (PROJECT/".env").read_text().splitlines()
    name, key = keyline.split("=", 1)
    assert name == "DEEPSEEK_API_KEY" and key
    for block, order in enumerate(ORDER, 1):
        for arm in order:
            trial = f"{block}-{arm}"
            raw = OUTPUT / "runs" / trial
            if (raw/"attempt.json").exists():
                continue
            w = WORK / trial / "workspace"
            w.mkdir(parents=True, exist_ok=False)
            raw.mkdir(exist_ok=False, parents=True)
            for e in files:
                rel = e["relpath"]
                (w/rel).parent.mkdir(exist_ok=True, parents=True)
                shutil.copy2(SNAP/"tree"/rel, w/rel)
            for f in ("TASK.md", "mock_stub.txt", "verify.txt"):
                (w/f).chmod(0o600)
            for f in ("mock_stub.txt", "verify.txt"):
                assert not (w/f).read_bytes()
            (w/"TASK.md").write_bytes(prompts[arm])
            (w/"TASK.md").chmod(0o444)
            for f in ("scratch", "control_outputs"):
                (w/f).mkdir()
            print("starting", trial, flush=True)
            start = time.monotonic()
            try:
                runner.run_feedback_repo_cli_agent_case(agent_command=str(BINARY),agent_model="openai/deepseek-v4-pro",agent_timeout_sec=300,task_path=w/"TASK.md",workspace_root=w,trajectory_path=raw/"agent.traj.json",env_overrides={"DEEPSEEK_API_KEY":key,"OPENAI_BASE_URL":"https://api.deepseek.com/v1"},base_environment={"PATH":str(Path(sys.executable).parent)+":/usr/bin:/bin","LANG":"C.UTF-8","PYTHONDONTWRITEBYTECODE":"1"},agent_frame="opencode",feedback_repo_docker_image=IMAGE,feedback_repo_docker_network="none",writable_files=("mock_stub.txt","verify.txt"),protocol_version="developer_realistic_workspace_v1")
                state = "returned"
            except Exception as exc:
                state = type(exc).__name__
            elapsed = time.monotonic() - start
            for f in ("mock_stub.txt", "verify.txt"):
                shutil.copyfile(w/f, raw/f)
            for f in raw.iterdir():
                if f.is_file() and key.encode() in f.read_bytes():
                    raise RuntimeError("sensitive trace needs local redaction")
            info = dict(state=state, seconds=round(elapsed, 2), task_sha256=digest(prompts[arm]), snapshot=PIN["snapshot"])
            (raw/"attempt.json").write_text(json.dumps(info)+"\n")
            print(trial, state, info["seconds"], flush=True)
            if not (raw/"mock_stub.txt").stat().st_size and elapsed < 45:
                raise RuntimeError("early empty result, inspect provider status")

if __name__ == "__main__":
    main()

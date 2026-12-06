import copy
import json


def run(ns, workflow, checkpoint_policy):
    """Sweep a copy of the workflow, check the sweep left the caller's spec alone, and return plain data."""
    spec = copy.deepcopy(workflow)
    report = ns["sweep_crash_points"](spec, dict(checkpoint_policy))
    if spec != workflow:
        raise AssertionError("sweep_crash_points mutated the workflow spec; a test harness must not edit what it tests")
    return json.loads(json.dumps(report))

"""Long-lived replanning worker protocol.

The parent process sends one JSON request per line and receives one JSON
response per line.  Imports stay resident between tasks; stdout is reserved
for the protocol and diagnostics go to stderr.
"""
import contextlib
import faulthandler
import json
import orjson
import sys
import time

from .worker import calculate
from .diagnostics import candidate_reporting


def main():
    faulthandler.enable()
    with contextlib.redirect_stdout(sys.stderr):
        from app.schemas import PlanningInput
        from .trajectory_planning import plan_trajectory
    print('{"ready":true}',flush=True)
    for line in sys.stdin:
        if not line.strip():
            continue
        try:
            payload = orjson.loads(line)
            runtime_values = payload.pop('_runtime_configuration', None)
            if runtime_values is not None:
                from app.shared.runtime_configuration import adopt_worker_values
                adopt_worker_values(runtime_values)
            protocol_stdout = sys.stdout
            def checkpoint(value):
                protocol_stdout.write(orjson.dumps({'checkpoint': value}, option=orjson.OPT_SERIALIZE_NUMPY).decode('utf-8')+'\n')
                protocol_stdout.flush()
            with contextlib.redirect_stdout(sys.stderr), candidate_reporting(checkpoint):
                try:
                    response = {"result": calculate(payload)}
                except (ValueError, RuntimeError) as exc:
                    response = {"error": str(exc)}
            if "result" in response:
                started = time.perf_counter()
                encoded=orjson.dumps(response['result']).decode('utf-8')
                timing=json.dumps({'worker_json_serialization_seconds':time.perf_counter()-started})
                print('{"result":'+encoded+',"worker_timing":'+timing+'}',flush=True)
            else:
                print(json.dumps(response, allow_nan=False), flush=True)
        except Exception as exc:  # keep the daemon alive for the next request
            print(json.dumps({"error": f"worker protocol error ({type(exc).__name__})"}), flush=True)


if __name__ == "__main__":
    main()

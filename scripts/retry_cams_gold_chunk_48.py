"""Resume the failed 2024–2025 CAMS Gold DagRun without replaying good chunks.

Run inside the Airflow scheduler container through stdin. Default is read-only;
--apply updates one mapped command and clears its task plus downstream tasks.
"""
import argparse
import json
import sys

from airflow.models import DagRun, TaskInstance, Variable
from airflow.models.taskinstance import clear_task_instances
from airflow.models.xcom import XCom
from airflow.utils.session import create_session

sys.path.insert(0, "/opt/airflow/dags")
from lakehouse_workflows import ACTIVE_TASK_STATES, running_spark_writers

DAG_ID = "landing_batch_to_gold"
RUN_ID = "manual__2026-11-13T11:11:43+07:00"
MAP_INDEX = 48
RANGE = ("2025-11-03", "2025-11-17")
UPSTREAM = "build_cams_gold_commands"
MAPPED = "publish_cams_gold_chunks"
DOWNSTREAM = ("validate_and_publish", "release_build_lease", "landing_pipeline_complete")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Apply the checked Airflow recovery")
    args = parser.parse_args()

    with create_session() as session:
        run = session.query(DagRun).filter_by(dag_id=DAG_ID, run_id=RUN_ID).one()
        if run.state != "failed":
            raise RuntimeError(f"Expected failed DagRun; found {run.state}")

        lease = session.query(Variable).filter_by(key="aq_active_build").one_or_none()
        owner = {"dag_id": DAG_ID, "run_id": RUN_ID}
        if lease is None or json.loads(lease.get_val()) != owner:
            raise RuntimeError("The original DagRun no longer owns the build lease")

        active = session.query(TaskInstance).filter(
            TaskInstance.dag_id == DAG_ID,
            TaskInstance.run_id == RUN_ID,
            TaskInstance.state.in_(ACTIVE_TASK_STATES),
        ).count()
        if active or running_spark_writers():
            raise RuntimeError("A task or Spark writer is still active")

        mapped = session.query(TaskInstance).filter_by(
            dag_id=DAG_ID, run_id=RUN_ID, task_id=MAPPED
        ).all()
        if len(mapped) != 53 or [(ti.map_index, ti.state) for ti in mapped if ti.state != "success"] != [(MAP_INDEX, "failed")]:
            raise RuntimeError("Mapped chunk states changed; refusing recovery")
        target = next(ti for ti in mapped if ti.map_index == MAP_INDEX)

        downstream = []
        expected_states = ("upstream_failed", "failed", "upstream_failed")
        for task_id, state in zip(DOWNSTREAM, expected_states):
            ti = session.query(TaskInstance).filter_by(
                dag_id=DAG_ID, run_id=RUN_ID, task_id=task_id, map_index=-1
            ).one()
            if ti.state != state:
                raise RuntimeError(f"{task_id}: expected {state}; found {ti.state}")
            downstream.append(ti)

        commands = XCom.get_one(
            key="return_value", dag_id=DAG_ID, task_id=UPSTREAM,
            run_id=RUN_ID, session=session
        )
        if not isinstance(commands, list) or len(commands) != 53:
            raise RuntimeError("Gold command inventory changed")
        command = commands[MAP_INDEX]
        if not isinstance(command, list):
            raise RuntimeError("Mapped command is not a Spark argument list")
        if (command[command.index("--start") + 1], command[command.index("--end") + 1]) != RANGE:
            raise RuntimeError("Mapped command has a different date range")
        memory_index = command.index("--driver-memory") + 1
        if command[memory_index] != "2g":
            raise RuntimeError("Original Spark heap is no longer 2g")

        print(f"DagRun: {RUN_ID}")
        print(f"Retry: {MAPPED}[{MAP_INDEX}] {RANGE[0]} to {RANGE[1]} (end exclusive)")
        print("Spark driver heap: 2g -> 4g")
        print("Preserved: 52 successful Gold chunks and existing Bronze/Silver snapshots")
        print("Cleared after retry: " + ", ".join(DOWNSTREAM))
        if not args.apply:
            print("READ_ONLY: pass --apply to prepare the scheduler retry")
            return

        changed = list(commands)
        changed[MAP_INDEX] = list(command)
        changed[MAP_INDEX][memory_index] = "4g"
        XCom.set(
            key="return_value", value=changed, task_id=UPSTREAM,
            dag_id=DAG_ID, run_id=RUN_ID, session=session
        )
        clear_task_instances([target, *downstream], session=session)
        print("APPLIED: Airflow scheduler can resume this DagRun")


if __name__ == "__main__":
    main()

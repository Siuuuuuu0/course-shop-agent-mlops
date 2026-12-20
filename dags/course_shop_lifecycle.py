from __future__ import annotations

from datetime import datetime
from pathlib import Path

from airflow import DAG
from airflow.models.param import Param
from airflow.operators.bash import BashOperator

PROJECT_ROOT = Path(__file__).resolve().parents[1]
RUN_DIR = "artifacts/airflow/{{ ts_nodash }}-{{ params.model }}-{{ params.threshold | string | replace('.', '_') }}"

with DAG(
    dag_id="course_shop_lifecycle",
    start_date=datetime(2026, 12, 1),
    schedule=None,
    catchup=False,
    max_active_runs=1,
    tags=["ml-lifecycle", "course-shop"],
    params={
        "model": Param("candidate", enum=["baseline", "candidate", "llm"]),
        "threshold": Param(0.80, type="number", minimum=0, maximum=1),
    },
) as dag:
    tasks = {}
    for step in ("prepare", "evaluate", "validate", "publish"):
        tasks[step] = BashOperator(
            task_id=step,
            cwd=str(PROJECT_ROOT),
            bash_command=(
                f"python -m pipeline.airflow_tasks {step} "
                f"--model {{{{ params.model }}}} --threshold {{{{ params.threshold }}}} "
                f"--run-dir {RUN_DIR}"
            ),
        )
    tasks["prepare"] >> tasks["evaluate"] >> tasks["validate"] >> tasks["publish"]


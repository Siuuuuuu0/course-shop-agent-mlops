#!/usr/bin/env bash
set -euo pipefail

project_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
airflow_bin="${COURSE_SHOP_AIRFLOW_BIN:-$HOME/.venvs/course-shop-airflow/bin/airflow}"
export AIRFLOW_HOME="${AIRFLOW_HOME:-$HOME/.airflow-course-shop}"
export AIRFLOW__CORE__DAGS_FOLDER="$project_root/dags"
export AIRFLOW__CORE__LOAD_EXAMPLES=False
export PATH="$(dirname "$airflow_bin"):$PATH"
cd "$project_root"
exec "$airflow_bin" "$@"

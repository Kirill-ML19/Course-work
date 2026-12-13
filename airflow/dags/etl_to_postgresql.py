import os
import json
import pandas as pd
from dotenv import load_dotenv

from Data.loader import Loader
from Data.target.validator import Validator
from Database.Postgresql.crud import CRUD

from airflow.sdk import Asset, dag
from airflow.providers.standard.operators.python import PythonOperator
from airflow.providers.postgres.hooks.postgres import PostgresHook

from sensors.table_exist_sensor import TableExistSensor


load_dotenv()

target_asset = Asset(
    uri = os.getenv("TARGETS_PATH"),
    name = "Целевые переменные",
    group = "Target group",
    extra = {
        "owner": "VoronkovKV",
        "format": "json",
        "description": "Результаты психологического теста для каждого пользователя"
    }
)

def extract_data():
    df = Loader(target_asset.uri).df
    df["result"] = df["result"].apply(
        lambda x: json.dumps(x, ensure_ascii=False)
        if isinstance(x, (dict, list))
        else str(x) if pd.notna(x) else None 
    )
    output_path = "/opt/airflow/Data/raw_data.parquet"
    df.to_parquet(output_path, index=False)
    return output_path

def transform_data(path: str):
    df = pd.read_parquet(path)
    df["result"] = df["result"].apply(
        lambda x: json.loads(x) if isinstance(x, str) else x
    )
    result = Validator(df).build
    return result

def load_vk_users(result: dict)->None:
    vk_ids = result["vk_id"]
    hook = PostgresHook(postgres_conn_id = "project_db")
    engine = hook.get_sqlalchemy_engine()
    try:
        CRUD(engine).insert_vk_users(vk_ids)
    finally:
        engine.dispose()

def load_target(result: dict)->None:
    targets = result["targets"]
    hook = PostgresHook(postgres_conn_id = "project_db")
    engine = hook.get_sqlalchemy_engine()
    try:
        CRUD(engine).insert_target(targets)
    finally:
        engine.dispose()


@dag(
    dag_id = "etl_to_postgresql",
    description = "ETL pipeline: JSON -> трансформация -> PostgreSQL",
    schedule = None,
    catchup = False,
    default_args = {
        "owner": "VoronkovKV"
    },
    tags = ["ETL", "PostgreSQL"]
)
def etl_to_postgresql():

    extract = PythonOperator(
        task_id = "Extract",
        python_callable = extract_data,
        inlets = [target_asset]
    )

    transform = PythonOperator(
        task_id = "Transform",
        python_callable = transform_data,
        op_args = [extract.output]
    )

    wait_vk_users = TableExistSensor(
        task_id = "Check_table_1",
        postgres_conn_id = "project_db",
        table_name = "vk_users",
        poke_interval = 30,
        timeout = 600,
        mode = "reschedule",
    )

    wait_vk_targets = TableExistSensor(
        task_id = "Check_table_2",
        postgres_conn_id = "project_db",
        table_name = "targets",
        poke_interval = 30,
        timeout = 600,
        mode = "reschedule",
    )

    load_vk_id = PythonOperator(
        task_id = "Loading_vk_id",
        python_callable =load_vk_users,
        op_args = [transform.output]
    )

    load_vk_targets = PythonOperator(
        task_id = "Loading_targets_variables",
        python_callable = load_target,
        op_args = [transform.output]   
    )

    extract >> transform

    transform >> load_vk_id
    wait_vk_users >> load_vk_id

    load_vk_id >> load_vk_targets
    wait_vk_targets >> load_vk_targets

etl_to_postgresql()

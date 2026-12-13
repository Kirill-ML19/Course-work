from sensors.table_exist_sensor import TableExistSensor
from airflow.plugins_manager import AirflowPlugin


class Plugin(AirflowPlugin):
    name = "plugins"
    sensors = [TableExistSensor]
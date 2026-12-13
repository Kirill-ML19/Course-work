from airflow.sdk.bases.sensor import BaseSensorOperator
from airflow.providers.postgres.hooks.postgres import PostgresHook
from airflow.utils.context import Context

class TableExistSensor(BaseSensorOperator):

    def __init__(self, *, postgres_conn_id: str, table_name: str, **kwargs)->None:
        super().__init__(**kwargs)
        self.postgres_conn_id = postgres_conn_id
        self.table_name = table_name

    def poke(self, context: Context)->bool:
        hook = PostgresHook(postgres_conn_id=self.postgres_conn_id)
        sql = """
            SELECT EXISTS (
                SELECT 1 
                FROM information_schema.tables
                WHERE table_type = 'BASE TABLE'
                    AND table_schema NOT IN (
                        'information_schema',
                        'pg_catalog'
                    )
                    AND table_name = %s
            );
        """
        return hook.get_first(sql, parameters=(self.table_name,))[0]
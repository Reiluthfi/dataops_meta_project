'''Adapter ekstraksi metadata lintas DBMS (PostgreSQL & MySQL).'''
from adapters.base_adapter import BaseMetadataAdapter, normalize_data_type
from adapters.postgres_adapter import PostgresMetadataAdapter
from adapters.mysql_adapter import MySQLMetadataAdapter

ADAPTER_REGISTRY: dict[str, type[BaseMetadataAdapter]] = {
    "postgresql": PostgresMetadataAdapter,
    "mysql": MySQLMetadataAdapter,
}


def get_adapter(dbms_type: str) -> BaseMetadataAdapter:
    key = dbms_type.lower().strip()
    cls = ADAPTER_REGISTRY.get(key)
    if cls is None:
        raise ValueError(f"DBMS tidak didukung: {dbms_type!r}. Pilihan: {list(ADAPTER_REGISTRY)}")
    return cls()

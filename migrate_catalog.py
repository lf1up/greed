"""Copy a legacy shop into a separate database with an encrypted catalog."""

import os
import sys
from collections import defaultdict

from sqlalchemy import MetaData, Table, create_engine, func, inspect, select, text

from catalog_crypto import catalog_cipher, encrypt, encrypt_details
from database import Product, TableDeclarativeBase


class MigrationError(RuntimeError):
    pass


def _legacy_rows(connection, metadata, table_names):
    areas = defaultdict(list)
    for name in ("product_locations", "additional_product_locations"):
        if name in table_names:
            table = Table(name, metadata, autoload_with=connection)
            for row in connection.execute(select(table)).mappings():
                areas[row["product_id"]].append([row["city"], row["district"]])

    products = Table("products", metadata, autoload_with=connection)
    for row in connection.execute(select(products).execution_options(stream_results=True)).mappings():
        product_id = row["id"]
        details = {key: row[key] for key in ("name", "description", "price", "deleted")}
        details["areas"] = sorted(areas.get(product_id, []))
        image = row["image"]
        yield {
            "id": product_id,
            "encrypted_details": encrypt_details(product_id, details),
            "encrypted_image": encrypt(product_id, b"image", bytes(image)) if image is not None else None,
        }


def _copy_rows(connection, table, rows, *, batch_size=100):
    batch = []
    for row in rows:
        batch.append(dict(row))
        if len(batch) == batch_size:
            connection.execute(table.insert(), batch)
            batch.clear()
    if batch:
        connection.execute(table.insert(), batch)


def _reset_sequence(connection, table):
    if connection.dialect.name != "postgresql" or len(table.primary_key.columns) != 1:
        return
    primary_key = next(iter(table.primary_key.columns))
    sequence = connection.execute(
        select(func.pg_get_serial_sequence(table.name, primary_key.name))
    ).scalar_one()
    if sequence:
        last = connection.execute(select(func.max(primary_key))).scalar_one()
        if last is not None and last > 0:
            connection.execute(text("SELECT setval(CAST(:sequence AS regclass), :last, true)"),
                               {"sequence": sequence, "last": last})


def migrate(source, target):
    catalog_cipher()
    schema = TableDeclarativeBase.metadata
    legacy = MetaData()
    if source.dialect.name == "postgresql":
        source = source.execution_options(isolation_level="REPEATABLE READ")
    with source.begin() as original, target.begin() as destination:
        if source.dialect.name == "postgresql":
            original.exec_driver_sql("SET TRANSACTION READ ONLY")
        elif source.dialect.name == "sqlite":
            original.exec_driver_sql("BEGIN")

        names = set(inspect(original).get_table_names())
        required = {"products", "users", "admins", "orders", "orderitems", "transactions"}
        if not required <= names:
            raise MigrationError("The source must contain a legacy Greed database.")
        original_columns = {column["name"] for column in inspect(original).get_columns("products")}
        if not {"id", "name", "description", "price", "deleted", "image"} <= original_columns:
            raise MigrationError("The source must contain a legacy Greed database.")
        if inspect(destination).get_table_names():
            raise MigrationError("Use a fresh, separate database as the destination.")

        schema.create_all(destination)
        for table in schema.sorted_tables:
            if table is Product.__table__:
                rows = _legacy_rows(original, legacy, names)
                _copy_rows(destination, table, rows, batch_size=1)
            elif table.name in names:
                existing = Table(table.name, legacy, autoload_with=original)
                rows = original.execute(select(*(existing.c[column.name] for column in table.columns))).mappings()
                _copy_rows(destination, table, rows)
            _reset_sequence(destination, table)


def _open_engine(url):
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    return create_engine(url, hide_parameters=True)


def main():
    source_url = os.environ.get("PRODUCT_SOURCE_DB_ENGINE")
    target_url = os.environ.get("DB_ENGINE")
    if not source_url or not target_url:
        print("Set PRODUCT_SOURCE_DB_ENGINE and DB_ENGINE before running the migration.", file=sys.stderr)
        return 2
    try:
        source = _open_engine(source_url)
        target = _open_engine(target_url)
        migrate(source, target)
    except MigrationError as exc:
        print(exc, file=sys.stderr)
        return 2
    except Exception:
        print("Database copy failed. Check the source and destination connections, schema, and encryption key.",
              file=sys.stderr)
        return 1
    print("Database copy finished.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

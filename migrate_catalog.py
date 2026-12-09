"""Enable an encrypted catalog by copying a legacy shop or upgrading an empty catalog."""

import argparse
import os
import sys
from collections import defaultdict

from sqlalchemy import LargeBinary, MetaData, Table, create_engine, func, inspect, select, text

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


def migrate_empty_catalog(engine):
    """Change only the legacy catalog schema if no catalog rows exist."""
    catalog_cipher()
    legacy_columns = ("name", "description", "price", "image", "deleted")
    location_tables = ("product_locations", "additional_product_locations")
    with engine.begin() as connection:
        dialect = connection.dialect.name
        if dialect == "sqlite":
            connection.exec_driver_sql("BEGIN IMMEDIATE")
        elif dialect == "postgresql":
            connection.exec_driver_sql("SET LOCAL lock_timeout = '5s'")
        else:
            raise MigrationError("The in-place migration supports PostgreSQL and SQLite.")

        if not inspect(connection).has_table("products"):
            raise MigrationError("The existing database must contain the Greed catalog table.")
        if dialect == "postgresql":
            connection.exec_driver_sql("LOCK TABLE products IN ACCESS EXCLUSIVE MODE")

        inspector = inspect(connection)
        names = set(inspector.get_table_names())
        columns = {column["name"] for column in inspector.get_columns("products")}
        existing_locations = [name for name in location_tables if name in names]
        if columns == set(Product.__table__.columns.keys()) and not existing_locations:
            return
        if columns != {"id", *legacy_columns}:
            raise MigrationError("The existing catalog schema does not match the expected legacy schema.")

        if dialect == "postgresql" and existing_locations:
            connection.exec_driver_sql(f"LOCK TABLE {', '.join(existing_locations)} IN ACCESS EXCLUSIVE MODE")

        for table in ("products", *existing_locations, "orderitems"):
            if table in names and connection.exec_driver_sql(f"SELECT 1 FROM {table} LIMIT 1").first() is not None:
                raise MigrationError("The catalog or order items contain rows. Use the separate database migration.")

        binary_type = LargeBinary().compile(dialect=connection.dialect)
        connection.exec_driver_sql(f"ALTER TABLE products ADD COLUMN encrypted_details {binary_type} NOT NULL")
        connection.exec_driver_sql(f"ALTER TABLE products ADD COLUMN encrypted_image {binary_type}")
        for column in legacy_columns:
            connection.exec_driver_sql(f"ALTER TABLE products DROP COLUMN {column}")
        for table in reversed(existing_locations):
            connection.exec_driver_sql(f"DROP TABLE {table}")


def _open_engine(url):
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    return create_engine(url, hide_parameters=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--empty-catalog-in-place", action="store_true",
                        help="Update DB_ENGINE directly if its legacy catalog and order items are empty.")
    args = parser.parse_args()

    source_url = os.environ.get("PRODUCT_SOURCE_DB_ENGINE")
    target_url = os.environ.get("DB_ENGINE")
    if not target_url or (not args.empty_catalog_in_place and not source_url):
        print("Set DB_ENGINE. For a separate database copy, also set PRODUCT_SOURCE_DB_ENGINE.", file=sys.stderr)
        return 2
    try:
        target = _open_engine(target_url)
        if args.empty_catalog_in_place:
            migrate_empty_catalog(target)
        else:
            migrate(_open_engine(source_url), target)
    except MigrationError as exc:
        print(exc, file=sys.stderr)
        return 2
    except Exception:
        print("Database migration failed. Check the database connections, schema, and encryption key.", file=sys.stderr)
        return 1
    print("Database migration finished.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

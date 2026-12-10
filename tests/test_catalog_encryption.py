import base64
import datetime
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

from sqlalchemy import Boolean, Column, ForeignKey, Integer, LargeBinary, MetaData, String, Table, create_engine, event, inspect, select
from sqlalchemy.orm import Session
from telegram.error import BadRequest

import catalog_crypto
import core
import database as db
import duckbot
from localization import Localization
from locations import Area
from migrate_catalog import MigrationError, migrate, migrate_catalog_in_place, migrate_empty_catalog
from nuconfig import NuConfig
from worker import Worker


class CatalogEncryptionTests(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, {"PRODUCT_ENCRYPTION_KEY": self.key(42)})
        env.start()
        self.addCleanup(env.stop)
        catalog_crypto.catalog_cipher.cache_clear()
        self.addCleanup(catalog_crypto.catalog_cipher.cache_clear)

        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        self.engine = create_engine(f"sqlite:///{self.directory / 'shop.sqlite'}", hide_parameters=True)
        self.addCleanup(self.engine.dispose)
        with Path("config/template_config.toml").open(encoding="utf-8") as file:
            self.config = NuConfig(file)

    @staticmethod
    def key(byte):
        return base64.urlsafe_b64encode(bytes([byte]) * 32).decode()

    def test_only_ciphertext_is_stored_and_photo_renders(self):
        db.TableDeclarativeBase.metadata.create_all(self.engine)
        name = "Catalog secret name"
        description = "Catalog secret description"
        photo = b"Catalog secret image"
        category_name = "Catalog secret category"
        with Session(self.engine) as session:
            category = db.Category.create(session, category_name)
            product = db.Product.create(session, name=name, description=description, price=21349,
                                        areas={Area("Yerevan", "Kentron")}, category_id=category.id)
            product.set_image(photo)
            session.commit()
            product_id = product.id

        with self.engine.connect() as connection:
            row = connection.execute(select(db.Product.__table__)).mappings().one()
            self.assertEqual(set(row), {"id", "encrypted_details", "encrypted_image"})
            for plain in (name.encode(), description.encode(), b"21349", b"Kentron", b'"category_id"', photo):
                self.assertNotIn(plain, row["encrypted_details"] + row["encrypted_image"])
            category_row = connection.execute(select(db.Category.__table__)).mappings().one()
            self.assertEqual(set(category_row), {"id", "encrypted_name"})
            self.assertNotIn(category_name.encode(), category_row["encrypted_name"])

        with Session(self.engine) as session:
            product = session.get(db.Product, product_id)
            self.assertEqual(session.get(db.Category, product.category_id).name, category_name)
            bot = Mock()
            worker = SimpleNamespace(bot=bot, loc=Localization("en", fallback="en"), Price=str)
            product.send_as_message(worker, 1)
            bot.send_photo.assert_called_once()
            self.assertEqual(bot.send_photo.call_args.args, (1, photo))
            self.assertIn(name, bot.send_photo.call_args.kwargs["caption"])
            self.assertTrue(product.is_available_in(Area("Yerevan", "Kentron")))
            self.assertFalse(product.is_available_in(Area("Yerevan", "Arabkir")))
            self.assertNotIn(name, repr(product))

    def test_wrong_key_and_cross_product_copy_fail_authentication(self):
        secret = b"image"
        encrypted = catalog_crypto.encrypt(1, b"image", secret)
        self.assertNotEqual(encrypted, catalog_crypto.encrypt(1, b"image", secret))
        for product_id, field in ((2, b"image"), (1, b"details")):
            with self.assertRaises(catalog_crypto.CatalogEncryptionError):
                catalog_crypto.decrypt(product_id, field, encrypted)
        with self.assertRaises(catalog_crypto.CatalogEncryptionError):
            catalog_crypto.decrypt(1, b"image", encrypted[:-1] + bytes([encrypted[-1] ^ 1]))
        with patch.dict(os.environ, {"PRODUCT_ENCRYPTION_KEY": self.key(43)}):
            catalog_crypto.catalog_cipher.cache_clear()
            with self.assertRaises(catalog_crypto.CatalogEncryptionError):
                catalog_crypto.decrypt(1, b"image", encrypted)

    def legacy_database(self):
        source = create_engine(f"sqlite:///{self.directory / 'legacy.sqlite'}", hide_parameters=True)
        self.addCleanup(source.dispose)
        legacy = MetaData()
        for table in db.TableDeclarativeBase.metadata.sorted_tables:
            if table not in (db.Product.__table__, db.Category.__table__):
                table.to_metadata(legacy)
        products = Table("products", legacy, Column("id", Integer, primary_key=True),
                         Column("name", String), Column("description", String), Column("price", Integer),
                         Column("deleted", Boolean, nullable=False), Column("image", LargeBinary))
        primary = Table("product_locations", legacy,
                        Column("product_id", Integer, ForeignKey("products.id"), primary_key=True),
                        Column("city", String), Column("district", String))
        additional = Table("additional_product_locations", legacy,
                           Column("product_id", Integer, ForeignKey("product_locations.product_id"), primary_key=True),
                           Column("city", String), Column("district", String))
        legacy.create_all(source)
        return source, legacy, products, primary, additional

    def legacy_order(self, *, deleted=False):
        source, legacy, products, primary, additional = self.legacy_database()
        with source.begin() as connection:
            connection.execute(products.insert(), {"id": 20, "name": "Legacy name", "description": "Legacy text",
                                                   "price": 700, "image": b"Legacy image", "deleted": deleted})
            connection.execute(primary.insert(), {"product_id": 20, "city": "Yerevan", "district": "Kentron"})
            connection.execute(additional.insert(), {"product_id": 20, "city": "Gyumri", "district": "Centre"})
            connection.execute(legacy.tables["users"].insert(),
                               {"user_id": 10, "first_name": "Customer", "language": "en", "credit": 700})
            connection.execute(legacy.tables["orders"].insert(),
                               {"order_id": 30, "creation_date": datetime.datetime(2026, 12, 9), "user_id": 10})
            connection.execute(legacy.tables["orderitems"].insert(), {"item_id": 40, "order_id": 30, "product_id": 20})
            connection.execute(legacy.tables["transactions"].insert(),
                               {"transaction_id": 50, "order_id": 30, "user_id": 10, "value": -700})

        return source, products

    def test_migration_copies_history_without_plain_catalog_columns(self):
        source, products = self.legacy_order()
        migrate(source, self.engine)
        self.assertNotIn("product_locations", inspect(self.engine).get_table_names())
        self.assertNotIn("additional_product_locations", inspect(self.engine).get_table_names())
        with Session(self.engine) as session:
            order = session.get(db.Order, 30)
            product = order.items[0].product
            self.assertEqual(order.transaction.value, -700)
            self.assertEqual(product.name, "Legacy name")
            self.assertEqual(product.description, "Legacy text")
            self.assertEqual(product.price, 700)
            self.assertEqual(product.get_areas(), {Area("Yerevan", "Kentron"), Area("Gyumri", "Centre")})
            self.assertEqual(catalog_crypto.decrypt(20, b"image", product._image), b"Legacy image")

        database_bytes = (self.directory / "shop.sqlite").read_bytes()
        for plain in (b"Legacy name", b"Legacy text", b"Legacy image", b"Kentron"):
            self.assertNotIn(plain, database_bytes)
        with source.connect() as connection:
            self.assertEqual(connection.execute(select(products.c.name)).scalar_one(), "Legacy name")
        with self.assertRaises(MigrationError):
            migrate(source, self.engine)
        with self.assertRaises(MigrationError):
            migrate(source, source)

    def test_empty_catalog_upgrade_preserves_users_wallets_and_order_references(self):
        source, legacy, _, _, _ = self.legacy_database()
        with source.begin() as connection:
            connection.execute(legacy.tables["users"].insert(),
                               {"user_id": 10, "first_name": "Customer", "language": "en", "credit": 700})
            connection.execute(legacy.tables["transactions"].insert(),
                               {"user_id": 10, "value": 700})

        migrate_empty_catalog(source)
        migrate_empty_catalog(source)
        inspector = inspect(source)
        self.assertEqual({column["name"] for column in inspector.get_columns("products")},
                         {"id", "encrypted_details", "encrypted_image"})
        self.assertNotIn("product_locations", inspector.get_table_names())
        self.assertNotIn("additional_product_locations", inspector.get_table_names())
        self.assertTrue(any(key["referred_table"] == "products"
                            for key in inspector.get_foreign_keys("orderitems")))
        db.Category.__table__.create(source)
        with Session(source) as session:
            self.assertEqual(session.get(db.User, 10).credit, 700)
            self.assertEqual(session.query(db.Transaction).one().value, 700)
            category = db.Category.create(session, "General")
            product = db.Product.create(session, name="New encrypted name", description="", price=100, areas=set(),
                                        category_id=category.id)
            session.commit()
            self.assertEqual(product.name, "New encrypted name")
        self.assertNotIn(b"New encrypted name", (self.directory / "legacy.sqlite").read_bytes())

    def test_empty_catalog_upgrade_refuses_even_soft_deleted_products(self):
        source, _, products, _, _ = self.legacy_database()
        with source.begin() as connection:
            connection.execute(products.insert(), {"name": "Deleted product", "deleted": True})
        with self.assertRaises(MigrationError):
            migrate_empty_catalog(source)
        with source.connect() as connection:
            self.assertEqual(connection.execute(select(products.c.name)).scalar_one(), "Deleted product")
        self.assertIn("product_locations", inspect(source).get_table_names())

    def test_startup_migrates_an_empty_legacy_database_before_polling(self):
        source, legacy, _, _, _ = self.legacy_database()
        with source.begin() as connection:
            connection.execute(legacy.tables["users"].insert(),
                               {"user_id": 10, "first_name": "Customer", "language": "en", "credit": 700})
            connection.execute(legacy.tables["transactions"].insert(),
                               {"user_id": 10, "value": 700})
        env = {"DB_ENGINE": str(source.url), "TELEGRAM_BOT_TOKEN": "test-token",
               "CONFIG_PATH": str(self.directory / "missing.toml")}

        class PollingStarted(Exception):
            pass

        with patch.dict(os.environ, env), patch("core.duckbot.factory") as factory, \
                patch("core.migrate_catalog_in_place", wraps=migrate_catalog_in_place) as migration:
            factory.return_value.return_value.get_updates.side_effect = PollingStarted
            for _ in range(2):
                with self.assertRaises(PollingStarted):
                    core.main()
            migration.assert_called_once()

        self.assertEqual({column["name"] for column in inspect(source).get_columns("products")},
                         {"id", "encrypted_details", "encrypted_image"})
        with Session(source) as session:
            self.assertEqual(session.get(db.User, 10).credit, 700)
            self.assertEqual(session.query(db.Transaction).one().value, 700)
            self.assertEqual(session.query(db.Category).count(), 0)

    def test_startup_encrypts_legacy_catalog_and_preserves_order_history(self):
        source, _ = self.legacy_order(deleted=True)
        env = {"DB_ENGINE": str(source.url), "TELEGRAM_BOT_TOKEN": "test-token",
               "CONFIG_PATH": str(self.directory / "missing.toml")}

        class PollingStarted(Exception):
            pass

        with patch.dict(os.environ, env), patch("core.duckbot.factory") as factory, \
                patch("core.migrate_catalog_in_place", wraps=migrate_catalog_in_place) as migration:
            factory.return_value.return_value.get_updates.side_effect = PollingStarted
            for _ in range(2):
                with self.assertRaises(PollingStarted):
                    core.main()
            migration.assert_called_once()

        inspector = inspect(source)
        self.assertEqual({column["name"] for column in inspector.get_columns("products")},
                         {"id", "encrypted_details", "encrypted_image"})
        self.assertNotIn("product_locations", inspector.get_table_names())
        self.assertNotIn("additional_product_locations", inspector.get_table_names())
        with Session(source) as session:
            order = session.get(db.Order, 30)
            item = order.items[0]
            self.assertEqual((item.item_id, item.product_id, item.product.name), (40, 20, "Legacy name"))
            self.assertEqual(item.product.description, "Legacy text")
            self.assertEqual(item.product.price, 700)
            self.assertTrue(item.product.read_details()["deleted"])
            self.assertEqual(item.product.get_areas(), {Area("Yerevan", "Kentron"), Area("Gyumri", "Centre")})
            self.assertEqual(catalog_crypto.decrypt(20, b"image", item.product._image), b"Legacy image")
            self.assertEqual(order.transaction.value, -700)
            self.assertEqual(session.get(db.User, 10).credit, 700)
            category = session.query(db.Category).one()
            self.assertEqual((category.name, item.product.category_id), ("General", category.id))

    def test_startup_backfills_existing_encrypted_catalog(self):
        source, _ = self.legacy_order()
        migrate_catalog_in_place(source)
        env = {"DB_ENGINE": str(source.url), "TELEGRAM_BOT_TOKEN": "test-token",
               "CONFIG_PATH": str(self.directory / "missing.toml")}

        class PollingStarted(Exception):
            pass

        with (
            patch.dict(os.environ, env),
            patch("core.duckbot.factory") as factory,
            patch("core.migrate_catalog_in_place") as migration,
        ):
            factory.return_value.return_value.get_updates.side_effect = PollingStarted
            for _ in range(2):
                with self.assertRaises(PollingStarted):
                    core.main()
            migration.assert_not_called()

        with Session(source) as session:
            category = session.query(db.Category).one()
            product = session.get(db.Product, 20)
            self.assertEqual((category.name, product.category_id), ("General", category.id))
            self.assertEqual((product.name, product.price), ("Legacy name", 700))
            self.assertEqual(session.get(db.Order, 30).items[0].product_id, product.id)

    def test_populated_in_place_migration_rolls_back_if_schema_change_fails(self):
        source, products = self.legacy_order()

        def block_schema_change(conn, cursor, statement, params, context, executemany):
            if statement.startswith("ALTER TABLE products DROP COLUMN"):
                raise RuntimeError("Simulated schema failure")

        event.listen(source, "before_cursor_execute", block_schema_change)
        try:
            with self.assertRaisesRegex(RuntimeError, "Simulated schema failure"):
                migrate_catalog_in_place(source)
        finally:
            event.remove(source, "before_cursor_execute", block_schema_change)
        with source.connect() as connection:
            self.assertEqual(connection.execute(select(products.c.name)).scalar_one(), "Legacy name")
        inspector = inspect(source)
        self.assertIn("product_locations", inspector.get_table_names())
        self.assertNotIn("encrypted_details", {column["name"] for column in inspector.get_columns("products")})

    def test_startup_requires_key_and_rejects_wrong_key_before_polling(self):
        db.TableDeclarativeBase.metadata.create_all(self.engine)
        with Session(self.engine) as session:
            category = db.Category.create(session, "General")
            db.Product.create(session, name="Stored", description="", price=100, areas=set(), category_id=category.id)
            session.commit()

        env = {"DB_ENGINE": str(self.engine.url), "TELEGRAM_BOT_TOKEN": "test-token",
               "CONFIG_PATH": str(self.directory / "missing.toml")}
        for key in ("", self.key(43)):
            with patch.dict(os.environ, {**env, "PRODUCT_ENCRYPTION_KEY": key}), patch("core.duckbot.factory") as factory:
                catalog_crypto.catalog_cipher.cache_clear()
                with self.assertLogs("core", level="ERROR") as logs, self.assertRaises(SystemExit) as exit_signal:
                    core.main()
                self.assertEqual(exit_signal.exception.code, 2)
                factory.assert_not_called()
                self.assertNotIn(key or "test-token", " ".join(logs.output))

    def test_request_errors_and_conversation_errors_do_not_log_raw_values(self):
        with patch("duckbot.telegram.Bot"), patch("duckbot.time.sleep"):
            bot = duckbot.factory(self.config)()
            bot.bot.send_message.side_effect = [BadRequest("Private product caption"), "sent"]
            with self.assertLogs("duckbot", level="WARNING") as logs:
                self.assertEqual(bot.send_message(1, "Private product caption"), "sent")
            self.assertEqual(logs.output, ["WARNING:duckbot:A Telegram request failed. Retrying."])

        db.TableDeclarativeBase.metadata.create_all(self.engine)
        with self.engine.begin() as connection:
            connection.execute(db.User.__table__.insert(),
                               {"user_id": 10, "first_name": "Customer", "language": "en", "credit": 0})
        worker = Worker(Mock(), SimpleNamespace(id=10), None, self.config, self.engine)
        self.addCleanup(worker.session.close)
        with patch.object(worker, "_Worker__user_menu", side_effect=ValueError("Private product selection")):
            with self.assertLogs("worker", level="ERROR") as logs:
                worker.run()
        self.assertEqual(logs.output, ["ERROR:worker:A conversation failed."])

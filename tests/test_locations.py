import base64
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

import database as db
from catalog_crypto import catalog_cipher
from localization import Localization
from locations import Area, DISTRICTS
from migrate_catalog import backfill_categories
from nuconfig import NuConfig
from worker import CancelSignal, Worker


class LocationTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.engine = create_engine(f"sqlite:///{Path(directory.name) / 'shop.sqlite'}")
        self.addCleanup(self.engine.dispose)
        env = patch.dict(os.environ, {"PRODUCT_ENCRYPTION_KEY": base64.urlsafe_b64encode(bytes(32)).decode()})
        env.start()
        self.addCleanup(env.stop)
        catalog_cipher.cache_clear()
        self.addCleanup(catalog_cipher.cache_clear)
        db.TableDeclarativeBase.metadata.create_all(self.engine)
        with Session(self.engine) as session:
            session.execute(db.User.__table__.insert(), {"user_id": 10, "first_name": "Customer", "language": "en", "credit": 1000})
            self.category_id = db.Category.create(session, "General").id
            db.Product.create(session, name="Universal", description="Global", price=100, areas=set(),
                              category_id=self.category_id)
            session.add(db.Transaction(user_id=10, value=1000))
            session.commit()
        with Path("config/template_config.toml").open(encoding="utf-8") as file:
            config = NuConfig(file)
        config["Payments"]["CreditCard"]["credit_card_token"] = ""
        self.worker = Worker(Mock(), SimpleNamespace(id=10), None, config, self.engine)
        self.addCleanup(self.worker.session.close)
        self.worker.loc = Localization("en", fallback="en")
        self.worker.update_user()

    def choose(self, match_list):
        choices = iter(match_list)

        def select(options, **_):
            choice = next(choices)
            self.assertIn(choice, options)
            return choice

        self.worker._Worker__wait_for_specific_message = Mock(side_effect=select)

    def render_catalog(self, category="📁 General"):
        self.choose([category])
        callback = SimpleNamespace(data="cart_cancel", message=SimpleNamespace(message_id=500))
        self.worker._Worker__wait_for_inlinekeyboard_callback = Mock(return_value=callback)
        self.worker.bot.send_message.return_value.message_id = 500
        self.worker.bot.send_message.return_value.to_dict.return_value = {"message_id": 1}
        self.worker.bot.send_message.reset_mock()
        self.worker._Worker__order_menu()
        return [call.args[1] for call in self.worker.bot.send_message.call_args_list]

    def test_select_city_then_district_before_seeing_catalog(self):
        self.assertEqual(self.render_catalog(), [self.worker.loc.get("error_location_required")])
        self.worker._Worker__order_status()
        self.worker.bot.send_message.assert_called_with(10, self.worker.loc.get("error_location_required"))
        self.choose(["Yerevan", self.worker.loc.get("menu_cancel")])
        self.worker._Worker__change_customer_area()
        chooser = self.worker._Worker__wait_for_specific_message
        self.assertEqual(chooser.call_args_list[0].args[0][:-1], list(DISTRICTS))
        self.assertEqual(chooser.call_args_list[1].args[0][:-1], list(DISTRICTS["Yerevan"]))
        self.assertIsNone(self.worker.session.get(db.CustomerLocation, 10))

        self.choose(["Yerevan", "Kentron"])
        self.worker._Worker__change_customer_area()
        with Session(self.engine) as session:
            saved = session.get(db.CustomerLocation, 10)
            self.assertEqual((saved.city, saved.district), ("Yerevan", "Kentron"))
        self.assertIn("<b>Universal</b>", self.render_catalog()[1])

        class StopMenu(Exception):
            pass

        with patch.object(self.worker, "_Worker__wait_for_specific_message", side_effect=StopMenu):
            with self.assertRaises(StopMenu):
                self.worker._Worker__user_menu()
        keyboard = self.worker.bot.send_message.call_args.kwargs["reply_markup"].keyboard
        self.assertEqual(keyboard[0][0].text, "📍 Your area: Yerevan")

    def test_product_availability_uses_city_and_district(self):
        loc = self.worker.loc.get
        with Session(self.engine) as previous_version:
            previous_version.get(db.Product, 1).set_areas({Area("Gyumri", "Centre")})
            previous_version.commit()
        self.choose(["Vanadzor", "Centre"])
        self.worker._Worker__change_customer_area()
        self.assertEqual(self.render_catalog(), [loc("error_no_products_in_area")])

        self.choose(["Universal", loc("menu_product_availability"), loc("menu_pick_product_locations"),
                     "Gyumri", "Ani District", loc("menu_save_product_locations")])
        self.worker._Worker__products_menu()
        for city, district, expected in (("Vanadzor", "Centre", False), ("Gyumri", "Mush District", False),
                                         ("Gyumri", "Ani District", True), ("Gyumri", "Centre", True)):
            self.choose([city, district])
            self.worker._Worker__change_customer_area()
            messages = self.render_catalog()
            self.assertEqual(any("<b>Universal</b>" in message for message in messages), expected)

        self.choose(["Universal", loc("menu_product_availability"), loc("menu_pick_product_locations"),
                     "Gyumri", "✓ Centre", loc("menu_cancel")])
        self.worker._Worker__products_menu()
        self.assertEqual(self.worker.session.get(db.Product, 1).get_areas(),
                         {Area("Gyumri", "Centre"), Area("Gyumri", "Ani District")})

        self.choose(["Universal", loc("menu_product_availability"), loc("menu_pick_product_locations"),
                     "Gyumri", "✓ Centre", loc("menu_save_product_locations")])
        self.worker._Worker__products_menu()
        self.assertEqual(self.worker.session.get(db.Product, 1).get_areas(), {Area("Gyumri", "Ani District")})

        self.choose(["Universal", loc("menu_product_availability"), loc("menu_all_areas")])
        self.worker._Worker__products_menu()
        self.assertEqual(self.worker.session.get(db.Product, 1).get_areas(), set())
        self.choose(["Vanadzor", "Centre"])
        self.worker._Worker__change_customer_area()
        self.assertIn("<b>Universal</b>", self.render_catalog()[1])

    def test_admin_can_create_a_product_for_several_areas(self):
        loc = self.worker.loc.get
        self.choose([loc("menu_add_product"), "📁 General", loc("menu_pick_product_locations"), "Hrazdan", "Jrarat",
                     "Centre", "✓ Centre", "Mikro District", loc("menu_location_cities"),
                     "Yerevan", "Kentron", loc("menu_save_product_locations")])
        self.worker._Worker__wait_for_regex = Mock(side_effect=["Local", "Local item", "2.00"])
        self.worker._Worker__wait_for_photo = Mock(return_value=CancelSignal())
        self.worker._Worker__products_menu()

        with Session(self.engine) as session:
            product = next(product for product in db.Product.active(session) if product.name == "Local")
            self.assertEqual(product.get_areas(),
                             {Area("Hrazdan", "Jrarat"), Area("Hrazdan", "Mikro District"), Area("Yerevan", "Kentron")})
            self.assertEqual(product.price, 200)
            self.assertEqual(product.category_id, self.category_id)

    def test_admin_can_create_a_product_for_all_locations(self):
        loc = self.worker.loc.get
        self.choose([loc("menu_add_product"), "📁 General", loc("menu_all_areas")])
        self.worker._Worker__wait_for_regex = Mock(side_effect=["Wide", "All locations", "2.00"])
        self.worker._Worker__wait_for_photo = Mock(return_value=CancelSignal())
        self.worker._Worker__products_menu()
        product = next(product for product in db.Product.active(self.worker.session) if product.name == "Wide")
        self.assertEqual(product.get_areas(), set())

    def test_checkout_ignores_callbacks_from_old_catalogs(self):
        self.choose(["Yerevan", "Kentron"])
        self.worker._Worker__change_customer_area()
        self.choose(["📁 General"])
        buttons = [
            ("cart_done", 499), ("cart_add", 499), ("cart_remove", 499), ("cart_done", 500),
            ("cart_add", 1), ("cart_done", 499), ("cart_done", 500),
        ]
        callbacks = [SimpleNamespace(data=action, message=SimpleNamespace(message_id=message_id))
                     for action, message_id in buttons]
        self.worker.bot.send_message.return_value.to_dict.return_value = {"message_id": 1}
        self.worker.bot.send_message.return_value.message_id = 500
        self.worker._Worker__wait_for_inlinekeyboard_callback = Mock(side_effect=callbacks)
        self.worker._Worker__wait_for_regex = Mock(return_value=CancelSignal())

        self.worker._Worker__order_menu()

        self.assertEqual(self.worker._Worker__wait_for_inlinekeyboard_callback.call_count, len(buttons))
        order = self.worker.session.query(db.Order).one()
        self.assertEqual([item.product_id for item in order.items], [1])

    def test_checkout_revalidates_scope_and_records_order_area(self):
        area = Area("Yerevan", "Kentron")
        self.choose(list(area))
        self.worker._Worker__change_customer_area()
        product = self.worker.session.get(db.Product, 1)
        with Session(self.engine) as other:
            other.get(db.Product, 1).set_areas({Area("Gyumri", "Centre")})
            other.commit()

        self.worker._Worker__checkout_cart(area, {1: [product, 2]}, "", category_id=self.category_id)
        self.worker.bot.send_message.assert_called_with(10, self.worker.loc.get("error_cart_location_changed"))
        self.assertEqual(self.worker.session.query(db.Order).count(), 0)
        self.assertEqual(self.worker.user.credit, 1000)

        with Session(self.engine) as other:
            other.get(db.Product, 1).set_areas({Area("Gyumri", "Centre"), area})
            other.commit()
        self.worker._Worker__checkout_cart(area, {1: [product, 2]}, "Pickup", category_id=self.category_id)
        order = self.worker.session.query(db.Order).one()
        self.assertEqual((order.location.city, order.location.district), tuple(area))
        self.assertEqual(order.transaction.value, -200)
        self.assertEqual(self.worker.user.credit, 800)
        self.assertEqual(len(order.items), 2)

        self.choose(["Gyumri", "Centre"])
        self.worker._Worker__change_customer_area()
        self.assertIn("📍 Order area: Yerevan, Kentron", order.text(self.worker, user=True))

    def test_catalog_lists_only_categories_available_in_the_district(self):
        with Session(self.engine) as session:
            local = db.Category.create(session, "Local")
            other = db.Category.create(session, "Other")
            db.Category.create(session, "Empty")
            db.Product.create(session, name="Local product", description="", price=200,
                              areas={Area("Yerevan", "Kentron")}, category_id=local.id)
            db.Product.create(session, name="Other product", description="", price=300,
                              areas={Area("Yerevan", "Arabkir")}, category_id=other.id)
            session.commit()
        self.choose(["Yerevan", "Kentron"])
        self.worker._Worker__change_customer_area()
        messages = self.render_catalog("📁 Local")
        self.assertEqual(messages[0], self.worker.loc.get("choose_order_category"))
        self.assertIn("<b>Local product</b>", messages[1])
        self.assertEqual(len(messages), 3)
        chooser = self.worker._Worker__wait_for_specific_message
        self.assertEqual(chooser.call_args.args[0],
                         ["📁 General", "📁 Local", self.worker.loc.get("menu_cancel")])

    def test_checkout_rejects_product_moved_to_another_category(self):
        area = Area("Yerevan", "Kentron")
        self.choose(list(area))
        self.worker._Worker__change_customer_area()
        product = self.worker.session.get(db.Product, 1)
        with Session(self.engine) as session:
            category = db.Category.create(session, "New category")
            session.get(db.Product, product.id).update_details(category_id=category.id)
            session.commit()

        self.worker._Worker__checkout_cart(area, {1: [product, 1]}, "", category_id=self.category_id)
        self.worker.bot.send_message.assert_called_with(10, self.worker.loc.get("error_cart_location_changed"))
        self.assertEqual(self.worker.session.query(db.Order).count(), 0)
        self.assertEqual(self.worker.user.credit, 1000)

    def test_products_require_an_existing_category(self):
        with Session(self.engine) as session:
            for category_id in (None, 999):
                with self.assertRaises(ValueError):
                    db.Product.create(session, name="Uncategorized", description="", price=100,
                                      areas=set(), category_id=category_id)
            session.query(db.Product).delete()
            session.query(db.Category).delete()
            session.commit()

        loc = self.worker.loc.get
        self.choose([loc("menu_add_product")])
        self.worker._Worker__wait_for_regex = Mock()
        self.worker._Worker__products_menu()
        self.worker._Worker__wait_for_regex.assert_not_called()
        self.worker.bot.send_message.assert_called_with(10, loc("error_category_required"))

    def test_admin_can_create_rename_and_assign_a_category(self):
        loc = self.worker.loc.get
        self.worker.admin = SimpleNamespace(edit_products=True, receive_orders=False,
                                            create_transactions=False, is_owner=False)

        class StopMenu(Exception):
            pass

        self.worker._Worker__wait_for_specific_message = Mock(
            side_effect=[loc("menu_categories"), loc("menu_add_category"), StopMenu])
        self.worker._Worker__wait_for_regex = Mock(return_value="New category")
        self.worker.bot.send_message.reset_mock()
        with self.assertRaises(StopMenu):
            self.worker._Worker__admin_menu()
        menu = self.worker.bot.send_message.call_args_list[0].kwargs["reply_markup"].keyboard
        self.assertEqual([button.text for button in menu[0]], [loc("menu_products"), loc("menu_categories")])

        self.choose(["📁 New category", loc("menu_rename_category")])
        self.worker._Worker__wait_for_regex.return_value = "Renamed category"
        self.worker._Worker__categories_menu()
        self.choose(["Universal", loc("menu_product_category"), "📁 Renamed category"])
        self.worker._Worker__products_menu()
        with Session(self.engine) as session:
            product = session.get(db.Product, 1)
            self.assertEqual(session.get(db.Category, product.category_id).name, "Renamed category")

    def test_category_deletion_preserves_products_and_order_history(self):
        loc = self.worker.loc.get
        delete = loc("menu_delete_category")
        self.choose(["📁 General", delete, loc("menu_cancel")])
        self.worker._Worker__categories_menu()
        self.assertEqual(self.worker.session.get(db.Category, self.category_id).name, "General")

        self.choose(["📁 General", delete, delete])
        self.worker._Worker__categories_menu()
        self.worker.bot.send_message.assert_called_with(10, loc("error_category_in_use"))

        area = Area("Yerevan", "Kentron")
        self.choose(list(area))
        self.worker._Worker__change_customer_area()
        product = self.worker.session.get(db.Product, 1)
        self.worker._Worker__checkout_cart(area, {1: [product, 1]}, "", category_id=self.category_id)
        self.choose(["Universal"])
        self.worker._Worker__delete_product_menu()
        self.choose(["📁 General", delete, delete])
        self.worker._Worker__categories_menu()
        self.worker.bot.send_message.assert_called_with(10, loc("success_category_deleted"))

        backfill_categories(self.engine)
        with Session(self.engine) as session:
            self.assertEqual(db.Category.active(session), [])
            order_item = session.query(db.OrderItem).one()
            self.assertEqual(order_item.product.category_id, self.category_id)
            self.assertEqual(order_item.product.name, "Universal")

        self.choose([loc("menu_add_category")])
        self.worker._Worker__wait_for_regex = Mock(return_value="General")
        self.worker._Worker__categories_menu()
        with Session(self.engine) as session:
            category, = db.Category.active(session)
            self.assertNotEqual(category.id, self.category_id)

    def test_category_deleted_during_product_creation_cannot_be_used(self):
        loc = self.worker.loc.get
        with Session(self.engine) as session:
            category_id = db.Category.create(session, "Temporary").id
            session.commit()

        def delete_before_save(**_):
            with Session(self.engine) as session:
                db.Category.get_active_for_update(session, category_id).delete()
                session.commit()
            return CancelSignal()

        self.choose([loc("menu_add_product"), "📁 Temporary", loc("menu_all_areas")])
        self.worker._Worker__wait_for_regex = Mock(side_effect=["New product", "Description", "1.00"])
        self.worker._Worker__wait_for_photo = Mock(side_effect=delete_before_save)
        self.worker._Worker__products_menu()

        self.worker.bot.send_message.assert_called_with(10, loc("error_category_unavailable"))
        self.assertEqual(self.worker.session.query(db.Product).count(), 1)


if __name__ == "__main__":
    unittest.main()

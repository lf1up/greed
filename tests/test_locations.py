import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import Session

import database as db
from localization import Localization
from locations import Area, DISTRICTS
from nuconfig import NuConfig
from worker import CancelSignal, Worker


class LocationTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.engine = create_engine(f"sqlite:///{Path(directory.name) / 'shop.sqlite'}")
        self.addCleanup(self.engine.dispose)
        metadata = db.TableDeclarativeBase.metadata
        added_tables = {db.CustomerLocation.__table__, db.ProductLocation.__table__,
                        db.OrderLocation.__table__, db.AdditionalProductLocation.__table__}
        legacy_tables = [table for table in metadata.sorted_tables if table not in added_tables]
        metadata.create_all(self.engine, tables=legacy_tables)
        with self.engine.begin() as conn:
            conn.execute(db.User.__table__.insert(), {"user_id": 10, "first_name": "Customer", "language": "en", "credit": 1000})
            conn.execute(db.Product.__table__.insert(), {"id": 1, "name": "Universal", "description": "Global", "price": 100, "deleted": False})
            conn.execute(db.Transaction.__table__.insert(), {"user_id": 10, "value": 1000})
        metadata.create_all(self.engine)
        self.assertTrue({table.name for table in added_tables} <= set(inspect(self.engine).get_table_names()))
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

    def render_catalog(self):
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
        self.assertIn("<b>Universal</b>", self.render_catalog()[0])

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
            previous_version.add(db.ProductLocation(product_id=1, city="Gyumri", district="Centre"))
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
        self.assertIsNone(self.worker.session.get(db.ProductLocation, 1))
        self.assertEqual(self.worker.session.query(db.AdditionalProductLocation).count(), 0)
        self.choose(["Vanadzor", "Centre"])
        self.worker._Worker__change_customer_area()
        self.assertIn("<b>Universal</b>", self.render_catalog()[0])

    def test_admin_can_create_a_product_for_several_areas(self):
        loc = self.worker.loc.get
        self.choose([loc("menu_add_product"), loc("menu_pick_product_locations"), "Hrazdan", "Jrarat",
                     "Centre", "✓ Centre", "Mikro District", loc("menu_location_cities"),
                     "Yerevan", "Kentron", loc("menu_save_product_locations")])
        self.worker._Worker__wait_for_regex = Mock(side_effect=["Local", "Local item", "2.00"])
        self.worker._Worker__wait_for_photo = Mock(return_value=CancelSignal())
        self.worker._Worker__products_menu()

        with Session(self.engine) as session:
            product = session.query(db.Product).filter_by(name="Local").one()
            self.assertEqual(product.get_areas(),
                             {Area("Hrazdan", "Jrarat"), Area("Hrazdan", "Mikro District"), Area("Yerevan", "Kentron")})
            self.assertEqual(product.price, 200)

    def test_admin_can_create_a_product_for_all_locations(self):
        loc = self.worker.loc.get
        self.choose([loc("menu_add_product"), loc("menu_all_areas")])
        self.worker._Worker__wait_for_regex = Mock(side_effect=["Wide", "All locations", "2.00"])
        self.worker._Worker__wait_for_photo = Mock(return_value=CancelSignal())
        self.worker._Worker__products_menu()
        product = self.worker.session.query(db.Product).filter_by(name="Wide").one()
        self.assertIsNone(product.location)

    def test_checkout_ignores_callbacks_from_old_catalogs(self):
        self.choose(["Yerevan", "Kentron"])
        self.worker._Worker__change_customer_area()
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
            other.add(db.ProductLocation(product_id=1, city="Gyumri", district="Centre"))
            other.commit()

        self.worker._Worker__checkout_cart(area, {1: [product, 2]}, "")
        self.worker.bot.send_message.assert_called_with(10, self.worker.loc.get("error_cart_location_changed"))
        self.assertEqual(self.worker.session.query(db.Order).count(), 0)
        self.assertEqual(self.worker.user.credit, 1000)

        with Session(self.engine) as other:
            other.get(db.Product, 1).set_areas({Area("Gyumri", "Centre"), area})
            other.commit()
        self.worker._Worker__checkout_cart(area, {1: [product, 2]}, "Pickup")
        order = self.worker.session.query(db.Order).one()
        self.assertEqual((order.location.city, order.location.district), tuple(area))
        self.assertEqual(order.transaction.value, -200)
        self.assertEqual(self.worker.user.credit, 800)
        self.assertEqual(len(order.items), 2)

        self.choose(["Gyumri", "Centre"])
        self.worker._Worker__change_customer_area()
        self.assertIn("📍 Order area: Yerevan, Kentron", order.text(self.worker, user=True))


if __name__ == "__main__":
    unittest.main()

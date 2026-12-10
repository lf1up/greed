from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

import database as db
from localization import Localization
from nuconfig import NuConfig
from worker import Worker


class VisitorTests(TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://")
        self.addCleanup(self.engine.dispose)
        db.TableDeclarativeBase.metadata.create_all(self.engine)
        with Path("config/template_config.toml").open(encoding="utf-8") as file:
            self.config = NuConfig(file)
        with Session(self.engine) as session:
            self.add_user(session, 1, "Shop owner")
            session.add(db.Admin(user_id=1, is_owner=True))
            session.commit()

    def add_user(self, session, user_id, name):
        session.execute(db.User.__table__.insert(),
                        {"user_id": user_id, "first_name": name, "language": "en", "credit": 0})

    def worker(self, user_id=1, name="Shop owner", started_at=None):
        user = SimpleNamespace(id=user_id, first_name=name, last_name=None,
                               username=None, language_code="en")
        worker = Worker(Mock(), SimpleNamespace(id=user_id), user, self.config, self.engine,
                        started_at=started_at)
        self.addCleanup(worker.session.close)
        worker.loc = Localization("en", fallback="en")
        return worker

    def test_customer_starts_are_recorded_once_per_user(self):
        early = datetime(2026, 12, 11, 8, 0, tzinfo=timezone(timedelta(hours=4)))
        late = early + timedelta(hours=1)
        for started_at in (early, late, early):
            worker = self.worker(user_id=2, name="Customer", started_at=started_at)
            with patch.object(worker, "_Worker__user_menu"):
                worker.run()
        owner = self.worker(started_at=early)
        with patch.object(owner, "_Worker__admin_menu"):
            owner.run()

        with Session(self.engine) as session:
            visit = session.query(db.Visitor).one()
            self.assertEqual(visit.user_id, 2)
            self.assertEqual(visit.first_start, datetime(2026, 12, 11, 4, 0))
            self.assertEqual(visit.latest_start, datetime(2026, 12, 11, 5, 0))

    def test_admin_list_pages_through_existing_and_tracked_customers(self):
        with Session(self.engine) as session:
            for user_id in range(2, 12):
                self.add_user(session, user_id, "Existing customer")
            self.add_user(session, 12, "Current <customer>")
            db.Visitor.record_start(session, 12, datetime(2026, 12, 11, 4, 0))
            session.commit()

        owner = self.worker()
        loc = owner.loc.get
        choices = [loc("menu_next"), loc("menu_cancel")]
        with patch.object(owner, "_Worker__wait_for_specific_message", side_effect=choices):
            owner._Worker__visitors_menu()
        first, second = [call.args[1] for call in owner.bot.send_message.call_args_list]
        self.assertIn("Visitors (11)", first)
        self.assertIn("Page 1 of 2", first)
        self.assertIn("<b>Current &lt;customer&gt;</b> · <code>12</code>", first)
        self.assertIn("First recorded start 2026-12-11 04:00 UTC", first)
        self.assertIn("Start dates unavailable.", second)
        self.assertIn("<code>11</code>", second)
        self.assertNotIn("Shop owner", first + second)
        self.assertEqual((first + second).count("<code>"), 11)

    def test_visitors_menu_follows_existing_customer_access_permissions(self):
        class StopMenu(Exception):
            pass

        for is_owner, can_credit, allowed in ((True, False, True), (False, True, True), (False, False, False)):
            with self.subTest(is_owner=is_owner, can_credit=can_credit):
                worker = self.worker()
                worker.admin = SimpleNamespace(is_owner=is_owner, create_transactions=can_credit,
                                               edit_products=True, receive_orders=False)
                button = worker.loc.get("menu_visitors")
                with patch.object(worker, "_Worker__visitors_menu") as menu, patch.object(
                    worker, "_Worker__wait_for_specific_message", side_effect=[button, StopMenu],
                ):
                    with self.assertRaises(StopMenu):
                        worker._Worker__admin_menu()
                    self.assertEqual(menu.called, allowed)
                keyboard = worker.bot.send_message.call_args_list[0].kwargs["reply_markup"].keyboard
                self.assertEqual(any(key.text == button for row in keyboard for key in row), allowed)

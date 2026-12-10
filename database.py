import logging
import typing
from html import escape

import telegram
from sqlalchemy import Column, ForeignKey, UniqueConstraint, case, select, text
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy import Integer, BigInteger, String, Text, LargeBinary, DateTime, Boolean
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import relationship, backref, deferred

import catalog_crypto
import utils
from locations import Area

if typing.TYPE_CHECKING:
    import worker

log = logging.getLogger(__name__)


def begin_sqlite_write(session):
    connection = session.connection()
    if not connection.connection.in_transaction:
        connection.exec_driver_sql("BEGIN IMMEDIATE")


# Create a base class to define all the database subclasses
TableDeclarativeBase = declarative_base()


# Define all the database tables using the sqlalchemy declarative base
class User(TableDeclarativeBase):
    """A Telegram user who used the bot at least once."""

    # Telegram data
    user_id = Column(BigInteger, primary_key=True)
    first_name = Column(String, nullable=False)
    last_name = Column(String)
    username = Column(String)
    language = Column(String, nullable=False)

    # Current wallet credit
    credit = Column(Integer, nullable=False)

    # Extra table parameters
    __tablename__ = "users"

    def __init__(self, w: "worker.Worker", shop_language: str = None, **kwargs):
        # Initialize the super
        super().__init__(**kwargs)
        # Get the data from telegram
        self.user_id = w.telegram_user.id
        self.first_name = w.telegram_user.first_name
        self.last_name = w.telegram_user.last_name
        self.username = w.telegram_user.username
        self.language = (shop_language or w.telegram_user.language_code
                         or w.cfg["Language"]["default_language"])
        # The starting wallet value is 0
        self.credit = 0

    def __str__(self):
        """Describe the user in the best way possible given the available data."""
        if self.username is not None:
            return f"@{self.username}"
        elif self.last_name is not None:
            return f"{self.first_name} {self.last_name}"
        else:
            return self.first_name

    def identifiable_str(self):
        """Describe the user in the best way possible, ensuring a way back to the database record exists."""
        return f"user_{self.user_id} ({str(self)})"

    def mention(self):
        """Mention the user in the best way possible given the available data."""
        if self.username is not None:
            return f"@{self.username}"
        else:
            return f"[{self.first_name}](tg://user?id={self.user_id})"

    def recalculate_credit(self):
        """Recalculate the credit for this user by calculating the sum of the values of all their transactions."""
        valid_transactions: typing.List[Transaction] = [t for t in self.transactions if not t.refunded]
        self.credit = sum(map(lambda t: t.value, valid_transactions))

    @property
    def full_name(self):
        if self.last_name:
            return f"{self.first_name} {self.last_name}"
        else:
            return self.first_name

    def __repr__(self):
        return f"<User {self.mention()} having {self.credit} credit>"


class Visitor(TableDeclarativeBase):
    """First and latest recorded /start timestamps for a Telegram user, in UTC."""

    __tablename__ = "visitors"

    user_id = Column(BigInteger, ForeignKey("users.user_id"), primary_key=True)
    first_start = Column(DateTime, nullable=False)
    latest_start = Column(DateTime, nullable=False)

    @classmethod
    def record_start(cls, session, user_id, started_at):
        # The user may have been created in the same transaction.
        session.flush()
        insert = sqlite_insert if session.get_bind().dialect.name == "sqlite" else postgres_insert
        record = insert(cls.__table__).values(user_id=user_id, first_start=started_at, latest_start=started_at)
        session.execute(record.on_conflict_do_update(
            index_elements=[cls.user_id],
            set_={
                "first_start": case((record.excluded.first_start < cls.first_start, record.excluded.first_start),
                                    else_=cls.first_start),
                "latest_start": case((record.excluded.latest_start > cls.latest_start, record.excluded.latest_start),
                                     else_=cls.latest_start),
            },
        ))


class ShopSetting(TableDeclarativeBase):
    """Persistent overrides for settings edited by the shop owner."""

    __tablename__ = "shop_settings"

    name = Column(String, primary_key=True)
    value = Column(String, nullable=False)

    @classmethod
    def get_value(cls, engine, name, default=None):
        with engine.connect() as connection:
            value = connection.execute(select(cls.value).where(cls.name == name)).scalar_one_or_none()
        return default if value is None else value

    @classmethod
    def set_value(cls, engine, name, value):
        table = cls.__table__
        update = table.update().where(table.c.name == name).values(value=value)
        with engine.begin() as connection:
            if connection.execute(update).rowcount:
                return
            try:
                with connection.begin_nested():
                    connection.execute(table.insert().values(name=name, value=value))
            except IntegrityError:
                # A concurrent writer may have created this setting after our update.
                if not connection.execute(update).rowcount:
                    raise

    @classmethod
    def get_language(cls, engine, config):
        language = cls.get_value(engine, "default_language")
        if language in config["Language"]["enabled_languages"]:
            return language
        return None


# Separate tables let existing shops acquire location data without altering their tables.
class CustomerLocation(TableDeclarativeBase):
    __tablename__ = "customer_locations"

    user_id = Column(BigInteger, ForeignKey("users.user_id"), primary_key=True)
    city = Column(String, nullable=False)
    district = Column(String, nullable=False)


class OrderLocation(TableDeclarativeBase):
    __tablename__ = "order_locations"

    order_id = Column(Integer, ForeignKey("orders.order_id"), primary_key=True)
    city = Column(String, nullable=False)
    district = Column(String, nullable=False)


class CategoryUnavailable(ValueError):
    pass


class Category(TableDeclarativeBase):
    __tablename__ = "categories"

    id = Column(Integer, primary_key=True)
    _name = Column("encrypted_name", LargeBinary, nullable=False)

    @classmethod
    def create(cls, session, name):
        category = cls(_name=b"")
        session.add(category)
        session.flush()
        category.name = name
        return category

    @property
    def name(self):
        return catalog_crypto.decrypt(self.id, b"category-name", self._name).decode("utf-8") or None

    @name.setter
    def name(self, value):
        if not value.strip():
            raise ValueError("A category name is required.")
        self._name = catalog_crypto.encrypt(self.id, b"category-name", value.encode("utf-8"))

    def delete(self):
        # Keep the ID reserved for historical references and stale menu selections.
        self._name = catalog_crypto.encrypt(self.id, b"category-name", b"")

    @classmethod
    def active(cls, session, *, ids=None):
        categories = session.query(cls).populate_existing()
        if ids is not None:
            categories = categories.filter(cls.id.in_(ids))
        return [category for category in categories if category.name is not None]

    @classmethod
    def lock_for_update(cls, session):
        if session.get_bind().dialect.name == "sqlite":
            begin_sqlite_write(session)
        else:
            session.execute(text("LOCK TABLE categories IN SHARE ROW EXCLUSIVE MODE"))

    @classmethod
    def get_active_for_update(cls, session, category_id):
        cls.lock_for_update(session)
        category = session.get(cls, category_id, populate_existing=True)
        return category if category is not None and category.name is not None else None


class Product(TableDeclarativeBase):
    """A purchasable product."""

    __tablename__ = "products"

    id = Column(Integer, primary_key=True)
    _details = Column("encrypted_details", LargeBinary, nullable=False)
    _image = deferred(Column("encrypted_image", LargeBinary))

    @classmethod
    def create(cls, session, *, name, description, price, areas, category_id):
        if category_id is None or Category.get_active_for_update(session, category_id) is None:
            raise CategoryUnavailable("A valid category is required.")
        # Allocate the existing numeric ID inside this transaction so every
        # ciphertext is authenticated against its product and field.
        product = cls(_details=b"")
        session.add(product)
        session.flush()
        product._details = catalog_crypto.encrypt_details(product.id, {
            "name": name,
            "description": description,
            "price": price,
            "deleted": False,
            "areas": sorted(areas),
            "category_id": category_id,
        })
        return product

    def read_details(self):
        return catalog_crypto.decrypt_details(self.id, self._details)

    def update_details(self, **changes):
        details = self.read_details()
        details.update(changes)
        self._details = catalog_crypto.encrypt_details(self.id, details)

    @property
    def name(self):
        return self.read_details()["name"]

    @property
    def description(self):
        return self.read_details()["description"]

    @property
    def price(self):
        return self.read_details()["price"]

    @property
    def category_id(self):
        return self.read_details().get("category_id")

    @property
    def has_image(self):
        return self._image is not None

    @classmethod
    def active(cls, session):
        return [product for product in session.query(cls).populate_existing() if not product.read_details()["deleted"]]

    def is_available_in(self, area: Area):
        details = self.read_details()
        return (not details["deleted"] and details["price"] is not None
                and (not details["areas"] or list(area) in details["areas"]))

    def get_areas(self):
        return {Area(*area) for area in self.read_details()["areas"]}

    def set_areas(self, areas):
        self.update_details(areas=sorted(areas))

    @classmethod
    def lock_for_update(cls, session, product_ids):
        if session.get_bind().dialect.name == "sqlite":
            # SQLite uses a database-wide write lock instead of row locks.
            begin_sqlite_write(session)
        else:
            session.query(cls.id).filter(cls.id.in_(product_ids)).order_by(cls.id).with_for_update().all()

    def text(self, w: "worker.Worker", *, style: str = "full", cart_qty: int = None):
        """Return the product details formatted with Telegram HTML. The image is omitted."""
        if style == "short":
            return f"{cart_qty}x {utils.telegram_html_escape(self.name)} - {str(w.Price(self.price) * cart_qty)}"
        elif style == "full":
            if cart_qty is not None:
                cart = w.loc.get("in_cart_format_string", quantity=cart_qty)
            else:
                cart = ''
            return w.loc.get("product_format_string", name=utils.telegram_html_escape(self.name),
                             description=utils.telegram_html_escape(self.description),
                             price=str(w.Price(self.price)),
                             cart=cart)
        else:
            raise ValueError("style is not an accepted value")

    def send_as_message(self, w: "worker.Worker", chat_id: int) -> dict:
        """Send a message containing the product data."""
        if self.has_image:
            photo = catalog_crypto.decrypt(self.id, b"image", self._image)
            msg = w.bot.send_photo(chat_id, photo, caption=self.text(w))
        else:
            msg = w.bot.send_message(chat_id, self.text(w))
        return msg.to_dict()

    def set_image(self, photo: bytes):
        self._image = catalog_crypto.encrypt(self.id, b"image", photo)


class Transaction(TableDeclarativeBase):
    """A greed wallet transaction.
    Wallet credit ISN'T calculated from these, but they can be used to recalculate it."""
    # TODO: split this into multiple tables

    # The internal transaction ID
    transaction_id = Column(Integer, primary_key=True)
    # The user whose credit is affected by this transaction
    user_id = Column(BigInteger, ForeignKey("users.user_id"), nullable=False)
    user = relationship("User", backref=backref("transactions"))
    # The value of this transaction. Can be both negative and positive.
    value = Column(Integer, nullable=False)
    # Refunded status: if True, ignore the value of this transaction when recalculating
    refunded = Column(Boolean, default=False)
    # Extra notes on the transaction
    notes = Column(Text)

    # Payment provider
    provider = Column(String)
    # Transaction ID supplied by Telegram
    telegram_charge_id = Column(String)
    # Transaction ID supplied by the payment provider
    provider_charge_id = Column(String)
    # Extra transaction data, may be required by the payment provider in case of a dispute
    payment_name = Column(String)
    payment_phone = Column(String)
    payment_email = Column(String)

    # Order ID
    order_id = Column(Integer, ForeignKey("orders.order_id"))
    order = relationship("Order", back_populates="transaction")

    # Extra table parameters
    __tablename__ = "transactions"
    __table_args__ = (UniqueConstraint("provider", "provider_charge_id"),)

    def text(self, w: "worker.Worker"):
        string = f"<b>T{self.transaction_id}</b> | {str(self.user)} | {w.Price(self.value)}"
        if self.refunded:
            string += f" | {w.loc.get('emoji_refunded')}"
        if self.provider:
            string += f" | {self.provider}"
        if self.notes:
            string += f" | {self.notes}"
        if self.payment_name:
            string += f" | {self.payment_name}"
        if self.payment_phone:
            string += f" | +{self.payment_phone}"
        if self.payment_email:
            string += f" | {self.payment_email}"
        return string

    def __repr__(self):
        return f"<Transaction {self.transaction_id} for User {self.user_id}>"


class Admin(TableDeclarativeBase):
    """A greed administrator with his permissions."""

    # The telegram id
    user_id = Column(BigInteger, ForeignKey("users.user_id"), primary_key=True)
    user = relationship("User")
    # Permissions
    edit_products = Column(Boolean, default=False)
    receive_orders = Column(Boolean, default=False)
    create_transactions = Column(Boolean, default=False)
    display_on_help = Column(Boolean, default=False)
    is_owner = Column(Boolean, default=False)
    # Live mode enabled
    live_mode = Column(Boolean, default=False)

    # Extra table parameters
    __tablename__ = "admins"

    def __repr__(self):
        return f"<Admin {self.user_id}>"


class Order(TableDeclarativeBase):
    """An order which has been placed by an user.
    It may include multiple products, available in the OrderItem table."""

    # The unique order id
    order_id = Column(Integer, primary_key=True)
    # The user who placed the order
    user_id = Column(BigInteger, ForeignKey("users.user_id"))
    user = relationship("User")
    # Date of creation
    creation_date = Column(DateTime, nullable=False)
    # Date of delivery
    delivery_date = Column(DateTime)
    # Date of refund: if null, product hasn't been refunded
    refund_date = Column(DateTime)
    # Refund reason: if null, product hasn't been refunded
    refund_reason = Column(Text)
    # List of items in the order
    items: typing.List["OrderItem"] = relationship("OrderItem", back_populates="order")
    # Extra details specified by the purchasing user
    notes = Column(Text)
    # Linked transaction
    transaction = relationship("Transaction", back_populates="order", uselist=False)

    # Extra table parameters
    __tablename__ = "orders"
    location = relationship("OrderLocation", uselist=False, cascade="all, delete-orphan")

    def __repr__(self):
        return f"<Order {self.order_id} placed by User {self.user_id}>"

    def text(self, w: "worker.Worker", user=False):
        items = ""
        if self.location:
            items = w.loc.get("order_location", city=escape(self.location.city),
                              district=escape(self.location.district)) + "\n\n"
        for item in self.items:
            items += item.text(w) + "\n"
        if self.delivery_date is not None:
            status_emoji = w.loc.get("emoji_completed")
            status_text = w.loc.get("text_completed")
        elif self.refund_date is not None:
            status_emoji = w.loc.get("emoji_refunded")
            status_text = w.loc.get("text_refunded")
        else:
            status_emoji = w.loc.get("emoji_not_processed")
            status_text = w.loc.get("text_not_processed")
        if user and w.cfg["Appearance"]["full_order_info"] == "no":
            return w.loc.get("user_order_format_string",
                             status_emoji=status_emoji,
                             status_text=status_text,
                             items=items,
                             notes=self.notes,
                             value=str(w.Price(-self.transaction.value))) + \
                   (w.loc.get("refund_reason", reason=self.refund_reason) if self.refund_date is not None else "")
        else:
            return status_emoji + " " + \
                   w.loc.get("order_number", id=self.order_id) + "\n" + \
                   w.loc.get("order_format_string",
                             user=self.user.mention(),
                             date=self.creation_date.isoformat(),
                             items=items,
                             notes=self.notes if self.notes is not None else "",
                             value=str(w.Price(-self.transaction.value))) + \
                   (w.loc.get("refund_reason", reason=self.refund_reason) if self.refund_date is not None else "")


class OrderItem(TableDeclarativeBase):
    """A product that has been purchased as part of an order."""

    # The unique item id
    item_id = Column(Integer, primary_key=True)
    # The product that is being ordered
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False)
    product = relationship("Product")
    # The order in which this item is being purchased
    order_id = Column(Integer, ForeignKey("orders.order_id"), nullable=False)
    order = relationship("Order", back_populates="items")

    # Extra table parameters
    __tablename__ = "orderitems"

    def text(self, w: "worker.Worker"):
        return f"{self.product.name} - {str(w.Price(self.product.price))}"

    def __repr__(self):
        return f"<OrderItem {self.item_id}>"

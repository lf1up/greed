<div align="center">
<img alt="" src=".media/icon-512.png" height="128" style="border-radius: 100%;">
<hgroup>
<h1>Greed</h1>
<p>Customizable, multilanguage Telegram shop bot</p>
</hgroup>
</div>

> [!Caution]
>
> If you are here to complain about a store using this software, you're in the wrong place.
>
> I (Steffo) don't operate nor support any store using Greed.
>
> This was my high school finals project and is provided here for showcase purposes.

## DigitalOcean App Platform

Select the `live` branch and leave the source directory empty. App Platform detects the
root `Dockerfile`. Deploy one worker using the image’s default run command.
For a USDT-only shop, set these worker variables at runtime.

| Variable | Value |
| --- | --- |
| `TELEGRAM_BOT_TOKEN` | Your BotFather token. Mark it encrypted. |
| `DB_ENGINE` | `${postgres-db.DATABASE_URL}` for an attached PostgreSQL component named `postgres-db`. Substitute your component name. |
| `CRYPTO_TOPUP_ADDRESS` | Your public USDT receiving address on TRON (TRC-20). |

When a bot token is supplied and the config file is absent, Greed uses its bundled template
in memory. You can leave `CONFIG_PATH` unset. In this mode manual manager credits are
enabled by default. Set `GREED__PAYMENTS__CASH__ENABLE_PAY_WITH_CASH=true` to offer cash
payments or `TELEGRAM_PAYMENT_PROVIDER_TOKEN` to offer card invoices.

Every setting in [the config template](config/template_config.toml) can be overridden
using `GREED__SECTION__KEY`, with another double underscore for each nested table.
For example:

```dotenv
GREED__LANGUAGE__DEFAULT_LANGUAGE=en
GREED__LANGUAGE__ENABLED_LANGUAGES=["en","ru","hy"]
GREED__PAYMENTS__CASH__ENABLE_PAY_WITH_CASH=false
GREED__PAYMENTS__CASH__ENABLE_CREATE_TRANSACTION=true
```

Enter strings directly, lists as JSON arrays, and booleans as `true`/`false` or `1`/`0`.
Existing config files remain the base for overrides. A fully qualified `GREED__...` variable
takes precedence over its short alias, which takes precedence over the file value.

## Manager contact

To show **Manager** next to **Add funds**, set the runtime variable
`TELEGRAM_MANAGER_USERNAME` to the manager’s public Telegram username, such as
`@your_manager`. Customers can open a direct chat from the button.

## Manual USDT top-ups

Set the runtime environment variable `CRYPTO_TOPUP_ADDRESS` to your public TRON receiving
address and restart Greed, or save it in **Admin → Shop settings → USDT receiving address**.
**Add Credit → With crypto** appears when an address is configured and shows the USDT
(TRC-20) instructions. Confirm that the address belongs to your wallet before sharing it.

Agree on the amount in shop currency and how to identify each deposit before the customer pays.
Verify the confirmed USDT transfer on TRON and its association with the customer. A public
transaction hash alone does not identify the payer. An authorized manager can then use
**Create transaction** to credit the shop balance. Record the transfer reference in the
transaction notes and check previous credits to avoid applying it twice.
This flow uses the existing `Payments.Cash.enable_create_transaction` setting for manual credits.

## Shop settings

The shop owner can open **Shop settings** from the Telegram admin menu.

- **Shop language** sets the default for new customers. Existing customers keep their
  saved language if it is enabled. If their saved language was removed, Greed switches it
  to the shop default the next time they start the bot. English, Russian, and Armenian
  are enabled by default.
- **USDT receiving address** accepts a public TRON address and asks for confirmation.
  New top-up instructions show the saved address.

Both settings are stored in the database and take precedence over the deployment defaults.
Greed creates the settings table at startup. Use persistent PostgreSQL on App Platform.

## Shop locations

Customers pick a city and district through **Choose location** before opening the catalog
or viewing past orders. The bot saves the selection and records the area on each new order.

When adding a product or editing **Product availability**, managers can choose **All locations**
or select one or more districts across cities. Use **Cities** to switch cities and
**Save locations** to apply the selections. Greed creates the location tables at startup and
preserves existing product restrictions and order histories.

## Shop categories

**Order products** opens the list of categories with products available in the customer's district.
Managers can create, rename, and delete categories under **Categories**, beside **Products**.
Before deleting a category with active products, move them to another category.
Every new product needs a category. Use **Change category** on an existing product to move it.
At startup, Greed assigns existing uncategorized products to **General** and preserves their
availability and order references.

## Shop visitors

**Visitors** in the admin panel shows the number of unique customers and lists their Telegram
names and IDs. The owner and managers with permission to create transactions can open the list.
Greed records each customer's first and latest `/start` times in UTC. Existing customers appear
in the list, and their dates become available after their next `/start`.

## Catalog encryption

Greed encrypts product names, descriptions, prices, images, availability, deletion status,
category names, and category assignments before sending them to the database. The database
retains product IDs for order references. Wallet balances, transaction totals, order records,
and other shop data use their existing schema. Greed filters the decrypted catalog in memory
and suppresses raw request and exception details in server logs.

Set `PRODUCT_ENCRYPTION_KEY` as an encrypted runtime variable. Its value is a base64
encoding of a randomly generated 32-byte key. For example, generate it locally with
`openssl rand -base64 32` and store a backup of the key separately from the database.
The same key is required to restore an encrypted database.

### Upgrade the catalog in place

Keep the same `DB_ENGINE` and deploy with `PRODUCT_ENCRYPTION_KEY` set. Startup encrypts
the legacy catalog, verifies the new ciphertext, and replaces the old columns in one
transaction. Product IDs, order items, user records, wallet balances, and transactions
stay in the same database. Previous database versions, backups, and transaction logs
can still contain plaintext written before the upgrade.

For a manual upgrade of an empty catalog, pause the worker and run
`uv run --frozen --extra postgres python migrate_catalog.py --empty-catalog-in-place`
with the same environment variables.

### Move an existing shop with products

Pause the old worker before the copy and keep it paused through the cutover. Prepare an
empty destination database. With the same encryption key configured, run
`uv run --frozen --extra postgres python migrate_catalog.py`. Set
`PRODUCT_SOURCE_DB_ENGINE` to the old database URL and `DB_ENGINE` to the new URL.
The script copies Greed data to the destination and encrypts catalog values before
inserting them. It leaves the source database intact and refuses a populated destination.

After verifying the copied data, deploy the encryption-enabled worker against the new
database. The old database, snapshots, and backups taken before cutover can still
contain plaintext. Handle their retention separately.

## Screenshots

![](.media/screenshot-1.png)
![](.media/screenshot-2.png)
![](.media/screenshot-3.png)

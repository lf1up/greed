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

## Manual USDT top-ups

Set the runtime environment variable `CRYPTO_TOPUP_ADDRESS` to your public TRON receiving
address and restart Greed. **Add Credit → USDT (TRC-20)** shows the same address to every
customer. Leaving the variable empty hides the option. Greed validates the address checksum
at startup. Confirm that the address belongs to your wallet before sharing it.

Agree on the amount in shop currency and how to identify each deposit before the customer pays.
Verify the confirmed USDT transfer on TRON and its association with the customer. A public
transaction hash alone does not identify the payer. An authorized manager can then use
**Create transaction** to credit the shop balance. Record the transfer reference in the
transaction notes and check previous credits to avoid applying it twice.
This flow uses the existing `Payments.Cash.enable_create_transaction` setting for manual credits.

## Screenshots

![](.media/screenshot-1.png)
![](.media/screenshot-2.png)
![](.media/screenshot-3.png)

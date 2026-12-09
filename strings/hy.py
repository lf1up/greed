# Armenian localization for Greed

currency_symbol = "€"
currency_format_string = "{value} {symbol}"
in_stock_format_string = "Առկա է՝ {quantity}"
in_cart_format_string = "Զամբյուղում՝ {quantity}"

product_format_string = "<b>{name}</b>\n{description}\n{price}\n<b>{cart}</b>"
order_number = "Պատվեր №{id}"
order_format_string = (
    "Գնորդ՝ {user}\nՍտեղծվել է՝ {date}\n\n{items}\n"
    "Ընդամենը՝ <b>{value}</b>\n\nԳնորդի նշումները՝ {notes}\n"
)
user_order_format_string = (
    "{status_emoji} <b>Պատվեր՝ {status_text}</b>\n{items}\n"
    "Ընդամենը՝ <b>{value}</b>\n\nՆշումներ՝ {notes}\n"
)
loading_transactions = "<i>Գործարքները բեռնվում են։ Խնդրում ենք մի փոքր սպասել։</i>"
transactions_page = "Էջ <b>{page}</b>\n\n{transactions}"
csv_caption = "📄 CSV ֆայլը պարունակում է խանութում գրանցված բոլոր գործարքները։"

conversation_after_start = "Բարի գալուստ խանութ։"
conversation_open_user_menu = "Ընտրեք գործողությունը։\n💰 Ձեր հաշվեկշիռը՝ <b>{credit}</b>։"
conversation_open_admin_menu = "💼 <b>Կառավարման վահանակ</b>\nԸնտրեք գործողությունը։"
conversation_payment_method = "Ինչպե՞ս եք ցանկանում համալրել հաշվեկշիռը։"
error_no_topup_methods = "Հաշվեկշռի համալրումն այս պահին հասանելի չէ։"
conversation_admin_select_product = "✏️ Ո՞ր ապրանքն եք ցանկանում խմբագրել։"
conversation_admin_select_product_to_delete = "❌ Ո՞ր ապրանքն եք ցանկանում ջնջել։"
conversation_admin_select_user = "Ընտրեք օգտատիրոջը։"
conversation_cart_actions = (
    "<i>Ապրանքները զամբյուղում ավելացնելու համար սեղմեք «Ավելացնել» համապատասխան ապրանքի տակ։ "
    "Պատվերը շարունակելու համար վերադարձեք այս հաղորդագրությանը և սեղմեք «Պատրաստ է»։</i>"
)
conversation_confirm_cart = (
    "🛒 Ձեր զամբյուղում են՝\n{product_list}\nԸնդամենը՝ <b>{total_cost}</b>\n\n"
    "<i>Շարունակելու համար սեղմեք «Պատրաստ է», չեղարկելու համար՝ «Չեղարկել»։</i>"
)
conversation_live_orders_start = (
    "Դուք <b>Ընթացիկ պատվերներ</b> բաժնում եք։ Նոր պատվերները կհայտնվեն այս զրույցում։ "
    "Կարող եք նշել, որ պատվերը կատարվել է, կամ գումարը վերադարձնել գնորդի հաշվեկշռին։"
)
conversation_live_orders_stop = "<i>Պատվերների հոսքը դադարեցնելու համար սեղմեք «Դադարեցնել»։</i>"
conversation_open_help_menu = "Ինչո՞վ կարող ենք օգնել։"
conversation_confirm_admin_promotion = "Այս օգտատիրոջը նշանակե՞լ 💼 կառավարիչ։ Գործողությունն անշրջելի է։"
conversation_language_select = "Ընտրեք լեզուն։"
conversation_switch_to_user_mode = (
    "Դուք անցնում եք 👤 գնորդի ռեժիմ։ Կառավարման վահանակ վերադառնալու համար ուղարկեք /start։"
)
conversation_expired = "🕐 Զրույցն ավարտվել է անգործության պատճառով։ Վերսկսելու համար ուղարկեք /start։"

menu_order = "🛒 Պատվիրել ապրանքներ"
menu_order_status = "🛍 Իմ պատվերները"
menu_add_credit = "💵 Համալրել հաշվեկշիռը"
menu_bot_info = "ℹ️ Բոտի մասին"
menu_cash = "💵 Կանխիկ"
menu_crypto = "🪙 Կրիպտոարժույթով"
menu_credit_card = "💳 Բանկային քարտով"
menu_products = "📝️ Ապրանքներ"
menu_orders = "📦 Պատվերներ"
menu_transactions = "💳 Գործարքների ցանկ"
menu_edit_credit = "💰 Ստեղծել գործարք"
menu_user_mode = "👤 Անցնել գնորդի ռեժիմ"
menu_add_product = "✨ Նոր ապրանք"
menu_delete_product = "❌ Ջնջել ապրանքը"
menu_cancel = "🔙 Չեղարկել"
menu_skip = "⏭ Բաց թողնել"
menu_done = "✅️ Պատրաստ է"
menu_pay = "💳 Վճարել"
menu_complete = "✅ Նշել որպես կատարված"
menu_refund = "✴️ Վերադարձնել գումարը"
menu_stop = "🛑 Դադարեցնել"
menu_add_to_cart = "➕ Ավելացնել"
menu_remove_from_cart = "➖ Հեռացնել"
menu_help = "❓ Օգնություն"
menu_guide = "📖 Ուղեցույց"
menu_next = "▶️ Հաջորդը"
menu_previous = "◀️ Նախորդը"
menu_contact_shopkeeper = "👨‍💼 Կապվել խանութի հետ"
menu_csv = "📄 .csv"
menu_edit_admins = "🏵 Խմբագրել կառավարիչների ցանկը"
menu_language = "🌐 Լեզու"

menu_contact_manager = "👤 Կապվել կառավարչի հետ"
contact_manager_prompt = "Սեղմեք կոճակը՝ խանութի կառավարչի հետ Telegram-ում զրույց բացելու համար։"

emoji_not_processed = "*️⃣"
emoji_completed = "✅"
emoji_refunded = "✴️"
emoji_yes = "✅"
emoji_no = "🚫"
text_not_processed = "սպասման մեջ է"
text_completed = "կատարված է"
text_refunded = "գումարը վերադարձված է"
text_not_for_sale = "Չի վաճառվում"

ask_product_name = "Մուտքագրեք ապրանքի անունը։"
ask_product_description = "Մուտքագրեք ապրանքի նկարագրությունը։"
ask_product_price = "Մուտքագրեք ապրանքի գինը։ Եթե ապրանքը դեռ չի վաճառվում, մուտքագրեք <code>X</code>։"
ask_product_image = "🖼 Ուղարկեք ապրանքի լուսանկարը կամ սեղմեք «Բաց թողնել»։"
ask_order_notes = "Ցանկանո՞ւմ եք նշում թողնել պատվերի համար։ Այն տեսանելի կլինի խանութի կառավարիչներին։"
ask_refund_reason = "Գրեք գումարը վերադարձնելու պատճառը։ Այն տեսանելի կլինի գնորդին։"
ask_transaction_notes = "Գրեք գործարքի նշումը։ Այն տեսանելի կլինի գնորդին և կառավարիչներին։"
ask_credit = (
    "Մուտքագրեք գումարը։ Գնորդի հաշվեկշիռը համալրելու համար օգտագործեք <code>+</code>, "
    "իսկ գումար հանելու համար՝ <code>-</code>։"
)
admin_properties = "<b>{name} օգտատիրոջ թույլտվությունները</b>"
prop_edit_products = "Խմբագրել ապրանքները"
prop_receive_orders = "Ստանալ պատվերները"
prop_create_transactions = "Կառավարել գործարքները"
prop_display_on_help = "Ցուցադրել գնորդներին"
downloading_image = "Լուսանկարը ներբեռնվում է։ Խնդրում ենք սպասել։"
edit_current_value = "Ներկա արժեքը՝\n<pre>{value}</pre>\n<i>Այն պահպանելու համար սեղմեք «Բաց թողնել»։</i>"

payment_usdt = (
    "Հաշվեկշիռը համալրելու համար ուղարկեք USDT TRON ցանցով (TRC-20)։\n"
    "<code>{address}</code>\n\n"
    "Փոխանցումից առաջ գումարը համաձայնեցրեք խանութի հետ և հայտնեք ձեր գնորդի ID-ն՝ "
    "<code>{user_id}</code>։\n"
    "Խանութը կհամալրի ձեր հաշվեկշիռը փոխանցումը ստուգելուց հետո։"
)
payment_usdt_manager = "👤 Կապվել կառավարչի հետ՝ {contact}"

payment_cash = "Խանութում կարող եք վճարել կանխիկ։ Վճարելիս հայտնեք այս ID-ն՝\n<b>{user_cash_id}</b>։"
payment_cc_amount = "Որքա՞ն գումար եք ցանկանում ավելացնել։ Ընտրեք գումարը կամ մուտքագրեք այն։"
payment_invoice_title = "Հաշվեկշռի համալրում"
payment_invoice_description = "Այս հաշիվը վճարելիս ձեր հաշվեկշռին կավելանա {amount}։"
payment_invoice_label = "Համալրում"
payment_invoice_fee_label = "Գործարքի միջնորդավճար"

notification_order_placed = "Ստացվել է նոր պատվեր։\n\n{order}"
notification_order_completed = "Ձեր պատվերը կատարվել է։\n\n{order}"
notification_order_refunded = "Ձեր պատվերի գումարը վերադարձվել է։\n\n{order}"
notification_transaction_created = "ℹ️ Ձեր հաշվեկշռում գրանցվել է գործարք։\n{transaction}"
refund_reason = "Վերադարձի պատճառը՝\n{reason}"
bot_info = (
    'Այս բոտը հիմնված է <a href="https://github.com/Steffo99/greed">Greed</a> նախագծի վրա։ '
    'Այն հրապարակված է <a href="https://github.com/Steffo99/greed/blob/master/LICENSE.txt">AGPL 3.0</a> արտոնագրով։'
)
help_msg = "Greed-ի ուղեցույցը՝\nhttps://github.com/Steffo99/greed/wiki"
contact_shopkeeper = "Կապվեք աջակցության հետ՝ ընտրելով աշխատակցի անունը։\n{shopkeepers}"

success_product_edited = "✅ Ապրանքը պահպանվել է։"
success_product_deleted = "✅ Ապրանքը ջնջվել է։"
success_order_created = "✅ Պատվերն ուղարկվել է։\n\n{order}"
success_order_completed = "✅ №{order_id} պատվերը նշվել է որպես կատարված։"
success_order_refunded = "✴️ №{order_id} պատվերի գումարը վերադարձվել է։"
success_transaction_created = "✅ Գործարքը գրանցվել է։\n{transaction}"

error_nonprivate_chat = "⚠️ Բոտն աշխատում է միայն անձնական զրույցներում։"
error_no_worker_for_chat = "⚠️ Զրույցն ընդհատվել է։ Վերսկսելու համար ուղարկեք /start։"
error_worker_not_ready = "🕒 Զրույցը բացվում է։ Խնդրում ենք մի փոքր սպասել։"
error_payment_amount_over_max = "⚠️ Մեկ գործարքով կարող եք ավելացնել առավելագույնը {max_amount}։"
error_payment_amount_under_min = "⚠️ Մեկ գործարքով պետք է ավելացնեք առնվազն {min_amount}։"
error_invoice_expired = "⚠️ Վճարման հաշվի ժամկետը լրացել է։ Նոր հաշիվ ստանալու համար կրկին ընտրեք «Համալրել հաշվեկշիռը»։"
error_duplicate_name = "⚠️ Նույն անունով ապրանք արդեն կա։"
error_not_enough_credit = "⚠️ Հաշվեկշռում պատվերի համար բավարար գումար չկա։"
error_order_already_cleared = "⚠️ Այս պատվերն արդեն մշակվել է։"
error_no_orders = "⚠️ Դեռ պատվերներ չկան։"
error_user_does_not_exist = "⚠️ Ընտրված օգտատերը չի գտնվել։"
fatal_conversation_exception = "⚠️ Սխալի պատճառով զրույցն ընդհատվել է։ Վերսկսելու համար ուղարկեք /start։"

menu_shop_settings = "Խանութի կարգավորումներ"
menu_shop_language = "Խանութի լեզու"
menu_shop_usdt_address = "USDT ստանալու հասցե"
shop_language_prompt = "Խանութի ներկայիս լեզուն՝ {language}։ Ընտրեք լեզուն նոր գնորդների համար։"
shop_language_saved = "Խանութի լեզուն փոխվել է՝ {language}։"
shop_usdt_address_prompt = "USDT-ի ներկայիս հասցեն՝ <code>{address}</code>։\nՈւղարկեք TRON-ի նոր հանրային հասցեն։"
shop_usdt_address_invalid = "Մուտքագրեք TRON (TRC-20) ցանցի վավեր հասցե։"
shop_usdt_address_confirm = "Հետագա USDT համալրումների համար օգտագործե՞լ <code>{address}</code> հասցեն։"
shop_usdt_address_saved = "USDT ստանալու նոր հասցեն՝ <code>{address}</code>։"


# Location selection and catalog availability
menu_choose_location = "📍 Ընտրել տարածքը"
menu_your_area = "📍 Ձեր քաղաքը՝ {city}"
choose_location_city = "Ընտրեք քաղաքը։"
choose_location_district = "Ընտրեք թաղամասը։ Քաղաքը՝ {city}։"
customer_area_saved = "📍 Ձեր ընտրությունը՝ {city}, {district}"
error_location_required = "Նախ ընտրեք քաղաքը և թաղամասը։"
error_no_products_in_area = "Այս տարածքում հասանելի ապրանքներ չկան։"
error_cart_location_changed = "Կատալոգը կամ ձեր տարածքը փոխվել է։ Նոր պատվեր սկսելու համար կրկին բացեք կատալոգը։"
menu_edit_product = "✏️ Խմբագրել ապրանքը"
menu_product_availability = "📍 Ապրանքի հասանելիությունը"
choose_product_action = "Ի՞նչ եք ցանկանում փոխել <b>{name}</b> ապրանքի համար։"
choose_product_area = "Ներկայիս հասանելիությունը՝ {area}։ Որտե՞ղ պետք է հասանելի լինի այս ապրանքը։"
menu_all_areas = "Բոլոր տարածքները"
menu_particular_area = "Ընտրել մեկ տարածք"
order_location = "📍 Պատվերի տարածքը՝ {city}, {district}"

# Neelima Pickles

A dependency-free storefront and SQLite-backed ordering API for the Bapatla homemade-food business. The product list starts with prices unset and products unavailable; the owner must set each price and explicitly mark products available before customers can order them. The featured six-pickle combo is preset to ₹1,000, with the default ₹20 delivery fee and an indicative five-hour delivery estimate, but also starts unavailable until enabled.

## Run locally

Requires Python 3.10 or newer. In PowerShell:

```powershell
$env:MANA_ADMIN_PASSWORD = "use-a-unique-long-password"
python server.py
```

Open `http://localhost:8000`. Owner administration is available from the footer. The database is created as `mana_inti_ruchulu.sqlite3`; uploaded images are stored in `uploads/`. Set `MANA_DB_PATH` to use a persistent database location, `PORT` to change the listening port, and `HOST=0.0.0.0` only when binding behind a protected production reverse proxy.

The owner dashboard lets the owner set product details and per-pack prices, upload images, mark products as available or featured, update bilingual homepage copy, delivery charges and estimates, WhatsApp contact and social links, and manage order status. Order requests are validated and totals are calculated by the server, not trusted from the browser. Order requests remain pending until the owner confirms them; opening WhatsApp is not confirmation.

## Deployment notes

This standard-library server is suitable for local testing and small installations behind a production web server. Before public launch, deploy behind HTTPS with a production reverse proxy, configure a strong unique admin password, persistent backups for SQLite and `uploads/`, and restrict server access. The admin password is read from the environment, is never seeded in the database, and must be configured before login is enabled. Admin access tokens expire after eight hours. Images are size/type checked and stored with random filenames. External Unsplash photos are illustrative placeholders; replace them with original food photography and owner-approved images.

The store defaults to the Bapatla-only service area. Delivery locality and full address are required for delivery orders; pickup has no delivery charge. As localities are not centrally validated, the owner should confirm the delivery area when confirming an order. The estimate is explicitly subject to owner confirmation.

The privacy and terms text describes the current order flow and should be reviewed by the business owner before launch. No customer reviews or sales-based best-seller claims are fabricated.

#!/usr/bin/env python3
"""Small dependency-free API and web server for Neelima Pickles."""
from __future__ import annotations

from contextlib import contextmanager
import hmac
import json
import mimetypes
import os
import re
import secrets
import sqlite3
import time
import uuid
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

ROOT = Path(__file__).resolve().parent
DB_PATH = Path(os.environ.get("MANA_DB_PATH", ROOT / "mana_inti_ruchulu.sqlite3"))
UPLOAD_DIR = ROOT / "uploads"
ADMIN_PASSWORD = os.environ.get("MANA_ADMIN_PASSWORD", "")
PORT = int(os.environ.get("PORT", "8000"))
HOST = os.environ.get("HOST", "127.0.0.1")
BASE_PRODUCTS = [
    ("mango", "Mango Pickle", "vegetarian", "A beloved Andhra classic with a bold, tangy chilli kick.", ["250 g", "500 g", "1 kg"], "https://images.unsplash.com/photo-1596040033229-a9821ebd058d?auto=format&fit=crop&w=700&q=80"),
    ("gongura", "Gongura Pickle", "vegetarian", "Gongura greens bring a distinctive, delicious Andhra tang.", ["250 g", "500 g", "1 kg"], "https://images.unsplash.com/photo-1604908176997-125f25cc6f3d?auto=format&fit=crop&w=700&q=80"),
    ("tomato", "Tomato Pickle", "vegetarian", "Ripe tomato, warming spices, and a taste of home.", ["250 g", "500 g", "1 kg"], "https://images.unsplash.com/photo-1547592180-85f173990554?auto=format&fit=crop&w=700&q=80"),
    ("lemon", "Lemon Pickle", "vegetarian", "Zesty, sun-kissed lemon pickle with homestyle spice.", ["250 g", "500 g", "1 kg"], "https://images.unsplash.com/photo-1513558161293-cdabf7a6df82?auto=format&fit=crop&w=700&q=80"),
    ("amla", "Amla Pickle", "vegetarian", "Amla with a bright, tangy edge and traditional seasoning.", ["250 g", "500 g", "1 kg"], "https://images.unsplash.com/photo-1543168256-418811576931?auto=format&fit=crop&w=700&q=80"),
    ("garlic", "Garlic Pickle", "vegetarian", "Fragrant garlic, slow-tossed with a punchy spice blend.", ["250 g", "500 g", "1 kg"], "https://images.unsplash.com/photo-1540148426945-6cf22a6b2383?auto=format&fit=crop&w=700&q=80"),
    ("chilli", "Green Chilli Pickle", "vegetarian", "A lively Andhra favourite for those who love a little heat.", ["250 g", "500 g", "1 kg"], "https://images.unsplash.com/photo-1588252303782-cb80119abd6d?auto=format&fit=crop&w=700&q=80"),
    ("chicken", "Chicken Pickle", "non_vegetarian", "Homestyle chicken pickle, seasoned with traditional Andhra spices.", ["250 g", "500 g", "1 kg"], "https://images.unsplash.com/photo-1603894584373-5ac82b2ae398?auto=format&fit=crop&w=700&q=80"),
    ("prawn", "Prawn Pickle", "non_vegetarian", "A coastal-inspired pickle with bold, savoury flavour.", ["250 g", "500 g", "1 kg"], "https://images.unsplash.com/photo-1625944525533-473f1a3d54e7?auto=format&fit=crop&w=700&q=80"),
    ("mutton", "Mutton Pickle", "non_vegetarian", "A rich, slow-cooked pickle with a deeply spiced finish.", ["250 g", "500 g", "1 kg"], "https://images.unsplash.com/photo-1544025162-d76694265947?auto=format&fit=crop&w=700&q=80"),
    ("fish", "Fish Pickle", "non_vegetarian", "Traditional fish pickle with a vibrant coastal Andhra flavour.", ["250 g", "500 g", "1 kg"], "https://images.unsplash.com/photo-1519708227418-c8fd9a32b7a2?auto=format&fit=crop&w=700&q=80"),
    ("meals", "Andhra Meals", "homemade_food", "A comforting Andhra-style meal, prepared fresh to order.", ["Single meal"], "https://images.unsplash.com/photo-1547592180-85f173990554?auto=format&fit=crop&w=700&q=80"),
    ("curries", "Homemade Curries", "homemade_food", "Homestyle curries made with familiar recipes and care.", ["Single portion"], "https://images.unsplash.com/photo-1585937421612-70a008356fbe?auto=format&fit=crop&w=700&q=80"),
    ("snacks", "Traditional Snacks", "homemade_food", "Traditional snacks for tea time, sharing, and happy cravings.", ["250 g", "500 g"], "https://images.unsplash.com/photo-1601050690117-94f5f6fa8bd7?auto=format&fit=crop&w=700&q=80"),
    ("specials", "Daily Specials", "homemade_food", "Ask Sivaji what's cooking fresh in the kitchen today.", ["Please enquire"], "https://images.unsplash.com/photo-1547592180-85f173990554?auto=format&fit=crop&w=700&q=80"),
]
COMBO = ("six-pickle-combo", "Neelima Pickles – Six Homemade Pickles Combo Pack", "vegetarian",
         "Six homemade pickle favourites, six jars, 1 kg combined net weight.", 1000,
         ["1 kg"], "", 0)
SESSIONS: dict[str, float] = {}
LOGIN_ATTEMPTS: dict[str, list[float]] = {}
SETTINGS_DEFAULTS = {
    "delivery_fee": "20", "delivery_estimate": "About 5 hours", "whatsapp": "919949012771",
    "hero_title_en": "", "hero_title_te": "", "hero_subtitle_en": "", "hero_subtitle_te": "",
    "instagram_url": "", "facebook_url": "",
}


@contextmanager
def db():
    con = sqlite3.connect(DB_PATH, timeout=15)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    try:
        yield con
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()


def init_db():
    UPLOAD_DIR.mkdir(exist_ok=True)
    with db() as con:
        con.executescript("""
            CREATE TABLE IF NOT EXISTS products (
                id TEXT PRIMARY KEY, name TEXT NOT NULL, category TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '', price INTEGER, sizes TEXT NOT NULL DEFAULT '[]',
                image TEXT NOT NULL DEFAULT '', available INTEGER NOT NULL DEFAULT 0,
                pack_prices TEXT NOT NULL DEFAULT '{}', sort_order INTEGER NOT NULL DEFAULT 0,
                featured INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS orders (
                id TEXT PRIMARY KEY, customer_name TEXT NOT NULL, phone TEXT NOT NULL,
                fulfilment TEXT NOT NULL, locality TEXT NOT NULL DEFAULT '', address TEXT NOT NULL DEFAULT '',
                items TEXT NOT NULL, subtotal INTEGER NOT NULL, delivery_fee INTEGER NOT NULL,
                total INTEGER NOT NULL, status TEXT NOT NULL DEFAULT 'pending',
                created_at TEXT NOT NULL
            );
        """)
        product_columns = {row["name"] for row in con.execute("PRAGMA table_info(products)")}
        if "featured" not in product_columns:
            con.execute("ALTER TABLE products ADD COLUMN featured INTEGER NOT NULL DEFAULT 0")
        for i, (pid, name, category, desc, sizes, image) in enumerate(BASE_PRODUCTS):
            con.execute("""INSERT OR IGNORE INTO products
                (id,name,category,description,price,sizes,image,available,sort_order)
                VALUES(?,?,?,?,NULL,?,?,0,?)""", (pid, name, category, desc, json.dumps(sizes), image, i))
        con.execute("""INSERT OR IGNORE INTO products
            (id,name,category,description,price,sizes,image,available,sort_order)
            VALUES(?,?,?,?,?,?,?,0,?)""",
            (COMBO[0], COMBO[1], COMBO[2], COMBO[3], COMBO[4], json.dumps(COMBO[5]), "", 99))
        con.execute("UPDATE products SET name=? WHERE id=?", (COMBO[1], COMBO[0]))
        for key, value in SETTINGS_DEFAULTS.items():
            con.execute("INSERT OR IGNORE INTO settings(key,value) VALUES(?,?)", (key, value))


def product_dict(row):
    p = dict(row)
    p["sizes"] = json.loads(p["sizes"])
    p["packPrices"] = json.loads(p.pop("pack_prices"))
    p["available"] = bool(p["available"])
    p["featured"] = bool(p["featured"])
    return p


def clean_text(value, label, max_len, required=False):
    if not isinstance(value, str):
        if required:
            raise ValueError(f"{label} is required")
        return ""
    value = value.strip()
    if required and not value:
        raise ValueError(f"{label} is required")
    if len(value) > max_len or any(ord(c) < 32 and c not in "\n\t" for c in value):
        raise ValueError(f"Invalid {label}")
    return value


def price_for(product, size):
    pack_prices = product["packPrices"]
    price = pack_prices.get(size, product["price"])
    if price is None or price == "":
        return None
    return int(price)


class Handler(BaseHTTPRequestHandler):
    server_version = "ManaIntiRuchulu/1.0"

    def log_message(self, fmt, *args):
        print("%s - %s" % (self.address_string(), fmt % args))

    def send_json(self, status, data, extra_headers=None):
        payload = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", "default-src 'self' https://images.unsplash.com https://fonts.googleapis.com https://fonts.gstatic.com; img-src 'self' data: https://images.unsplash.com; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src 'self' https://fonts.gstatic.com; script-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'")
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(payload)

    def read_json(self):
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length < 1 or length > 1_000_000:
                raise ValueError("Request body must be between 1 byte and 1 MB")
            return json.loads(self.rfile.read(length).decode("utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            raise ValueError("Invalid JSON request")

    def require_admin(self):
        auth = self.headers.get("Authorization", "")
        token = auth.removeprefix("Bearer ").strip()
        if not token or token not in SESSIONS or SESSIONS[token] < time.time():
            raise PermissionError("Owner login required")

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/api/products":
            with db() as con:
                rows = con.execute("SELECT * FROM products ORDER BY sort_order,name").fetchall()
            return self.send_json(200, {"products": [product_dict(r) for r in rows]})
        if path == "/api/settings":
            with db() as con:
                settings = {r["key"]: r["value"] for r in con.execute("SELECT key,value FROM settings")}
            settings["delivery_fee"] = int(settings["delivery_fee"])
            return self.send_json(200, {"settings": settings})
        if path == "/api/bestsellers":
            with db() as con:
                rows = con.execute("SELECT items FROM orders WHERE status!='cancelled'").fetchall()
            sales = {}
            for row in rows:
                for item in json.loads(row["items"]):
                    sales[item["id"]] = sales.get(item["id"], 0) + item["qty"]
            return self.send_json(200, {"products": sorted(sales.items(), key=lambda x: -x[1])[:6]})
        if path.startswith("/api/admin/"):
            try:
                self.require_admin()
                if path == "/api/admin/dashboard":
                    with db() as con:
                        products = [product_dict(r) for r in con.execute("SELECT * FROM products ORDER BY sort_order,name")]
                        settings = {r["key"]: r["value"] for r in con.execute("SELECT key,value FROM settings")}
                        orders = []
                        for row in con.execute("SELECT * FROM orders ORDER BY created_at DESC LIMIT 200"):
                            item = dict(row)
                            item["items"] = json.loads(item["items"])
                            orders.append(item)
                    settings["delivery_fee"] = int(settings["delivery_fee"])
                    return self.send_json(200, {"products": products, "settings": settings, "orders": orders})
            except PermissionError as e:
                return self.send_json(401, {"error": str(e)})
        if path.startswith("/uploads/"):
            name = Path(unquote(path.removeprefix("/uploads/"))).name
            target = UPLOAD_DIR / name
            if target.is_file() and target.parent.resolve() == UPLOAD_DIR.resolve():
                content = target.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", mimetypes.guess_type(target.name)[0] or "application/octet-stream")
                self.send_header("Content-Length", str(len(content)))
                self.send_header("X-Content-Type-Options", "nosniff")
                self.end_headers()
                return self.wfile.write(content)
        return self.serve_static(path)

    def serve_static(self, path):
        public_files = {"/index.html": ROOT / "index.html", "/styles.css": ROOT / "styles.css", "/app.js": ROOT / "app.js"}
        target = public_files.get("/index.html" if path == "/" else path)
        if target is None or not target.is_file():
            self.send_error(404)
            return
        content = target.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", mimetypes.guess_type(target.name)[0] or "application/octet-stream")
        self.send_header("Content-Length", str(len(content)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
        self.end_headers()
        self.wfile.write(content)

    def do_POST(self):
        path = urlparse(self.path).path
        try:
            if path == "/api/admin/login":
                if not ADMIN_PASSWORD:
                    return self.send_json(503, {"error": "Owner login is not configured on the server"})
                now = time.time()
                attempts = [t for t in LOGIN_ATTEMPTS.get(self.client_address[0], []) if now-t < 300]
                if len(attempts) >= 8:
                    LOGIN_ATTEMPTS[self.client_address[0]] = attempts
                    return self.send_json(429, {"error": "Too many login attempts. Try again later."})
                body = self.read_json()
                password = body.get("password", "")
                if not isinstance(password, str) or not hmac.compare_digest(password, ADMIN_PASSWORD):
                    attempts.append(now)
                    LOGIN_ATTEMPTS[self.client_address[0]] = attempts
                    return self.send_json(401, {"error": "Invalid owner password"})
                token = secrets.token_urlsafe(32)
                SESSIONS[token] = now + 8 * 60 * 60
                # Token is returned only to this same-origin app and kept in its runtime memory.
                return self.send_json(200, {"token": token})
            if path == "/api/orders":
                return self.create_order()
            if path == "/api/admin/upload":
                self.require_admin()
                return self.upload_image()
            if path == "/api/admin/products":
                self.require_admin()
                body = self.read_json()
                product = self.validate_product(body)
                product["id"] = re.sub(r"[^a-z0-9-]", "-", product["id"].lower()).strip("-") or uuid.uuid4().hex[:12]
                with db() as con:
                    con.execute("""INSERT INTO products(id,name,category,description,price,sizes,image,available,pack_prices,featured)
                        VALUES(:id,:name,:category,:description,:price,:sizes,:image,:available,:pack_prices,:featured)""", product)
                return self.send_json(201, {"ok": True})
            if path.startswith("/api/admin/"):
                self.require_admin()
                return self.send_json(404, {"error": "Not found"})
        except PermissionError as e:
            return self.send_json(401, {"error": str(e)})
        except ValueError as e:
            return self.send_json(400, {"error": str(e)})
        except sqlite3.IntegrityError:
            return self.send_json(409, {"error": "That product ID already exists"})
        except Exception as e:
            print(f"Request failed: {e}")
            return self.send_json(500, {"error": "The request could not be completed"})
        return self.send_json(404, {"error": "Not found"})

    def create_order(self):
        body = self.read_json()
        name = clean_text(body.get("customer_name"), "customer name", 80, True)
        phone = clean_text(body.get("phone"), "phone", 20, True)
        digits = re.sub(r"\D", "", phone)
        if len(digits) < 7 or len(digits) > 15:
            raise ValueError("Enter a valid phone number")
        fulfilment = body.get("fulfilment")
        if fulfilment not in ("delivery", "pickup"):
            raise ValueError("Choose delivery or pickup")
        city = clean_text(body.get("city", ""), "city", 80, fulfilment == "delivery")
        if fulfilment == "delivery" and city.casefold() != "bapatla":
            raise ValueError("Delivery is available in Bapatla only. Choose pickup or contact the owner.")
        locality = clean_text(body.get("locality", ""), "locality", 100, fulfilment == "delivery")
        address = clean_text(body.get("address", ""), "address", 300, fulfilment == "delivery")
        if fulfilment == "delivery" and len(address) < 5:
            raise ValueError("Enter a complete delivery address")
        raw_items = body.get("items")
        if not isinstance(raw_items, list) or not raw_items or len(raw_items) > 30:
            raise ValueError("Add at least one product")
        with db() as con:
            settings = {r["key"]: r["value"] for r in con.execute("SELECT key,value FROM settings")}
            subtotal = 0
            items = []
            for raw in raw_items:
                if not isinstance(raw, dict):
                    raise ValueError("Invalid cart item")
                product_id = clean_text(raw.get("id"), "product", 100, True)
                size = clean_text(raw.get("size"), "pack size", 50, True)
                qty = raw.get("qty")
                if not isinstance(qty, int) or isinstance(qty, bool) or qty < 1 or qty > 50:
                    raise ValueError("Invalid quantity")
                row = con.execute("SELECT * FROM products WHERE id=?", (product_id,)).fetchone()
                if not row:
                    raise ValueError("A product is no longer available")
                product = product_dict(row)
                if not product["available"]:
                    raise ValueError(f"{product['name']} is currently unavailable")
                if size not in product["sizes"]:
                    raise ValueError(f"Invalid pack size for {product['name']}")
                price = price_for(product, size)
                if price is None:
                    raise ValueError(f"Price for {product['name']} has not been set")
                subtotal += price * qty
                items.append({"id": product_id, "name": product["name"], "size": size, "qty": qty, "unit_price": price})
            delivery = int(settings["delivery_fee"]) if fulfilment == "delivery" else 0
            total = subtotal + delivery
            order_id = uuid.uuid4().hex
            created = datetime.now(timezone.utc).isoformat()
            con.execute("""INSERT INTO orders(id,customer_name,phone,fulfilment,locality,address,items,subtotal,delivery_fee,total,created_at)
                VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                (order_id, name, phone, fulfilment, locality, address, json.dumps(items, ensure_ascii=False), subtotal, delivery, total, created))
        lines = ["Neelima Pickles — New order request", f"Name: {name}", f"Phone: {phone}", "",
                 "Items:"]
        lines += [f"- {i['name']} | {i['size']} | Qty {i['qty']} | {money(i['unit_price'])} each = {money(i['qty']*i['unit_price'])}" for i in items]
        lines += ["", f"Fulfilment: {'Home delivery' if fulfilment == 'delivery' else 'Customer pickup'}",
                  f"City: {city or 'Bapatla'}", f"Locality: {locality or 'Pickup in Bapatla'}", f"Address: {address or 'Pickup in Bapatla'}",
                  f"Subtotal: {money(subtotal)}", f"Delivery: {money(delivery)}", f"Total: {money(total)}",
                  "", "Please confirm availability and this order. This message is an order request, not a confirmed order."]
        return self.send_json(201, {"order_id": order_id, "whatsapp": settings["whatsapp"], "whatsapp_message": "\n".join(lines), "subtotal": subtotal, "delivery": delivery, "total": total})

    def validate_product(self, body):
        name = clean_text(body.get("name"), "product name", 100, True)
        category = body.get("category")
        if category not in ("vegetarian", "non_vegetarian", "homemade_food"):
            raise ValueError("Choose a valid product category")
        description = clean_text(body.get("description", ""), "description", 500)
        price = body.get("price")
        if price is not None and (not isinstance(price, int) or isinstance(price, bool) or price < 0 or price > 10_000_000):
            raise ValueError("Price must be a non-negative whole number or blank")
        sizes = body.get("sizes")
        if not isinstance(sizes, list) or not sizes or len(sizes) > 20:
            raise ValueError("Provide at least one pack size")
        sizes = [clean_text(x, "pack size", 50, True) for x in sizes]
        raw_pack_prices = body.get("packPrices", {})
        if not isinstance(raw_pack_prices, dict):
            raise ValueError("Per-pack prices must be an object")
        pack_prices = {}
        for size, pack_price in raw_pack_prices.items():
            if size not in sizes or not isinstance(pack_price, int) or isinstance(pack_price, bool) or pack_price < 0 or pack_price > 10_000_000:
                raise ValueError("Each pack price must match a pack size and be a non-negative whole number")
            pack_prices[size] = pack_price
        image = clean_text(body.get("image", ""), "image path", 300)
        if image and not (image.startswith("/uploads/") or image.startswith("https://images.unsplash.com/")):
            raise ValueError("Image must be an uploaded image or approved food photo")
        pid = clean_text(body.get("id") or name.lower().replace(" ", "-"), "product ID", 100)
        available = body.get("available", False)
        if not isinstance(available, bool):
            raise ValueError("Availability must be true or false")
        featured = body.get("featured", False)
        if not isinstance(featured, bool):
            raise ValueError("Featured must be true or false")
        return {"id": pid, "name": name, "category": category, "description": description,
                "price": price, "sizes": json.dumps(sizes), "image": image,
                "available": int(available), "pack_prices": json.dumps(pack_prices),
                "featured": int(featured)}

    def upload_image(self):
        ctype = self.headers.get("Content-Type", "")
        match = re.search(r"boundary=([^;]+)", ctype)
        if not match:
            raise ValueError("Upload must be multipart form data")
        length = int(self.headers.get("Content-Length", "0"))
        if length < 1 or length > 5_500_000:
            raise ValueError("Image must be smaller than 5 MB")
        raw = self.rfile.read(length)
        boundary = match.group(1).strip('"').encode()
        parts = raw.split(b"--" + boundary)
        for part in parts:
            if b'name="image"' not in part:
                continue
            head, sep, data = part.partition(b"\r\n\r\n")
            if not sep:
                continue
            data = data.rsplit(b"\r\n", 1)[0]
            mime_match = re.search(rb"Content-Type:\s*(image/(?:jpeg|png|webp))", head, re.I)
            if not mime_match or len(data) > 5_000_000:
                raise ValueError("Upload a JPEG, PNG, or WebP image smaller than 5 MB")
            mime = mime_match.group(1).decode().lower()
            ext = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}[mime]
            if (mime == "image/jpeg" and not data.startswith(b"\xff\xd8\xff")) or (mime == "image/png" and not data.startswith(b"\x89PNG\r\n\x1a\n")) or (mime == "image/webp" and not (data.startswith(b"RIFF") and data[8:12] == b"WEBP")):
                raise ValueError("Image contents do not match the file type")
            filename = secrets.token_hex(16) + ext
            (UPLOAD_DIR / filename).write_bytes(data)
            return self.send_json(201, {"image": "/uploads/" + filename})
        raise ValueError("Image field is required")

    def do_PUT(self):
        path = urlparse(self.path).path
        try:
            self.require_admin()
            if path == "/api/admin/settings":
                body = self.read_json()
                fee = body.get("delivery_fee")
                if isinstance(fee, str) and re.fullmatch(r"\d{1,6}", fee):
                    fee = int(fee)
                if not isinstance(fee, int) or isinstance(fee, bool) or fee < 0 or fee > 100_000:
                    raise ValueError("Delivery charge must be a non-negative whole number")
                estimate = clean_text(body.get("delivery_estimate"), "delivery estimate", 60, True)
                whatsapp = re.sub(r"\D", "", clean_text(body.get("whatsapp"), "WhatsApp number", 20, True))
                if len(whatsapp) < 8 or len(whatsapp) > 15:
                    raise ValueError("Enter a valid WhatsApp number with country code")
                editable = {
                    "hero_title_en": clean_text(body.get("hero_title_en", ""), "English hero title", 140),
                    "hero_title_te": clean_text(body.get("hero_title_te", ""), "Telugu hero title", 140),
                    "hero_subtitle_en": clean_text(body.get("hero_subtitle_en", ""), "English hero subtitle", 300),
                    "hero_subtitle_te": clean_text(body.get("hero_subtitle_te", ""), "Telugu hero subtitle", 300),
                }
                for key in ("instagram_url", "facebook_url"):
                    value = clean_text(body.get(key, ""), key, 300)
                    if value and (not value.startswith("https://") or not urlparse(value).netloc):
                        raise ValueError(f"{key} must be a secure https URL")
                    editable[key] = value
                with db() as con:
                    values = {"delivery_fee": str(fee), "delivery_estimate": estimate, "whatsapp": whatsapp, **editable}
                    for key, value in values.items():
                        con.execute("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))
                return self.send_json(200, {"ok": True})
            if path.startswith("/api/admin/products/"):
                pid = unquote(path.rsplit("/", 1)[-1])
                body = self.read_json()
                product = self.validate_product(body)
                product["id"] = pid
                with db() as con:
                    cur = con.execute("""UPDATE products SET name=:name,category=:category,description=:description,
                        price=:price,sizes=:sizes,image=:image,available=:available,
                        pack_prices=:pack_prices,featured=:featured WHERE id=:id""", product)
                    if not cur.rowcount:
                        return self.send_json(404, {"error": "Product not found"})
                return self.send_json(200, {"ok": True})
            if path.startswith("/api/admin/orders/"):
                order_id = unquote(path.rsplit("/", 1)[-1])
                status = self.read_json().get("status")
                if status not in ("pending", "confirmed", "preparing", "completed", "cancelled"):
                    raise ValueError("Invalid order status")
                with db() as con:
                    cur = con.execute("UPDATE orders SET status=? WHERE id=?", (status, order_id))
                    if not cur.rowcount:
                        return self.send_json(404, {"error": "Order not found"})
                return self.send_json(200, {"ok": True})
        except PermissionError as e:
            return self.send_json(401, {"error": str(e)})
        except ValueError as e:
            return self.send_json(400, {"error": str(e)})
        except Exception as e:
            print(f"Request failed: {e}")
            return self.send_json(500, {"error": "The request could not be completed"})
        return self.send_json(404, {"error": "Not found"})

    def do_DELETE(self):
        path = urlparse(self.path).path
        try:
            self.require_admin()
            if path.startswith("/api/admin/products/"):
                pid = unquote(path.rsplit("/", 1)[-1])
                with db() as con:
                    if pid == COMBO[0]:
                        return self.send_json(400, {"error": "The featured combo cannot be deleted"})
                    cur = con.execute("DELETE FROM products WHERE id=?", (pid,))
                    if not cur.rowcount:
                        return self.send_json(404, {"error": "Product not found"})
                return self.send_json(200, {"ok": True})
        except PermissionError as e:
            return self.send_json(401, {"error": str(e)})
        except Exception as e:
            print(f"Request failed: {e}")
            return self.send_json(500, {"error": "The request could not be completed"})
        return self.send_json(404, {"error": "Not found"})


def money(value):
    return "₹" + f"{int(value):,}"


if __name__ == "__main__":
    init_db()
    if not ADMIN_PASSWORD:
        print("WARNING: Set MANA_ADMIN_PASSWORD before enabling owner administration.")
    print(f"Neelima Pickles listening on http://{HOST}:{PORT}")
    ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()

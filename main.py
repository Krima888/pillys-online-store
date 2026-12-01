
import os
import re
import json
import hmac
import html
import sqlite3
import secrets
from functools import wraps
from urllib.parse import quote

from flask import (
    Flask, render_template, render_template_string, request,
    redirect, url_for, session, flash, abort
)
from werkzeug.utils import secure_filename
from markupsafe import Markup

app = Flask(__name__, template_folder="templates", static_folder="static")

app.secret_key = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=True,
    MAX_CONTENT_LENGTH=8 * 1024 * 1024
)

STORE_NAME = "PILLY'S ONLINE STORE"
WHATSAPP_NUMBER = re.sub(
    r"\D", "", os.environ.get("WHATSAPP_NUMBER", "254721857000")
)
MPESA_NUMBER = "0721857000"
ADMIN_USERNAME = os.environ.get("ADMIN_USERNAME", "admin")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "")
ADMIN_PASSWORD_HASH = os.environ.get("ADMIN_PASSWORD_HASH", "")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "pillys_store.db")


# --------------------------------------------------
# DATABASE
# --------------------------------------------------

def get_db():
    conn = sqlite3.connect(DB_PATH, timeout=20)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()

    conn.execute("""
        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            description TEXT DEFAULT '',
            price REAL NOT NULL DEFAULT 0,
            category TEXT NOT NULL DEFAULT 'Men',
            sizes TEXT DEFAULT '',
            colours TEXT DEFAULT '',
            image_url TEXT DEFAULT '',
            in_stock INTEGER NOT NULL DEFAULT 1,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            customer_name TEXT NOT NULL,
            phone TEXT NOT NULL,
            address TEXT DEFAULT '',
            items TEXT NOT NULL,
            total REAL NOT NULL DEFAULT 0,
            status TEXT NOT NULL DEFAULT 'Pending',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)

    conn.commit()
    conn.close()


init_db()


# --------------------------------------------------
# OPTIONAL CLOUDINARY IMAGE HOSTING
# --------------------------------------------------

def upload_product_image(file):
    if not file or not file.filename:
        return None

    cloud_name = os.environ.get("CLOUDINARY_CLOUD_NAME")
    api_key = os.environ.get("CLOUDINARY_API_KEY")
    api_secret = os.environ.get("CLOUDINARY_API_SECRET")

    if not all([cloud_name, api_key, api_secret]):
        return None

    try:
        import cloudinary
        import cloudinary.uploader

        cloudinary.config(
            cloud_name=cloud_name,
            api_key=api_key,
            api_secret=api_secret,
            secure=True
        )

        result = cloudinary.uploader.upload(
            file,
            folder="pillys-online-store",
            resource_type="image"
        )

        return result.get("secure_url")

    except Exception:
        app.logger.exception("Cloudinary image upload failed")
        return None


# --------------------------------------------------
# HELPERS
# --------------------------------------------------

def money(value):
    return f"KSh {float(value):,.0f}"


def esc(value):
    return html.escape(str(value or ""), quote=True)


def whatsapp_link(message="Hello, I would like to enquire about your products."):
    return f"https://wa.me/{WHATSAPP_NUMBER}?text={quote(message)}"


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("admin"):
            return redirect(url_for("admin_login"))
        return view(*args, **kwargs)

    return wrapped


def get_product(product_id):
    conn = get_db()

    product = conn.execute(
        "SELECT * FROM products WHERE id = ?",
        (product_id,)
    ).fetchone()

    conn.close()
    return product


def get_cart():
    cart = session.get("cart", [])

    if not isinstance(cart, list):
        return []

    return cart


def cart_details():
    cart = get_cart()

    products = []
    total = 0
    cleaned = []

    conn = get_db()

    for item in cart:
        try:
            product_id = int(item.get("product_id"))
            quantity = max(
                1,
                min(20, int(item.get("quantity", 1)))
            )

        except (TypeError, ValueError, AttributeError):
            continue

        product = conn.execute(
            "SELECT * FROM products WHERE id = ? AND in_stock = 1",
            (product_id,)
        ).fetchone()

        if not product:
            continue

        subtotal = float(product["price"]) * quantity
        total += subtotal

        products.append({
            "product": product,
            "quantity": quantity,
            "size": item.get("size", ""),
            "colour": item.get("colour", ""),
            "subtotal": subtotal
        })

        cleaned.append({
            "product_id": product_id,
            "quantity": quantity,
            "size": item.get("size", ""),
            "colour": item.get("colour", "")
        })

    conn.close()

    session["cart"] = cleaned

    return products, total


def cart_count():
    count = 0

    for item in get_cart():
        if isinstance(item, dict):
            try:
                count += max(0, int(item.get("quantity", 1)))
            except (TypeError, ValueError):
                pass

    return count


# --------------------------------------------------
# SHARED NAVIGATION LAYOUT
# --------------------------------------------------

def page(title, content):

    template = """
    <!DOCTYPE html>
    <html lang="en">

    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1">

        <meta name="theme-color" content="#09090d">
        <meta name="description"
              content="PILLY'S ONLINE STORE — stylish footwear for men and ladies.">

        <title>{{ title }} | PILLY'S ONLINE STORE</title>

        <link rel="preconnect" href="https://fonts.googleapis.com">
        <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>

        <link href="https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700;800&family=Outfit:wght@400;500;600;700;800;900&display=swap"
              rel="stylesheet">

        <link rel="stylesheet"
              href="{{ url_for('static', filename='style.css') }}">

        <style>
            .inner-page {
                max-width: 1200px;
                margin: auto;
                padding: 45px 4%;
                min-height: 65vh;
            }

            .inner-page h1 {
                font-size: clamp(30px, 5vw, 48px);
                margin-bottom: 12px;
            }

            .inner-page h2 {
                margin: 25px 0 15px;
            }

            .inner-page p {
                color: #c4c4d0;
            }

            .inner-page input,
            .inner-page textarea,
            .inner-page select {
                width: 100%;
                padding: 13px;
                margin: 7px 0 16px;
                background: #171720;
                color: #fff;
                border: 1px solid #393943;
                border-radius: 9px;
            }

            .inner-page label {
                display: block;
                color: #fff;
                font-size: 14px;
                font-weight: 800;
            }

            .inner-page table {
                width: 100%;
                border-collapse: collapse;
                margin: 20px 0;
            }

            .inner-page th,
            .inner-page td {
                padding: 12px;
                text-align: left;
                border-bottom: 1px solid #333;
            }

            .inner-page th {
                color: #ff895c;
            }

            .inner-page .panel {
                background: #111117;
                border: 1px solid #333;
                border-radius: 14px;
                padding: 22px;
                margin: 18px 0;
            }

            .inner-page .product-grid {
                margin-top: 25px;
            }

            .inner-page .product-image img {
                width: 100%;
                height: 220px;
                object-fit: cover;
            }

            .inner-page .admin-actions {
                display: flex;
                gap: 10px;
                flex-wrap: wrap;
            }

            .inner-page .muted {
                font-size: 13px;
                color: #aaa;
            }

            .inner-page .notice {
                padding: 13px;
                background: #211b2c;
                border: 1px solid #8b5cf6;
                border-radius: 9px;
                margin: 15px 0;
            }

            .inner-page .danger {
                background: #481d24;
                color: #fff;
            }

            .inner-page .success {
                background: #173c2b;
                color: #fff;
            }

            .inner-page .two-col {
                display: grid;
                grid-template-columns: 1fr 1fr;
                gap: 20px;
            }

            @media(max-width: 650px) {
                .inner-page .two-col {
                    grid-template-columns: 1fr;
                }

                .inner-page table {
                    font-size: 12px;
                }
            }
        </style>
    </head>

    <body data-theme="original">

        <div class="topline">
            PILLY'S ONLINE STORE
            <span>✦</span>
            STYLE THAT MOVES WITH YOU
        </div>

        <!-- SHARED HEADER -->

        <header class="site-header">

            <div class="container nav-wrap">

                <a class="brand" href="{{ url_for('home') }}">
                    PILLY'S <span>ONLINE STORE</span>
                </a>

                <nav class="nav-links" id="mainNav"
                     aria-label="Main navigation">

                    <a class="nav-item
                        {% if request.endpoint == 'home' %}active{% endif %}"
                       href="{{ url_for('home') }}">
                        Home
                    </a>

                    <a class="nav-item
                        {% if request.endpoint == 'shop' and request.args.get('category') == 'Ladies' %}active{% endif %}"
                       href="{{ url_for('shop', category='Ladies') }}">
                        Ladies
                    </a>

                    <a class="nav-item
                        {% if request.endpoint == 'shop' and request.args.get('category') == 'Men' %}active{% endif %}"
                       href="{{ url_for('shop', category='Men') }}">
                        Men's Wear
                    </a>

                    <a class="nav-item nav-bag
                        {% if request.endpoint in ['cart', 'checkout'] %}active{% endif %}"
                       href="{{ url_for('cart') }}">
                        Shopping Bag
                        <span class="bag-count">{{ cart_count }}</span>
                    </a>

                    <button class="theme-trigger"
                            id="themeOpen"
                            type="button">
                        <span class="nav-icon">✦</span>
                        <span>Themes</span>
                    </button>

                    <a class="nav-item nav-admin
                        {% if request.endpoint and request.endpoint.startswith('admin') %}active{% endif %}"
                       href="{{ url_for('admin_login') }}">
                        Admin
                    </a>

                </nav>

                <button class="menu-toggle"
                        id="menuToggle"
                        type="button"
                        aria-label="Open navigation"
                        aria-expanded="false"
                        aria-controls="mainNav">

                    <span></span>
                    <span></span>
                    <span></span>

                </button>

            </div>
        </header>


        <!-- THEME STUDIO -->

        <aside class="theme-panel"
               id="themePanel"
               aria-label="Theme studio">

            <div class="theme-head">

                <h3>✦ THEME STUDIO</h3>

                <button class="theme-close"
                        id="themeClose"
                        type="button"
                        aria-label="Close themes">
                    ✕
                </button>

            </div>

            <p class="theme-subtitle">
                Choose the atmosphere that expresses your style.
            </p>

            <div class="theme-options">

                <button class="theme-choice"
                        data-theme-choice="original"
                        type="button">
                    <span class="theme-dots">
                        <i style="background:#ff6b35"></i>
                        <i style="background:#a855f7"></i>
                        <i style="background:#09090d"></i>
                    </span>
                    <strong>Original Pilly's</strong>
                    <small>Luxury black</small>
                </button>

                <button class="theme-choice"
                        data-theme-choice="aurora"
                        type="button">
                    <span class="theme-dots">
                        <i style="background:#35e0a1"></i>
                        <i style="background:#16b8c5"></i>
                        <i style="background:#061311"></i>
                    </span>
                    <strong>Aurora Glow</strong>
                    <small>Emerald future</small>
                </button>

                <button class="theme-choice"
                        data-theme-choice="cyber"
                        type="button">
                    <span class="theme-dots">
                        <i style="background:#c45cff"></i>
                        <i style="background:#ff4fa3"></i>
                        <i style="background:#100718"></i>
                    </span>
                    <strong>Cyber Purple</strong>
                    <small>Neon universe</small>
                </button>

                <button class="theme-choice"
                        data-theme-choice="arctic"
                        type="button">
                    <span class="theme-dots">
                        <i style="background:#55c9ff"></i>
                        <i style="background:#8b9bff"></i>
                        <i style="background:#071421"></i>
                    </span>
                    <strong>Arctic Future</strong>
                    <small>Ice and midnight</small>
                </button>

                <button class="theme-choice"
                        data-theme-choice="royal"
                        type="button">
                    <span class="theme-dots">
                        <i style="background:#e6b84d"></i>
                        <i style="background:#f07c43"></i>
                        <i style="background:#15110a"></i>
                    </span>
                    <strong>Royal Gold</strong>
                    <small>Premium elegance</small>
                </button>

                <button class="theme-choice"
                        data-theme-choice="rose"
                        type="button">
                    <span class="theme-dots">
                        <i style="background:#ff6fae"></i>
                        <i style="background:#b28aff"></i>
                        <i style="background:#180b16"></i>
                    </span>
                    <strong>Cosmic Rose</strong>
                    <small>Artistic dream</small>
                </button>

            </div>
        </aside>


        <!-- PAGE CONTENT -->

        <main class="inner-page">

            {% with messages = get_flashed_messages() %}

                {% if messages %}

                    {% for message in messages %}
                        <div class="notice">{{ message }}</div>
                    {% endfor %}

                {% endif %}

            {% endwith %}

            {{ content }}

        </main>


        <!-- SHARED FOOTER -->

        <footer class="site-footer">

            <div class="container footer-inner">

                <div>
                    <a class="brand" href="{{ url_for('home') }}">
                        PILLY'S <span>ONLINE STORE</span>
                    </a>

                    <p>
                        Good style starts with the right pair.
                        Make every step count.
                    </p>
                </div>

                <div class="footer-links">

                    <h3>EXPLORE</h3>

                    <a href="{{ url_for('home') }}">Home</a>

                    <a href="{{ url_for('shop', category='Ladies') }}">
                        Ladies
                    </a>

                    <a href="{{ url_for('shop', category='Men') }}">
                        Men's Wear
                    </a>

                </div>

                <div class="footer-links">

                    <h3>YOUR SHOPPING</h3>

                    <a href="{{ url_for('cart') }}">
                        Shopping Bag ({{ cart_count }})
                    </a>

                    <a href="{{ url_for('shop') }}">
                        Browse Products
                    </a>

                    <a href="{{ url_for('admin_login') }}">
                        Admin
                    </a>

                </div>

                <div class="footer-links">

                    <h3>CONTACT & PAYMENT</h3>

                    <a href="{{ whatsapp_url }}"
                       target="_blank"
                       rel="noopener">
                        WhatsApp Support
                    </a>

                    <p>
                        M-PESA Send Money<br>
                        <strong>0721 857 000</strong>
                    </p>

                </div>

            </div>

            <div class="footer-bottom">

                <small>
                    © 2026 PILLY'S ONLINE STORE. All rights reserved.
                </small>

                <small>STYLE THAT MOVES WITH YOU.</small>

            </div>

        </footer>


        <!-- SHARED NAVIGATION AND THEME JAVASCRIPT -->

        <script>
        (function () {

            const body = document.body;

            const nav = document.getElementById('mainNav');
            const menu = document.getElementById('menuToggle');

            const panel = document.getElementById('themePanel');
            const open = document.getElementById('themeOpen');
            const close = document.getElementById('themeClose');

            const choices =
                document.querySelectorAll('[data-theme-choice]');

            const allowed = [
                'original',
                'aurora',
                'cyber',
                'arctic',
                'royal',
                'rose'
            ];

            const colors = {
                original: '#09090d',
                aurora: '#061311',
                cyber: '#100718',
                arctic: '#071421',
                royal: '#15110a',
                rose: '#180b16'
            };


            function setTheme(theme) {

                if (!allowed.includes(theme)) {
                    theme = 'original';
                }

                body.setAttribute('data-theme', theme);

                try {
                    localStorage.setItem(
                        'pillys-store-theme',
                        theme
                    );
                } catch (error) {}


                choices.forEach(function (choice) {

                    const active =
                        choice.dataset.themeChoice === theme;

                    choice.classList.toggle('active', active);

                    choice.setAttribute(
                        'aria-pressed',
                        active ? 'true' : 'false'
                    );

                });


                const meta =
                    document.querySelector('meta[name="theme-color"]');

                if (meta) {
                    meta.setAttribute('content', colors[theme]);
                }

            }


            let saved = 'original';

            try {
                saved =
                    localStorage.getItem('pillys-store-theme') || 'original';
            } catch (error) {}

            setTheme(saved);


            function closeMenu() {

                nav.classList.remove('show');

                menu.setAttribute(
                    'aria-expanded',
                    'false'
                );

                menu.setAttribute(
                    'aria-label',
                    'Open navigation'
                );

            }


            menu.addEventListener('click', function () {

                const expanded =
                    nav.classList.toggle('show');

                menu.setAttribute(
                    'aria-expanded',
                    expanded ? 'true' : 'false'
                );

                menu.setAttribute(
                    'aria-label',
                    expanded ? 'Close navigation' : 'Open navigation'
                );

                if (expanded) {
                    panel.classList.remove('open');
                }

            });


            nav.querySelectorAll('a').forEach(function (link) {

                link.addEventListener('click', closeMenu);

            });


            open.addEventListener('click', function () {

                panel.classList.toggle('open');
                closeMenu();

            });


            close.addEventListener('click', function () {

                panel.classList.remove('open');

            });


            choices.forEach(function (choice) {

                choice.addEventListener('click', function () {

                    setTheme(choice.dataset.themeChoice);

                });

            });


            document.addEventListener('click', function (event) {

                if (
                    !panel.contains(event.target) &&
                    !open.contains(event.target)
                ) {
                    panel.classList.remove('open');
                }

                if (
                    !nav.contains(event.target) &&
                    !menu.contains(event.target)
                ) {
                    closeMenu();
                }

            });


            document.addEventListener('keydown', function (event) {

                if (event.key === 'Escape') {

                    closeMenu();
                    panel.classList.remove('open');

                }

            });

        })();
        </script>

    </body>
    </html>
    """

    return render_template_string(
        template,
        title=title,
        content=Markup(content),
        cart_count=cart_count(),
        whatsapp_url=whatsapp_link()
    )


# --------------------------------------------------
# HOME PAGE
# --------------------------------------------------

@app.route("/")
def home():

    conn = get_db()

    products = conn.execute(
        "SELECT * FROM products WHERE in_stock = 1 ORDER BY id DESC LIMIT 6"
    ).fetchall()

    conn.close()

    return render_template(
        "index.html",
        products=products,
        whatsapp_url=whatsapp_link(),
        cart_count=cart_count()
    )


# --------------------------------------------------
# SHOP
# --------------------------------------------------

@app.route("/shop")
def shop():

    category = request.args.get("category", "").strip()
    search = request.args.get("q", "").strip()

    conn = get_db()

    sql = "SELECT * FROM products WHERE in_stock = 1"
    params = []

    if category in ("Men", "Ladies"):
        sql += " AND category = ?"
        params.append(category)

    if search:
        sql += " AND (name LIKE ? OR description LIKE ?)"
        params.extend([
            f"%{search}%",
            f"%{search}%"
        ])

    sql += " ORDER BY id DESC"

    products = conn.execute(sql, params).fetchall()

    conn.close()

    cards = ""

    for p in products:

        cards += f"""
        <article class="product-card">

            <a class="product-image"
               href="{url_for('product_detail', product_id=p['id'])}">

                <img
                    src="{esc(p['image_url'] or 'https://images.unsplash.com/photo-1542291026-7eec264c27ff?w=700')}"
                    alt="{esc(p['name'])}"
                >

                <span class="product-tag">
                    {esc(p['category'])}
                </span>

            </a>

            <div class="product-copy">

                <p class="product-category">
                    {esc(p['category'])} COLLECTION
                </p>

                <h3>
                    <a href="{url_for('product_detail', product_id=p['id'])}">
                        {esc(p['name'])}
                    </a>
                </h3>

                <div class="product-bottom">

                    <strong>{money(p['price'])}</strong>

                    <a class="text-link"
                       href="{url_for('product_detail', product_id=p['id'])}">
                        View ↗
                    </a>

                </div>

            </div>

        </article>
        """


    if not products:

        cards = """
        <div class="empty-state">
            <h2>No products found yet.</h2>
            <p>Check back soon or contact us on WhatsApp.</p>
        </div>
        """


    content = f"""
    <p class="eyebrow">THE COLLECTION</p>

    <h1>{esc(category or "Shop all products")}<em>.</em></h1>

    <p>Discover your next favourite pair.</p>

    <form method="get"
          action="{url_for('shop')}"
          style="max-width:550px;margin-top:25px">

        <input
            name="q"
            placeholder="Search products..."
            value="{esc(search)}"
        >

        <button class="btn btn-orange" type="submit">
            Search products
        </button>

    </form>

    <div class="product-grid">
        {cards}
    </div>
    """

    return page("Shop", content)


# --------------------------------------------------
# PRODUCT DETAILS
# --------------------------------------------------

@app.route("/product/<int:product_id>")
def product_detail(product_id):

    product = get_product(product_id)

    if not product or not product["in_stock"]:
        abort(404)

    sizes = [
        x.strip()
        for x in (product["sizes"] or "").split(",")
        if x.strip()
    ]

    colours = [
        x.strip()
        for x in (product["colours"] or "").split(",")
        if x.strip()
    ]

    size_options = "".join(
        f'<option value="{esc(x)}">{esc(x)}</option>'
        for x in sizes
    ) or '<option value="">Standard</option>'

    colour_options = "".join(
        f'<option value="{esc(x)}">{esc(x)}</option>'
        for x in colours
    ) or '<option value="">Standard</option>'

    image_url = (product["image_url"] or "").strip()

    product_url = url_for(
        "product_detail",
        product_id=product_id,
        _external=True
    )

    inquiry_message = (
        f"Hello PILLY'S ONLINE STORE! I would like to enquire about this exact product:\n\n"
        f"Product: {product['name']}\n"
        f"Category: {product['category']}\n"
        f"Price: {money(product['price'])}\n"
        f"Product page: {product_url}\n"
        f"Product image: {image_url if image_url else 'No product image link available'}\n\n"
        "Please confirm availability and help me with this item."
    )

    inquiry_wa_url = whatsapp_link(inquiry_message)

    content = f"""
    <div class="two-col product-detail-layout">

        <div>

            <img
                src="{esc(image_url or 'https://images.unsplash.com/photo-1542291026-7eec264c27ff?w=900')}"
                alt="{esc(product['name'])}"
                style="width:100%;max-height:540px;object-fit:cover;border-radius:10px"
            >

        </div>

        <div>

            <p class="eyebrow">
                {esc(product['category'])} COLLECTION
            </p>

            <h1>{esc(product['name'])}</h1>

            <h2 style="color:#ff895c">
                {money(product['price'])}
            </h2>

            <p>{esc(product['description'])}</p>

            <form
                method="post"
                action="{url_for('add_to_cart', product_id=product_id)}"
                class="panel"
            >

                <label>Size</label>
                <select name="size">{size_options}</select>

                <label>Colour</label>
                <select name="colour">{colour_options}</select>

                <label>Quantity</label>
                <input type="number" name="quantity"
                       min="1" max="20" value="1">

                <button class="btn btn-orange btn-full" type="submit">
                    ADD TO SHOPPING BAG
                </button>

            </form>

            <div class="panel" style="margin-top:15px">

                <h3 style="margin:0 0 8px">
                    Want to ask about this exact item?
                </h3>

                <p class="muted" style="margin-bottom:14px">
                    We'll include the product name, price, page and photo link
                    in your WhatsApp inquiry.
                </p>

                <button
                    class="btn btn-whatsapp btn-full"
                    type="button"
                    id="productWhatsAppShare"
                    data-message="{esc(inquiry_message)}"
                    data-image="{esc(image_url)}"
                    data-fallback="{esc(inquiry_wa_url)}"
                >
                    INQUIRE ABOUT THIS PRODUCT ON WHATSAPP
                </button>

                <p class="muted" style="margin-top:10px">
                    On supported phones, you can attach the actual product
                    photo from the share menu. Otherwise, the message includes
                    its image link.
                </p>

            </div>

        </div>

    </div>

    <script>
    (function () {

        const button =
            document.getElementById('productWhatsAppShare');

        if (!button) return;

        button.addEventListener('click', async function () {

            const message = button.dataset.message;
            const imageUrl = button.dataset.image;
            const fallbackUrl = button.dataset.fallback;

            const originalText = button.textContent;

            button.disabled = true;
            button.textContent = 'PREPARING YOUR INQUIRY...';

            try {

                if (
                    navigator.share &&
                    imageUrl &&
                    navigator.canShare
                ) {

                    const response = await fetch(
                        imageUrl,
                        {mode: 'cors'}
                    );

                    if (!response.ok) {
                        throw new Error('Image could not be fetched');
                    }

                    const blob = await response.blob();

                    const extension =
                        (blob.type.split('/')[1] || 'jpg')
                        .replace('jpeg', 'jpg');

                    const photo = new File(
                        [blob],
                        'pillys-product.' + extension,
                        {type: blob.type || 'image/jpeg'}
                    );

                    const shareData = {
                        title: "PILLY'S ONLINE STORE product inquiry",
                        text: message,
                        files: [photo]
                    };

                    if (navigator.canShare({files: [photo]})) {

                        await navigator.share(shareData);
                        return;

                    }

                }


                if (navigator.share) {

                    await navigator.share({
                        title: "PILLY'S ONLINE STORE product inquiry",
                        text: message
                    });

                } else {

                    window.open(
                        fallbackUrl,
                        '_blank',
                        'noopener'
                    );

                }

            } catch (error) {

                if (error && error.name === 'AbortError') {
                    return;
                }

                window.open(
                    fallbackUrl,
                    '_blank',
                    'noopener'
                );

            } finally {

                button.disabled = false;
                button.textContent = originalText;

            }

        });

    })();
    </script>
    """

    return page(product["name"], content)


# --------------------------------------------------
# SHOPPING BAG
# --------------------------------------------------

@app.route("/add-to-cart/<int:product_id>", methods=["POST"])
def add_to_cart(product_id):

    product = get_product(product_id)

    if not product or not product["in_stock"]:
        flash("That product is currently unavailable.")
        return redirect(url_for("shop"))

    try:
        quantity = max(
            1,
            min(20, int(request.form.get("quantity", 1)))
        )

    except ValueError:
        quantity = 1

    size = (request.form.get("size") or "").strip()
    colour = (request.form.get("colour") or "").strip()

    cart = get_cart()
    found = False

    for item in cart:

        if (
            int(item.get("product_id", 0)) == product_id
            and item.get("size", "") == size
            and item.get("colour", "") == colour
        ):

            item["quantity"] = min(
                20,
                int(item.get("quantity", 1)) + quantity
            )

            found = True
            break

    if not found:

        cart.append({
            "product_id": product_id,
            "quantity": quantity,
            "size": size,
            "colour": colour
        })

    session["cart"] = cart

    flash("Product added to your shopping bag.")

    return redirect(url_for("cart"))


@app.route("/cart")
def cart():

    items, total = cart_details()

    rows = ""

    for item in items:

        p = item["product"]

        rows += f"""
        <tr>

            <td>
                {esc(p['name'])}<br>
                <span class="muted">
                    Size: {esc(item['size'])} |
                    Colour: {esc(item['colour'])}
                </span>
            </td>

            <td>{item['quantity']}</td>

            <td>{money(item['subtotal'])}</td>

            <td>

                <form method="post"
                      action="{url_for('remove_from_cart', product_id=p['id'])}">

                    <input type="hidden"
                           name="size"
                           value="{esc(item['size'])}">

                    <input type="hidden"
                           name="colour"
                           value="{esc(item['colour'])}">

                    <button class="btn btn-dark" type="submit">
                        Remove
                    </button>

                </form>

            </td>

        </tr>
        """


    if not rows:

        rows = """
        <tr>
            <td colspan="4">
                Your shopping bag is empty.
            </td>
        </tr>
        """


    checkout_button = (
        f'<a class="btn btn-orange" href="{url_for("checkout")}">PROCEED TO CHECKOUT</a>'
        if items else
        f'<a class="btn btn-orange" href="{url_for("shop")}">EXPLORE PRODUCTS</a>'
    )


    content = f"""
    <p class="eyebrow">YOUR SELECTION</p>

    <h1>Shopping bag<em>.</em></h1>

    <div class="panel">

        <table>

            <thead>
                <tr>
                    <th>Product</th>
                    <th>Qty</th>
                    <th>Subtotal</th>
                    <th></th>
                </tr>
            </thead>

            <tbody>
                {rows}
            </tbody>

        </table>

        <h2>Total: {money(total)}</h2>

        {checkout_button}

    </div>
    """

    return page("Shopping Bag", content)


@app.route("/remove-from-cart/<int:product_id>", methods=["POST"])
def remove_from_cart(product_id):

    size = request.form.get("size", "")
    colour = request.form.get("colour", "")

    cart = [
        item for item in get_cart()
        if not (
            int(item.get("product_id", 0)) == product_id
            and item.get("size", "") == size
            and item.get("colour", "") == colour
        )
    ]

    session["cart"] = cart

    flash("Product removed from your shopping bag.")

    return redirect(url_for("cart"))


# --------------------------------------------------
# CHECKOUT AND WHATSAPP ORDER
# --------------------------------------------------

@app.route("/checkout", methods=["GET", "POST"])
def checkout():

    items, total = cart_details()

    if not items:
        flash("Your shopping bag is empty.")
        return redirect(url_for("shop"))

    if request.method == "POST":

        name = (request.form.get("name") or "").strip()
        phone = (request.form.get("phone") or "").strip()
        address = (request.form.get("address") or "").strip()

        if not name or not phone:
            flash("Please enter your name and phone number.")
            return redirect(url_for("checkout"))

        order_items = []
        message_lines = []

        for item in items:

            p = item["product"]

            product_url = url_for(
                "product_detail",
                product_id=p["id"],
                _external=True
            )

            image_url = (p["image_url"] or "").strip()

            order_items.append({
                "product_id": p["id"],
                "name": p["name"],
                "category": p["category"],
                "quantity": item["quantity"],
                "size": item["size"],
                "colour": item["colour"],
                "price": float(p["price"]),
                "subtotal": item["subtotal"],
                "product_url": product_url,
                "image_url": image_url
            })

            message_lines.append(
                f"PRODUCT: {p['name']} | Category: {p['category']} | "
                f"Qty: {item['quantity']} | Size: {item['size'] or 'Not selected'} | "
                f"Colour: {item['colour'] or 'Not selected'} | "
                f"Unit price: {money(p['price'])} | Subtotal: {money(item['subtotal'])}\n"
                f"Product page: {product_url}\n"
                f"Product photo: {image_url if image_url else 'No image link available'}"
            )


        conn = get_db()

        cursor = conn.execute("""
            INSERT INTO orders
            (customer_name, phone, address, items, total, status)
            VALUES (?, ?, ?, ?, ?, 'Pending')
        """, (
            name,
            phone,
            address,
            json.dumps(order_items),
            total
        ))

        order_id = cursor.lastrowid

        conn.commit()
        conn.close()

        session["cart"] = []

        products_text = "\n\n".join(message_lines)

        message = (
            f"NEW CUSTOMER ORDER - PILLY'S ONLINE STORE\n"
            f"Order number: #{order_id}\n"
            f"Customer name: {name}\n"
            f"Customer phone: {phone}\n"
            f"Delivery location: {address or 'To be confirmed'}\n\n"
            f"ORDERED PRODUCTS:\n{products_text}\n\n"
            f"ORDER TOTAL: {money(total)}\n"
            f"Payment method: M-PESA Send Money to {MPESA_NUMBER}\n"
            "Please confirm this order and advise on delivery arrangements."
        )

        return redirect(whatsapp_link(message))


    content = f"""
    <p class="eyebrow">ALMOST THERE</p>

    <h1>Complete your order<em>.</em></h1>

    <div class="panel">

        <h2>Order summary</h2>

        <p>{len(items)} product line(s)</p>

        <h2>{money(total)}</h2>

        <p class="muted">
            Payment: M-PESA Send Money to
            <strong>0721 857 000</strong>.
        </p>

        <p class="muted">
            Payment is confirmed directly with the seller.
            Delivery arrangements and fees will also be discussed
            with the seller.
        </p>

    </div>

    <form method="post" class="panel">

        <label>Full name</label>
        <input name="name" required maxlength="100"
               placeholder="Your full name">

        <label>Phone number</label>
        <input name="phone" required maxlength="30"
               placeholder="07XXXXXXXX">

        <label>Delivery location / address</label>
        <textarea name="address" rows="3"
                  placeholder="Where should we deliver?"></textarea>

        <button class="btn btn-orange btn-full" type="submit">
            SUBMIT ORDER & CONTINUE TO WHATSAPP
        </button>

    </form>
    """

    return page("Checkout", content)


# --------------------------------------------------
# ADMIN LOGIN
# --------------------------------------------------

@app.route("/admin", methods=["GET", "POST"])
def admin_login():

    if session.get("admin"):
        return redirect(url_for("admin_dashboard"))

    error = ""

    if request.method == "POST":

        username = request.form.get("username", "")
        password = request.form.get("password", "")

        username_ok = hmac.compare_digest(
            username.encode(),
            ADMIN_USERNAME.encode()
        )

        password_ok = False

        if ADMIN_PASSWORD_HASH:

            from werkzeug.security import check_password_hash

            try:
                password_ok = check_password_hash(
                    ADMIN_PASSWORD_HASH,
                    password
                )

            except ValueError:
                password_ok = False

        elif ADMIN_PASSWORD:

            password_ok = hmac.compare_digest(
                password.encode(),
                ADMIN_PASSWORD.encode()
            )


        if username_ok and password_ok:

            session.clear()
            session["admin"] = True
            session.permanent = True

            return redirect(url_for("admin_dashboard"))

        error = "Incorrect username or password."


    content = f"""
    <div style="max-width:480px;margin:auto">

        <p class="eyebrow">RESTRICTED ACCESS</p>

        <h1>Administrator login<em>.</em></h1>

        <div class="panel">

            <p class="notice">
                Administrator access only.
            </p>

            <p class="danger">{esc(error)}</p>

            <form method="post">

                <label>Username</label>

                <input name="username"
                       required
                       autocomplete="username">

                <label>Password</label>

                <input type="password"
                       name="password"
                       required
                       autocomplete="current-password">

                <button class="btn btn-orange btn-full" type="submit">
                    SIGN IN
                </button>

            </form>

        </div>

    </div>
    """

    return page("Admin Login", content)


# --------------------------------------------------
# ADMIN DASHBOARD
# --------------------------------------------------

@app.route("/admin/dashboard")
@admin_required
def admin_dashboard():

    conn = get_db()

    products = conn.execute(
        "SELECT * FROM products ORDER BY id DESC"
    ).fetchall()

    orders = conn.execute(
        "SELECT * FROM orders ORDER BY id DESC"
    ).fetchall()

    conn.close()

    product_rows = ""

    for p in products:

        product_rows += f"""
        <tr>

            <td>{p['id']}</td>

            <td>{esc(p['name'])}</td>

            <td>{esc(p['category'])}</td>

            <td>{money(p['price'])}</td>

            <td>
                {"In stock" if p['in_stock'] else "Out of stock"}
            </td>

            <td>

                <a class="btn btn-dark"
                   href="{url_for('edit_product', product_id=p['id'])}">
                    Edit
                </a>

                <form method="post"
                      action="{url_for('toggle_stock', product_id=p['id'])}"
                      style="display:inline">

                    <button class="btn btn-dark" type="submit">
                        Toggle stock
                    </button>

                </form>

                <form method="post"
                      action="{url_for('delete_product', product_id=p['id'])}"
                      style="display:inline"
                      onsubmit="return confirm('Delete this product?')">

                    <button class="btn danger" type="submit">
                        Delete
                    </button>

                </form>

            </td>

        </tr>
        """


    if not product_rows:

        product_rows = """
        <tr>
            <td colspan="6">
                No products have been added yet.
            </td>
        </tr>
        """


    order_rows = ""

    for order in orders:

        order_rows += f"""
        <tr>

            <td>#{order['id']}</td>

            <td>
                {esc(order['customer_name'])}<br>
                {esc(order['phone'])}
            </td>

            <td>{money(order['total'])}</td>

            <td>{esc(order['status'])}</td>

            <td>

                <form method="post"
                      action="{url_for('update_order_status', order_id=order['id'])}">

                    <select name="status">

                        {''.join(
                            f'<option {"selected" if order["status"] == s else ""}>{s}</option>'
                            for s in ["Pending", "Confirmed", "Completed", "Cancelled"]
                        )}

                    </select>

                    <button class="btn btn-dark" type="submit">
                        Update
                    </button>

                </form>

            </td>

        </tr>
        """


    if not order_rows:

        order_rows = """
        <tr>
            <td colspan="5">
                No orders received yet.
            </td>
        </tr>
        """


    content = f"""
    <p class="eyebrow">STORE CONTROL CENTRE</p>

    <h1>Admin dashboard<em>.</em></h1>

    <div class="admin-actions">

        <a class="btn btn-orange" href="{url_for('add_product')}">
            + ADD NEW PRODUCT
        </a>

        <a class="btn btn-dark" href="{url_for('admin_logout')}">
            LOG OUT
        </a>

    </div>

    <div class="panel">

        <h2>Products ({len(products)})</h2>

        <div style="overflow-x:auto">

            <table>

                <thead>
                    <tr>
                        <th>ID</th>
                        <th>Product</th>
                        <th>Category</th>
                        <th>Price</th>
                        <th>Stock</th>
                        <th>Actions</th>
                    </tr>
                </thead>

                <tbody>
                    {product_rows}
                </tbody>

            </table>

        </div>

    </div>

    <div class="panel">

        <h2>Customer orders ({len(orders)})</h2>

        <div style="overflow-x:auto">

            <table>

                <thead>
                    <tr>
                        <th>Order</th>
                        <th>Customer</th>
                        <th>Total</th>
                        <th>Status</th>
                        <th>Manage</th>
                    </tr>
                </thead>

                <tbody>
                    {order_rows}
                </tbody>

            </table>

        </div>

    </div>
    """

    return page("Admin Dashboard", content)


# --------------------------------------------------
# ADD PRODUCT
# --------------------------------------------------

@app.route("/admin/products/add", methods=["GET", "POST"])
@admin_required
def add_product():

    error = ""

    if request.method == "POST":

        name = (request.form.get("name") or "").strip()
        description = (request.form.get("description") or "").strip()
        category = request.form.get("category", "Men")
        sizes = (request.form.get("sizes") or "").strip()
        colours = (request.form.get("colours") or "").strip()
        image_url = (request.form.get("image_url") or "").strip()

        try:

            price = float(request.form.get("price", "0"))

            if price <= 0:
                raise ValueError

        except ValueError:
            price = 0


        if category not in ("Men", "Ladies") or not name or price <= 0:

            error = "Enter a product name, valid price and category."

        else:

            uploaded = upload_product_image(
                request.files.get("image")
            )

            if uploaded:
                image_url = uploaded

            conn = get_db()

            conn.execute("""
                INSERT INTO products
                (name, description, price, category, sizes, colours, image_url, in_stock)
                VALUES (?, ?, ?, ?, ?, ?, ?, 1)
            """, (
                name,
                description,
                price,
                category,
                sizes,
                colours,
                image_url
            ))

            conn.commit()
            conn.close()

            flash("Product added successfully.")

            return redirect(url_for("admin_dashboard"))


    content = f"""
    <p class="eyebrow">STORE INVENTORY</p>

    <h1>Add product<em>.</em></h1>

    <p class="danger">{esc(error)}</p>

    <form method="post"
          enctype="multipart/form-data"
          class="panel">

        <label>Product name</label>
        <input name="name" required>

        <label>Description</label>
        <textarea name="description" rows="4"></textarea>

        <div class="two-col">

            <div>
                <label>Price (KSh)</label>
                <input type="number"
                       name="price"
                       min="1"
                       step="1"
                       required>
            </div>

            <div>
                <label>Category</label>
                <select name="category">
                    <option>Men</option>
                    <option>Ladies</option>
                </select>
            </div>

        </div>

        <label>Sizes (separate with commas)</label>
        <input name="sizes" placeholder="40, 41, 42, 43">

        <label>Colours (separate with commas)</label>
        <input name="colours" placeholder="Black, White, Brown">

        <label>Product image URL (optional)</label>
        <input name="image_url" placeholder="https://...">

        <label>
            Or upload a product photo (Cloudinary must be configured)
        </label>

        <input type="file" name="image" accept="image/*">

        <button class="btn btn-orange" type="submit">
            SAVE PRODUCT
        </button>

        <a class="btn btn-dark" href="{url_for('admin_dashboard')}">
            CANCEL
        </a>

    </form>
    """

    return page("Add Product", content)


# --------------------------------------------------
# EDIT PRODUCT
# --------------------------------------------------

@app.route("/admin/products/<int:product_id>/edit", methods=["GET", "POST"])
@admin_required
def edit_product(product_id):

    product = get_product(product_id)

    if not product:
        abort(404)

    error = ""

    if request.method == "POST":

        name = (request.form.get("name") or "").strip()
        description = (request.form.get("description") or "").strip()
        category = request.form.get("category", "Men")
        sizes = (request.form.get("sizes") or "").strip()
        colours = (request.form.get("colours") or "").strip()
        image_url = (request.form.get("image_url") or "").strip()

        try:

            price = float(request.form.get("price", "0"))

            if price <= 0:
                raise ValueError

        except ValueError:
            price = 0


        if not name or price <= 0 or category not in ("Men", "Ladies"):

            error = "Please enter valid product details."

        else:

            uploaded = upload_product_image(
                request.files.get("image")
            )

            if uploaded:
                image_url = uploaded

            elif not image_url:
                image_url = product["image_url"]


            conn = get_db()

            conn.execute("""
                UPDATE products SET name=?, description=?, price=?,
                category=?, sizes=?, colours=?, image_url=?
                WHERE id=?
            """, (
                name,
                description,
                price,
                category,
                sizes,
                colours,
                image_url,
                product_id
            ))

            conn.commit()
            conn.close()

            flash("Product updated.")

            return redirect(url_for("admin_dashboard"))


    content = f"""
    <p class="eyebrow">STORE INVENTORY</p>

    <h1>Edit product<em>.</em></h1>

    <p class="danger">{esc(error)}</p>

    <form method="post"
          enctype="multipart/form-data"
          class="panel">

        <label>Product name</label>
        <input name="name"
               value="{esc(product['name'])}"
               required>

        <label>Description</label>
        <textarea name="description" rows="4">{esc(product['description'])}</textarea>

        <div class="two-col">

            <div>
                <label>Price (KSh)</label>
                <input type="number"
                       name="price"
                       min="1"
                       step="1"
                       value="{product['price']}"
                       required>
            </div>

            <div>
                <label>Category</label>

                <select name="category">

                    <option {"selected" if product['category']=="Men" else ""}>
                        Men
                    </option>

                    <option {"selected" if product['category']=="Ladies" else ""}>
                        Ladies
                    </option>

                </select>
            </div>

        </div>

        <label>Sizes (separate with commas)</label>
        <input name="sizes" value="{esc(product['sizes'])}">

        <label>Colours (separate with commas)</label>
        <input name="colours" value="{esc(product['colours'])}">

        <label>Image URL</label>
        <input name="image_url" value="{esc(product['image_url'])}">

        <label>Upload replacement image (Cloudinary required)</label>
        <input type="file" name="image" accept="image/*">

        <button class="btn btn-orange" type="submit">
            SAVE CHANGES
        </button>

        <a class="btn btn-dark" href="{url_for('admin_dashboard')}">
            CANCEL
        </a>

    </form>
    """

    return page("Edit Product", content)


# --------------------------------------------------
# STOCK AND DELETE
# --------------------------------------------------

@app.route("/admin/products/<int:product_id>/stock", methods=["POST"])
@admin_required
def toggle_stock(product_id):

    conn = get_db()

    conn.execute(
        "UPDATE products SET in_stock = CASE WHEN in_stock=1 THEN 0 ELSE 1 END WHERE id=?",
        (product_id,)
    )

    conn.commit()
    conn.close()

    flash("Product stock status updated.")

    return redirect(url_for("admin_dashboard"))


@app.route("/admin/products/<int:product_id>/delete", methods=["POST"])
@admin_required
def delete_product(product_id):

    conn = get_db()

    conn.execute(
        "DELETE FROM products WHERE id=?",
        (product_id,)
    )

    conn.commit()
    conn.close()

    flash("Product deleted.")

    return redirect(url_for("admin_dashboard"))


# --------------------------------------------------
# ORDER STATUS
# --------------------------------------------------

@app.route("/admin/orders/<int:order_id>/status", methods=["POST"])
@admin_required
def update_order_status(order_id):

    status = request.form.get("status")

    allowed = [
        "Pending",
        "Confirmed",
        "Completed",
        "Cancelled"
    ]

    if status not in allowed:
        abort(400)

    conn = get_db()

    conn.execute(
        "UPDATE orders SET status=? WHERE id=?",
        (status, order_id)
    )

    conn.commit()
    conn.close()

    flash("Order status updated.")

    return redirect(url_for("admin_dashboard"))


# --------------------------------------------------
# LOGOUT AND HEALTH CHECK
# --------------------------------------------------

@app.route("/admin/logout")
def admin_logout():

    session.clear()

    return redirect(url_for("home"))


@app.route("/health")
def health():

    return {
        "status": "ok",
        "store": "PILLY'S ONLINE STORE"
    }, 200


if __name__ == "__main__":

    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 5000))
    )

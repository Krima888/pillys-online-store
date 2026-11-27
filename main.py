
import os
import json
from urllib.parse import quote
from datetime import datetime

from flask import (
    Flask, request, redirect, url_for, session,
    render_template, render_template_string, flash
)
from flask_sqlalchemy import SQLAlchemy
from werkzeug.utils import secure_filename
from werkzeug.security import check_password_hash
import cloudinary
import cloudinary.uploader


# =====================================================
# 1. APPLICATION CONFIGURATION
# =====================================================

app = Flask(__name__)

app.secret_key = os.environ.get("SECRET_KEY", "temporary-key-change-before-launch")

database_url = os.environ.get("DATABASE_URL", "sqlite:///pillys_store.db")

if database_url.startswith("postgres://"):
    database_url = database_url.replace("postgres://", "postgresql://", 1)

app.config["SQLALCHEMY_DATABASE_URI"] = database_url
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024

db = SQLAlchemy(app)

ADMIN_USERNAME = os.environ.get("ADMIN_USERNAME", "admin")
ADMIN_PASSWORD_HASH = os.environ.get("ADMIN_PASSWORD_HASH", "")
WHATSAPP_NUMBER = os.environ.get("WHATSAPP_NUMBER", "")

cloudinary.config(
    cloud_name=os.environ.get("CLOUDINARY_CLOUD_NAME"),
    api_key=os.environ.get("CLOUDINARY_API_KEY"),
    api_secret=os.environ.get("CLOUDINARY_API_SECRET"),
    secure=True
)


# =====================================================
# 2. DATABASE TABLES
# =====================================================

class Product(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(150), nullable=False)
    description = db.Column(db.Text, default="")
    price = db.Column(db.Float, nullable=False)
    category = db.Column(db.String(50), nullable=False)
    sizes = db.Column(db.String(250), default="")
    colours = db.Column(db.String(250), default="")
    image_url = db.Column(db.String(500), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class CustomerOrder(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    customer_name = db.Column(db.String(150), nullable=False)
    phone = db.Column(db.String(30), nullable=False)
    address = db.Column(db.Text, nullable=False)
    items = db.Column(db.Text, nullable=False)
    total = db.Column(db.Float, nullable=False)
    status = db.Column(db.String(40), default="New")
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


with app.app_context():
    db.create_all()


# =====================================================
# 3. SHARED WEBSITE DESIGN FOR STORE PAGES
# =====================================================

BASE = """
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{{ title }} | PILLY'S ONLINE STORE</title>

<style>
*{box-sizing:border-box}
body{margin:0;background:#101014;color:white;font-family:Arial,sans-serif}
header{background:#080808;padding:20px 6%;display:flex;
justify-content:space-between;align-items:center;flex-wrap:wrap;gap:15px;
border-bottom:2px solid #ff5a1f}
.logo{font-size:23px;font-weight:900;color:#ff5a1f}
nav{display:flex;gap:16px;flex-wrap:wrap}
nav a{color:white;text-decoration:none;font-size:13px;font-weight:bold}
nav a:hover{color:#ff5a1f}
main{padding:30px 6%;min-height:70vh}
h1,h2,h3{margin-top:0}
button,.btn{background:#ff5a1f;color:white;border:0;padding:12px 18px;
border-radius:7px;font-weight:bold;cursor:pointer;text-decoration:none;
display:inline-block}
button:hover,.btn:hover{background:#d9430e}
input,textarea,select{width:100%;padding:12px;margin:7px 0 16px;
border:1px solid #444;border-radius:7px;background:#202027;color:white}
label{font-weight:bold}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:22px}
.product{background:#1c1c23;border-radius:12px;overflow:hidden}
.product img{width:100%;height:220px;object-fit:cover;background:#292929}
.product-info{padding:16px}
.price{color:#ff6b32;font-size:21px;font-weight:bold}
.muted{color:#bbb}
.panel{background:#1c1c23;padding:22px;border-radius:12px;margin-bottom:20px}
.notice{padding:12px;background:#29202a;border-radius:8px;margin-bottom:15px}
footer{text-align:center;padding:25px;background:#080808;color:#aaa}
.actions{display:flex;gap:10px;flex-wrap:wrap;align-items:center}
table{width:100%;border-collapse:collapse;background:#1c1c23}
th,td{padding:12px;text-align:left;border-bottom:1px solid #444}
@media(max-width:600px){header{padding:18px 4%}nav{gap:10px}}
</style>
</head>

<body>
<header>
<div class="logo">PILLY'S ONLINE STORE</div>
<nav>
<a href="{{ url_for('home') }}">HOME</a>
<a href="{{ url_for('shop') }}">SHOP ALL</a>
<a href="{{ url_for('shop', category='Ladies') }}">LADIES</a>
<a href="{{ url_for('shop', category='Men') }}">MEN</a>
<a href="{{ url_for('cart') }}">CART ({{ cart_count }})</a>
</nav>
</header>

<main>
{% with messages = get_flashed_messages() %}
{% for message in messages %}
<div class="notice">{{ message }}</div>
{% endfor %}
{% endwith %}

{{ content|safe }}
</main>

<footer>
PILLY'S ONLINE STORE · Step out in style.
</footer>
</body>
</html>
"""


def page(title, template, **context):
    content = render_template_string(template, **context)
    cart_count = sum(session.get("cart", {}).values())

    return render_template_string(
        BASE,
        title=title,
        content=content,
        cart_count=cart_count
    )


def is_admin():
    return session.get("is_admin") is True


def admin_required():
    if not is_admin():
        flash("Please log in as administrator.")
        return False
    return True


def cart_products():
    cart = session.get("cart", {})
    products = []
    total = 0

    for product_id, quantity in cart.items():
        product = db.session.get(Product, int(product_id))

        if product:
            subtotal = product.price * quantity
            products.append((product, quantity, subtotal))
            total += subtotal

    return products, total


# =====================================================
# 4. HOMEPAGE
# =====================================================

@app.route("/")
def home():
    return render_template("index.html")


# =====================================================
# 5. SHOP AND PRODUCT PAGES
# =====================================================

@app.route("/shop")
def shop():
    category = request.args.get("category", "")
    search = request.args.get("search", "").strip()

    query = Product.query

    if category in ["Ladies", "Men"]:
        query = query.filter_by(category=category)

    if search:
        query = query.filter(Product.name.ilike(f"%{search}%"))

    products = query.order_by(Product.created_at.desc()).all()

    return page("Shop", """
    <h1>SHOP FOOTWEAR</h1>

    <form method="get" class="panel">
        <label>Search products</label>
        <input name="search" value="{{ search }}" placeholder="Search shoes...">

        <label>Category</label>
        <select name="category">
            <option value="">All footwear</option>
            <option value="Ladies" {% if category == 'Ladies' %}selected{% endif %}>Ladies</option>
            <option value="Men" {% if category == 'Men' %}selected{% endif %}>Men</option>
        </select>

        <button type="submit">SEARCH</button>
    </form>

    {% if products %}
    <div class="grid">
        {% for p in products %}
        <div class="product">
            <img src="{{ p.image_url }}" alt="{{ p.name }}">
            <div class="product-info">
                <h3>{{ p.name }}</h3>
                <p class="muted">{{ p.category }}</p>
                <p class="price">KSh {{ "%.2f"|format(p.price) }}</p>
                <a class="btn" href="{{ url_for('product_detail', product_id=p.id) }}">VIEW PRODUCT</a>
            </div>
        </div>
        {% endfor %}
    </div>
    {% else %}
    <p>No products found. Please check again later.</p>
    {% endif %}
    """, products=products, category=category, search=search)


@app.route("/product/<int:product_id>")
def product_detail(product_id):
    product = db.get_or_404(Product, product_id)

    return page(product.name, """
    <div class="grid">
        <div>
            <img src="{{ p.image_url }}" style="width:100%;border-radius:12px" alt="{{ p.name }}">
        </div>

        <div class="panel">
            <h1>{{ p.name }}</h1>
            <p class="price">KSh {{ "%.2f"|format(p.price) }}</p>
            <p>{{ p.description }}</p>
            <p><b>Category:</b> {{ p.category }}</p>
            <p><b>Sizes:</b> {{ p.sizes }}</p>
            <p><b>Colours:</b> {{ p.colours }}</p>

            <form method="post" action="{{ url_for('add_to_cart', product_id=p.id) }}">
                <label>Quantity</label>
                <input type="number" name="quantity" value="1" min="1" max="20">
                <button type="submit">ADD TO CART</button>
            </form>
        </div>
    </div>
    """, p=product)


# =====================================================
# 6. SHOPPING CART
# =====================================================

@app.route("/add-to-cart/<int:product_id>", methods=["POST"])
def add_to_cart(product_id):
    product = db.get_or_404(Product, product_id)

    quantity = request.form.get("quantity", 1, type=int)
    quantity = max(1, min(20, quantity))

    cart = session.get("cart", {})
    key = str(product.id)

    cart[key] = min(20, cart.get(key, 0) + quantity)
    session["cart"] = cart

    flash(f"{product.name} added to your cart.")

    return redirect(url_for("cart"))


@app.route("/cart")
def cart():
    items, total = cart_products()

    return page("Your Cart", """
    <h1>YOUR SHOPPING CART</h1>

    {% if items %}
        {% for p, quantity, subtotal in items %}
        <div class="panel">
            <h3>{{ p.name }}</h3>
            <p>Quantity: {{ quantity }}</p>
            <p class="price">KSh {{ "%.2f"|format(subtotal) }}</p>

            <form method="post" action="{{ url_for('remove_from_cart', product_id=p.id) }}">
                <button type="submit">REMOVE</button>
            </form>
        </div>
        {% endfor %}

        <h2>Total: KSh {{ "%.2f"|format(total) }}</h2>
        <a class="btn" href="{{ url_for('checkout') }}">PROCEED TO CHECKOUT</a>
    {% else %}
        <p>Your cart is empty.</p>
        <a class="btn" href="{{ url_for('shop') }}">CONTINUE SHOPPING</a>
    {% endif %}
    """, items=items, total=total)


@app.route("/remove-from-cart/<int:product_id>", methods=["POST"])
def remove_from_cart(product_id):
    cart = session.get("cart", {})
    cart.pop(str(product_id), None)
    session["cart"] = cart

    return redirect(url_for("cart"))


# =====================================================
# 7. CUSTOMER CHECKOUT AND WHATSAPP
# =====================================================

@app.route("/checkout", methods=["GET", "POST"])
def checkout():
    items, total = cart_products()

    if not items:
        flash("Your cart is empty.")
        return redirect(url_for("shop"))

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        phone = request.form.get("phone", "").strip()
        address = request.form.get("address", "").strip()

        if not name or not phone or not address:
            flash("Please complete all checkout fields.")
        else:
            order_items = [
                {
                    "name": p.name,
                    "quantity": q,
                    "subtotal": subtotal
                }
                for p, q, subtotal in items
            ]

            order = CustomerOrder(
                customer_name=name,
                phone=phone,
                address=address,
                items=json.dumps(order_items),
                total=total
            )

            db.session.add(order)
            db.session.commit()

            session["cart"] = {}

            message = (
                f"Hello! I placed order #{order.id} at PILLY'S ONLINE STORE. "
                f"Name: {name}. Phone: {phone}. "
                f"Total: KSh {total:.2f}. Address: {address}. "
                f"Items: " +
                ", ".join(
                    f"{item['name']} x{item['quantity']}"
                    for item in order_items
                )
            )

            if WHATSAPP_NUMBER:
                whatsapp_url = (
                    "https://wa.me/" +
                    WHATSAPP_NUMBER +
                    "?text=" +
                    quote(message)
                )
                return redirect(whatsapp_url)

            flash("Your order has been received.")
            return redirect(url_for("home"))

    return page("Checkout", """
    <h1>CHECKOUT</h1>

    <div class="panel">
        <h3>Order total: KSh {{ "%.2f"|format(total) }}</h3>

        {% for p, q, subtotal in items %}
        <p>{{ p.name }} × {{ q }} — KSh {{ "%.2f"|format(subtotal) }}</p>
        {% endfor %}
    </div>

    <form method="post" class="panel">
        <label>Your full name</label>
        <input name="name" required>

        <label>Phone number</label>
        <input name="phone" required>

        <label>Delivery address</label>
        <textarea name="address" required></textarea>

        <button type="submit">PLACE ORDER</button>
    </form>
    """, items=items, total=total)


# =====================================================
# 8. ADMINISTRATOR LOGIN
# =====================================================

@app.route("/admin", methods=["GET", "POST"])
def admin_login():
    if is_admin():
        return redirect(url_for("admin_dashboard"))

    if request.method == "POST":
        username = request.form.get("username", "")
        password = request.form.get("password", "")

        if (
            ADMIN_PASSWORD_HASH
            and username == ADMIN_USERNAME
            and check_password_hash(ADMIN_PASSWORD_HASH, password)
        ):
            session.clear()
            session["is_admin"] = True
            return redirect(url_for("admin_dashboard"))

        flash("Incorrect administrator username or password.")

    return page("Admin Login", """
    <div class="panel" style="max-width:450px;margin:auto">
        <h1>ADMIN LOGIN</h1>

        <form method="post">
            <label>Username</label>
            <input name="username" required>

            <label>Password</label>
            <input type="password" name="password" required>

            <button type="submit">LOGIN</button>
        </form>
    </div>
    """)


# =====================================================
# 9. ADMIN DASHBOARD
# =====================================================

@app.route("/admin/dashboard")
def admin_dashboard():
    if not admin_required():
        return redirect(url_for("admin_login"))

    products = Product.query.order_by(Product.created_at.desc()).all()
    orders = CustomerOrder.query.order_by(CustomerOrder.created_at.desc()).all()

    return page("Admin Dashboard", """
    <div class="actions">
        <h1>ADMIN DASHBOARD</h1>
        <a class="btn" href="{{ url_for('admin_add_product') }}">ADD PRODUCT</a>
        <a class="btn" href="{{ url_for('admin_logout') }}">LOG OUT</a>
    </div>

    <h2>Products ({{ products|length }})</h2>

    {% for p in products %}
    <div class="panel">
        <div class="actions">
            <img src="{{ p.image_url }}" style="width:90px;height:90px;object-fit:cover;border-radius:8px">

            <div>
                <b>{{ p.name }}</b>
                <p>KSh {{ "%.2f"|format(p.price) }} · {{ p.category }}</p>

                <form method="post" action="{{ url_for('admin_delete_product', product_id=p.id) }}">
                    <button type="submit">DELETE PRODUCT</button>
                </form>
            </div>
        </div>
    </div>
    {% else %}
    <p>No products added yet.</p>
    {% endfor %}

    <h2>Customer Orders ({{ orders|length }})</h2>

    {% for order in orders %}
    <div class="panel">
        <b>Order #{{ order.id }} — {{ order.customer_name }}</b>
        <p>Phone: {{ order.phone }}</p>
        <p>Address: {{ order.address }}</p>
        <p>Total: KSh {{ "%.2f"|format(order.total) }}</p>
        <p>Status: {{ order.status }}</p>
        <p>{{ order.items }}</p>
    </div>
    {% else %}
    <p>No orders received yet.</p>
    {% endfor %}
    """, products=products, orders=orders)


# =====================================================
# 10. ADD PRODUCTS
# =====================================================

@app.route("/admin/add-product", methods=["GET", "POST"])
def admin_add_product():
    if not admin_required():
        return redirect(url_for("admin_login"))

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        description = request.form.get("description", "").strip()
        price = request.form.get("price", type=float)
        category = request.form.get("category", "")
        sizes = request.form.get("sizes", "").strip()
        colours = request.form.get("colours", "").strip()
        photo = request.files.get("photo")

        if (
            not name
            or price is None
            or price <= 0
            or category not in ["Ladies", "Men"]
            or not photo
            or not photo.filename
        ):
            flash("Complete all required fields and select a product photo.")

        elif not all([
            os.environ.get("CLOUDINARY_CLOUD_NAME"),
            os.environ.get("CLOUDINARY_API_KEY"),
            os.environ.get("CLOUDINARY_API_SECRET")
        ]):
            flash("Product image hosting has not been configured yet.")

        else:
            try:
                result = cloudinary.uploader.upload(
                    photo,
                    folder="pillys-online-store",
                    resource_type="image"
                )

                product = Product(
                    name=name,
                    description=description,
                    price=price,
                    category=category,
                    sizes=sizes,
                    colours=colours,
                    image_url=result["secure_url"]
                )

                db.session.add(product)
                db.session.commit()

                flash("Product added successfully.")
                return redirect(url_for("admin_dashboard"))

            except Exception:
                db.session.rollback()
                flash("Upload failed. Please check your image hosting settings.")

    return page("Add Product", """
    <h1>ADD A NEW PRODUCT</h1>

    <form method="post" enctype="multipart/form-data" class="panel">

        <label>Product name</label>
        <input name="name" required>

        <label>Description</label>
        <textarea name="description"></textarea>

        <label>Price (KSh)</label>
        <input type="number" name="price" min="1" step="0.01" required>

        <label>Category</label>
        <select name="category" required>
            <option value="Ladies">Ladies</option>
            <option value="Men">Men</option>
        </select>

        <label>Available sizes</label>
        <input name="sizes" placeholder="Example: 36, 37, 38, 39">

        <label>Available colours</label>
        <input name="colours" placeholder="Example: Black, White, Red">

        <label>Product photo</label>
        <input type="file" name="photo" accept="image/*" required>

        <button type="submit">SAVE PRODUCT</button>
    </form>
    """)


# =====================================================
# 11. DELETE PRODUCTS
# =====================================================

@app.route("/admin/delete-product/<int:product_id>", methods=["POST"])
def admin_delete_product(product_id):
    if not admin_required():
        return redirect(url_for("admin_login"))

    product = db.get_or_404(Product, product_id)

    db.session.delete(product)
    db.session.commit()

    flash("Product deleted successfully.")

    return redirect(url_for("admin_dashboard"))


# =====================================================
# 12. ADMIN LOGOUT
# =====================================================

@app.route("/admin/logout")
def admin_logout():
    session.clear()
    return redirect(url_for("home"))


# =====================================================
# 13. START APPLICATION
# =====================================================

if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 5000))
    )

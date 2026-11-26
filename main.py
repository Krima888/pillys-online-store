
import os
import json
from datetime import datetime
from flask import (
    Flask, request, redirect, url_for, session,
    render_template_string, flash
)
from flask_sqlalchemy import SQLAlchemy
from werkzeug.utils import secure_filename
import cloudinary
import cloudinary.uploader

# -------------------- APP CONFIGURATION --------------------

app = Flask(__name__)

app.secret_key = os.environ.get("SECRET_KEY", "temporary-development-key")

database_url = os.environ.get("DATABASE_URL", "sqlite:///pillys_store.db")
if database_url.startswith("postgres://"):
    database_url = database_url.replace("postgres://", "postgresql://", 1)

app.config["SQLALCHEMY_DATABASE_URI"] = database_url
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024

db = SQLAlchemy(app)

ADMIN_USERNAME = os.environ.get("ADMIN_USERNAME", "admin")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "")
WHATSAPP_NUMBER = os.environ.get("WHATSAPP_NUMBER", "")

cloudinary.config(
    cloud_name=os.environ.get("CLOUDINARY_CLOUD_NAME"),
    api_key=os.environ.get("CLOUDINARY_API_KEY"),
    api_secret=os.environ.get("CLOUDINARY_API_SECRET"),
    secure=True
)

# -------------------- DATABASE TABLES --------------------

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

# -------------------- SHARED PAGE DESIGN --------------------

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
header{background:#080808;padding:20px 6%;display:flex;justify-content:space-between;
align-items:center;flex-wrap:wrap;gap:15px;border-bottom:2px solid #ff5a1f}
.logo{font-size:23px;font-weight:900;color:#ff5a1f}
nav a{color:white;text-decoration:none;margin:0 9px;font-weight:bold}
nav a:hover{color:#ff5a1f}
main{padding:30px 6%;min-height:70vh}
.hero{background:linear-gradient(120deg,#251027,#101014 65%,#50200e);
padding:55px 30px;border-radius:18px;margin-bottom:35px}
.hero h1{font-size:42px;margin:0 0 12px}
.hero p{color:#ddd}
h1,h2,h3{margin-top:0}
button,.btn{background:#ff5a1f;color:white;border:0;padding:12px 18px;
border-radius:7px;font-weight:bold;cursor:pointer;text-decoration:none;display:inline-block}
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
table{width:100%;border-collapse:collapse;background:#1c1c23}
th,td{padding:12px;text-align:left;border-bottom:1px solid #444}
footer{text-align:center;padding:25px;background:#080808;color:#aaa}
.notice{padding:12px;background:#29202a;border-radius:8px;margin-bottom:15px}
.actions{display:flex;gap:10px;flex-wrap:wrap}
@media(max-width:600px){.hero h1{font-size:30px}header{padding:18px 4%}nav a{display:inline-block;margin:5px}}
</style>
</head>
<body>
<header>
<div class="logo">PILLY'S ONLINE STORE</div>
<nav>
<a href="{{ url_for('home') }}">Home</a>
<a href="{{ url_for('shop') }}">Shop</a>
<a href="{{ url_for('shop', category='Ladies') }}">Ladies</a>
<a href="{{ url_for('shop', category='Men') }}">Men</a>
<a href="{{ url_for('cart') }}">Cart ({{ cart_count }})</a>
</nav>
</header>
<main>
{% with messages = get_flashed_messages() %}
{% for message in messages %}<div class="notice">{{ message }}</div>{% endfor %}
{% endwith %}
{{ content|safe }}
</main>
<footer>PILLY'S ONLINE STORE · Step out in style.</footer>
</body>
</html>
"""

def page(title, template, **context):
    content = render_template_string(template, **context)
    cart_count = sum(session.get("cart", {}).values())
    return render_template_string(
        BASE, title=title, content=content, cart_count=cart_count
    )

def is_admin():
    return session.get("is_admin") is True

def admin_required():
    if not is_admin():
        flash("Please log in as the administrator.")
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

# -------------------- CUSTOMER PAGES --------------------

@app.route("/")
def home():
    products = Product.query.order_by(Product.created_at.desc()).limit(8).all()
    return page("Home", """
    <section class="hero">
      <h1>FIND YOUR PERFECT STEP.</h1>
      <p>Fresh styles. Bold looks. Footwear for every occasion.</p>
      <a class="btn" href="{{ url_for('shop') }}">SHOP NOW</a>
    </section>
    <h2>Latest Arrivals</h2>
    {% if products %}
    <div class="grid">
    {% for p in products %}
      <div class="product">
        <a href="{{ url_for('product_detail', product_id=p.id) }}">
          <img src="{{ p.image_url }}" alt="{{ p.name }}">
        </a>
        <div class="product-info">
          <h3>{{ p.name }}</h3>
          <p class="price">KSh {{ "%.2f"|format(p.price) }}</p>
          <a class="btn" href="{{ url_for('product_detail', product_id=p.id) }}">VIEW PRODUCT</a>
        </div>
      </div>
    {% endfor %}
    </div>
    {% else %}
    <p class="muted">Our products will appear here once the administrator adds them.</p>
    {% endif %}
    """, products=products)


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
    <p>No products found.</p>
    {% endif %}
    """, products=products, category=category, search=search)


@app.route("/product/<int:product_id>")
def product_detail(product_id):
    product = db.get_or_404(Product, product_id)
    return page(product.name, """
    <div class="grid">
      <div><img src="{{ p.image_url }}" style="width:100%;border-radius:12px" alt="{{ p.name }}"></div>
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


@app.route("/add-to-cart/<int:product_id>", methods=["POST"])
def add_to_cart(product_id):
    product = db.get_or_404(Product, product_id)
    quantity = max(1, min(20, request.form.get("quantity", 1, type=int)))
    cart = session.get("cart", {})
    key = str(product.id)
    cart[key] = cart.get(key, 0) + quantity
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
            flash("Please fill in all checkout fields.")
        else:
            order_items = [
                {"name": p.name, "quantity": q, "subtotal": subtotal}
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
                f"Hello, I placed order #{order.id} at PILLY'S ONLINE STORE. "
                f"Name: {name}. Phone: {phone}. Total: KSh {total:.2f}. "
                f"Delivery address: {address}. Items: "
                + ", ".join(f"{x['name']} x{x['quantity']}" for x in order_items)
            )
            if WHATSAPP_NUMBER:
                from urllib.parse import quote
                return redirect("https://wa.me/" + WHATSAPP_NUMBER + "?text=" + quote(message))

            flash("Your order was received. WhatsApp contact will be available once configured.")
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

# -------------------- ADMIN LOGIN AND DASHBOARD --------------------

@app.route("/admin", methods=["GET", "POST"])
def admin_login():
    if is_admin():
        return redirect(url_for("admin_dashboard"))

    if request.method == "POST":
        username = request.form.get("username", "")
        password = request.form.get("password", "")
        if ADMIN_PASSWORD and username == ADMIN_USERNAME and password == ADMIN_PASSWORD:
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
          <b>{{ p.name }}</b><br>
          KSh {{ "%.2f"|format(p.price) }} · {{ p.category }}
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
      <p>Total: KSh {{ "%.2f"|format(order.total) }} · Status: {{ order.status }}</p>
      <p>{{ order.items }}</p>
    </div>
    {% else %}
    <p>No orders received yet.</p>
    {% endfor %}
    """, products=products, orders=orders)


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

        if not name or not price or price <= 0 or category not in ["Ladies", "Men"] or not photo:
            flash("Complete all required fields and choose a product photo.")
        elif not os.environ.get("CLOUDINARY_CLOUD_NAME"):
            flash("Image hosting is not configured yet. We will set that up before launch.")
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
                flash("The photo could not be uploaded. Check the image hosting setup.")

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
      <label>Available sizes (e.g. 36, 37, 38, 39)</label>
      <input name="sizes">
      <label>Available colours</label>
      <input name="colours">
      <label>Product photo</label>
      <input type="file" name="photo" accept="image/*" required>
      <button type="submit">SAVE PRODUCT</button>
    </form>
    """)


@app.route("/admin/delete-product/<int:product_id>", methods=["POST"])
def admin_delete_product(product_id):
    if not admin_required():
        return redirect(url_for("admin_login"))

    product = db.get_or_404(Product, product_id)
    db.session.delete(product)
    db.session.commit()
    flash("Product deleted.")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/logout")
def admin_logout():
    session.pop("is_admin", None)
    return redirect(url_for("home"))


# -------------------- START SERVER --------------------

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))

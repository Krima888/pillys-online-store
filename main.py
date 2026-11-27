
from flask import Flask, render_template, request, redirect, url_for, session, send_file
import sqlite3
import datetime
import os
import hmac
from functools import wraps

app = Flask(__name__, template_folder='.')

# ===== SECURITY SETTINGS =====
ADMIN_PASSWORD = "Khalifaephra@2050"
app.secret_key = "f3a9c1e7b24d58a0961c7e3d2b8f4a15e0d97c6b3a21f84d5c70e9b1a6d38f42"

app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE='Lax',
    PERMANENT_SESSION_LIFETIME=datetime.timedelta(hours=8),
)

# ===== DATABASE SETUP =====
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, 'bookings.db')

STATUSES = ["Pending", "Confirmed", "Done", "Cancelled"]
NAIROBI = datetime.timezone(datetime.timedelta(hours=3))


def get_db():
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS bookings (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT,
        email TEXT,
        phone TEXT,
        style TEXT,
        size TEXT,
        date TEXT,
        time TEXT,
        idea TEXT,
        service_type TEXT,
        deposit TEXT,
        booking_date TEXT
    )''')

    # Add the status column to older databases (existing bookings become "Pending")
    cols = [row[1] for row in c.execute('PRAGMA table_info(bookings)')]
    if 'status' not in cols:
        c.execute("ALTER TABLE bookings ADD COLUMN status TEXT DEFAULT 'Pending'")
        c.execute("UPDATE bookings SET status = 'Pending' WHERE status IS NULL")

    conn.commit()
    conn.close()


init_db()

# ===== EPHRA'S DETAILS =====
SHOP_NAME = "EPHRA INKS"
ARTIST_NAME = "Ephra Khalifa"
EXPERIENCE = "1Year+ Experience"
LOCATION = "Housecall Services Available"
PHONE = "+254 716 388 258"
EMAIL = "ephreamephra@gmail.com"
INSTAGRAM = "@p0theadephraa"

# Tattoo styles
tattoo_styles = [
    {"name": "🔥 Tribal", "description": "Bold black lines, cultural patterns", "pinterest": "https://www.pinterest.com/search/pins/?q=tribal%20tattoo"},
    {"name": "✍️ Script/Lettering", "description": "Names, quotes, calligraphy", "pinterest": "https://www.pinterest.com/search/pins/?q=script%20tattoo"},
    {"name": "🌸 Minimalist", "description": "Simple, clean line work", "pinterest": "https://www.pinterest.com/search/pins/?q=minimalist%20tattoo"},
    {"name": "🎨 Custom Design", "description": "Unique artwork tailored to you", "pinterest": "https://www.pinterest.com/search/pins/?q=custom%20tattoo%20design"},
    {"name": "💀 Blackwork", "description": "Bold black ink designs", "pinterest": "https://www.pinterest.com/search/pins/?q=blackwork%20tattoo"},
    {"name": "🌀 Geometric", "description": "Shapes, patterns, symmetry", "pinterest": "https://www.pinterest.com/search/pins/?q=geometric%20tattoo"},
    {"name": "📖 Realistic", "description": "Photo-realistic portraits", "pinterest": "https://www.pinterest.com/search/pins/?q=realistic%20tattoo"},
    {"name": "🎨 Watercolor", "description": "Soft colors, painted look", "pinterest": "https://www.pinterest.com/search/pins/?q=watercolor%20tattoo"}
]

available_times = ["9:00 AM", "10:00 AM", "11:00 AM", "12:00 PM", "1:00 PM", "2:00 PM", "3:00 PM", "4:00 PM", "5:00 PM", "6:00 PM", "7:00 PM"]


def today_nairobi():
    return datetime.datetime.now(NAIROBI).date()


def site_context():
    return dict(shop_name=SHOP_NAME, artist_name=ARTIST_NAME,
                experience=EXPERIENCE, location=LOCATION,
                phone=PHONE, email=EMAIL, instagram_handle=INSTAGRAM)


def render_book(**extra):
    return render_template('book.html',
                           styles=tattoo_styles, times=available_times,
                           min_date=today_nairobi().isoformat(),
                           **site_context(), **extra)


def whatsapp_number(phone):
    """Turn 0712 345 678 / +254712345678 / 712345678 into 254712345678 for wa.me links."""
    digits = ''.join(ch for ch in (phone or '') if ch.isdigit())
    if digits.startswith('254'):
        return digits
    if digits.startswith('0'):
        return '254' + digits[1:]
    if len(digits) == 9:
        return '254' + digits
    return digits


# ===== ADMIN LOGIN PROTECTION =====
def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get('admin'):
            return redirect(url_for('admin'))
        return view(*args, **kwargs)
    return wrapped


# ===== PUBLIC PAGES =====
@app.route('/')
def home():
    return render_template('index.html',
                           styles=tattoo_styles,
                           min_date=today_nairobi().isoformat(),
                           times=available_times,
                           **site_context())


@app.route('/gallery')
def gallery():
    return render_template('gallery.html', styles=tattoo_styles, **site_context())


@app.route('/book', methods=['GET', 'POST'])
def book():
    if request.method == 'POST':
        name = (request.form.get('name') or '').strip()
        phone = (request.form.get('phone') or '').strip()
        style = request.form.get('style')
        date = request.form.get('date')
        time = request.form.get('time')
        service_type = request.form.get('service_type')
        deposit = request.form.get('deposit')
        special_message = (request.form.get('special_message') or '').strip()

        # Keep the old database columns for compatibility with existing bookings.
        email = ''
        size = ''
        idea = special_message

        if not all([name, phone, style, date, time, service_type, deposit]):
            return render_book(error="Please fill all fields!")

        try:
            chosen_date = datetime.date.fromisoformat(date)
        except ValueError:
            return render_book(error="Please choose a valid date.")

        if chosen_date < today_nairobi():
            return render_book(error="That date has already passed. Please pick another date.")

        if time not in available_times:
            return render_book(error="Please choose a valid time.")

        conn = None
        try:
            conn = sqlite3.connect(DB_PATH, timeout=10)
            conn.isolation_level = None
            c = conn.cursor()
            c.execute('BEGIN IMMEDIATE')

            c.execute(
                "SELECT 1 FROM bookings WHERE date = ? AND time = ? "
                "AND COALESCE(status, 'Pending') != 'Cancelled'",
                (date, time)
            )

            if c.fetchone():
                c.execute('ROLLBACK')
                return render_book(
                    error=f"Sorry, {time} on {date} is already taken. Please choose another time or date."
                )

            c.execute('''INSERT INTO bookings
                         (name, email, phone, style, size, date, time, idea, booking_date, service_type, deposit, status)
                         VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Pending')''',
                      (name, email, phone, style, size, date, time, idea,
                       datetime.datetime.now(NAIROBI).isoformat(), service_type, deposit))

            c.execute('COMMIT')

            return render_book(
                success=f"Thank you {name}! Your booking request has been received. "
                        f"Ephra will contact you via {phone} within 24 hours!"
            )

        except Exception:
            return render_book(error="Booking failed. Please try again.")

        finally:
            if conn:
                conn.close()

    return render_book()


# ===== ADMIN =====
def build_dashboard(args):
    q = (args.get('q') or '').strip()
    flt = args.get('filter') or 'All'

    conn = get_db()
    try:
        rows = [dict(r) for r in conn.execute('SELECT * FROM bookings ORDER BY id DESC')]
    except Exception:
        rows = []
    conn.close()

    today = today_nairobi().isoformat()
    for r in rows:
        r['status'] = r.get('status') or 'Pending'
        r['wa'] = whatsapp_number(r.get('phone'))

    stats = {
        'total': len(rows),
        'pending': sum(1 for r in rows if r['status'] == 'Pending'),
        'today': sum(1 for r in rows if r['date'] == today and r['status'] != 'Cancelled'),
        'upcoming': sum(1 for r in rows if (r['date'] or '') > today and r['status'] in ('Pending', 'Confirmed')),
    }

    if flt in STATUSES:
        rows = [r for r in rows if r['status'] == flt]
    elif flt == 'Today':
        rows = [r for r in rows if r['date'] == today and r['status'] != 'Cancelled']
    elif flt == 'Upcoming':
        rows = [r for r in rows if (r['date'] or '') >= today and r['status'] in ('Pending', 'Confirmed')]
        rows.sort(key=lambda r: (r['date'], available_times.index(r['time']) if r['time'] in available_times else 99))
    else:
        flt = 'All'

    if q:
        needle = q.lower()
        rows = [r for r in rows if needle in ' '.join(
            str(r.get(k) or '') for k in ('name', 'phone', 'email', 'style', 'idea', 'date')).lower()]

    return dict(bookings=rows, stats=stats, q=q, flt=flt, today=today, statuses=STATUSES)


@app.route('/admin', methods=['GET', 'POST'])
def admin():
    if request.method == 'POST' and not session.get('admin'):
        password = request.form.get('password') or ''
        if hmac.compare_digest(password.encode(), ADMIN_PASSWORD.encode()):
            session.clear()
            session['admin'] = True
            session.permanent = True
            return redirect(url_for('admin'))
        return render_template('admin_login.html', error="Wrong password!", shop_name=SHOP_NAME)

    if not session.get('admin'):
        return render_template('admin_login.html', error=None, shop_name=SHOP_NAME)

    return render_template('admin.html', **build_dashboard(request.args), **site_context())


@app.route('/admin-logout')
def admin_logout():
    session.clear()
    return redirect(url_for('home'))


@app.route('/download-database')
@admin_required
def download_database():
    if os.path.exists(DB_PATH):
        return send_file(DB_PATH, as_attachment=True, download_name='bookings.db')
    return "Database file not found.", 404


def back_to_admin():
    return redirect(url_for('admin', q=request.form.get('q', ''), filter=request.form.get('filter', 'All')))


@app.route('/admin/status/<int:booking_id>', methods=['POST'])
@admin_required
def set_status(booking_id):
    status = request.form.get('status')
    if status not in STATUSES:
        return "Invalid status", 400
    conn = get_db()
    conn.execute('UPDATE bookings SET status = ? WHERE id = ?', (status, booking_id))
    conn.commit()
    conn.close()
    return back_to_admin()


@app.route('/admin/delete/<int:booking_id>', methods=['POST'])
@admin_required
def delete_booking(booking_id):
    try:
        conn = get_db()
        conn.execute('DELETE FROM bookings WHERE id = ?', (booking_id,))
        conn.commit()
        conn.close()
        return back_to_admin()
    except Exception:
        return "Error deleting booking", 500


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)

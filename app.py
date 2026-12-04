from flask import Flask, render_template, request, redirect
import sqlite3
from datetime import date, datetime

app = Flask(__name__)

# Office status
OFFICE_CLOSED = False

# Daily token limit
DAILY_LIMIT = 6


# Create database
# Get office status from database
def get_office_status():
    conn = sqlite3.connect("tokens.db")
    cursor = conn.cursor()

    cursor.execute(
        "SELECT is_closed FROM office_settings WHERE id = 1"
    )

    status = cursor.fetchone()[0]
    conn.close()

    return bool(status)


# Save office status in database
def save_office_status(is_closed):
    conn = sqlite3.connect("tokens.db")
    cursor = conn.cursor()

    cursor.execute(
        "UPDATE office_settings SET is_closed = ? WHERE id = 1",
        (int(is_closed),)
    )

    conn.commit()
    conn.close()
def create_database():
    conn = sqlite3.connect("tokens.db")
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS tokens (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            service TEXT NOT NULL,
            token_number INTEGER NOT NULL,
            token_date TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS office_settings (
            id INTEGER PRIMARY KEY,
            is_closed INTEGER NOT NULL
        )
    """)

    cursor.execute("""
        INSERT OR IGNORE INTO office_settings (id, is_closed)
        VALUES (1, 0)
    """)
    conn.commit()
    conn.close()


# Home page
@app.route('/')
def home():
    return render_template(
        'index.html',
        office_closed=OFFICE_CLOSED
    )


# Token generation page
@app.route('/token')
def token():
    selected_service = request.args.get('service', '')

    return render_template(
        'token.html',
        selected_service=selected_service,
        office_closed=get_office_status()
    )


# Generate token
@app.route('/generate-token', methods=['POST'])
def generate_token():

    # Check office status
    if get_office_status():
        return redirect('/')

    name = request.form.get('name', '').strip()
    service = request.form.get('service', '').strip()

    allowed_services = [
        "Property Tax",
        "Birth & Death Certificate",
        "Trade Licence",
        "Building Permission",
        "General Grievance"
    ]

    if not name or service not in allowed_services:
        return "Please enter a valid name and select a service."

    today = date.today().isoformat()

    conn = sqlite3.connect("tokens.db")
    cursor = conn.cursor()

    # Check daily token limit
    cursor.execute(
        "SELECT COUNT(*) FROM tokens WHERE token_date = ?",
        (today,)
    )

    daily_count = cursor.fetchone()[0]

    if daily_count >= DAILY_LIMIT:
        conn.close()
        return render_template('limit_reached.html')

    # Generate token number
    cursor.execute(
        "SELECT COALESCE(MAX(token_number), 0) + 1 FROM tokens WHERE token_date = ?",
        (today,)
    )

    token_number = cursor.fetchone()[0]

    # Save token in database
    cursor.execute("""
        INSERT INTO tokens
        (name, service, token_number, token_date, created_at)
        VALUES (?, ?, ?, ?, ?)
    """, (
        name,
        service,
        token_number,
        today,
        datetime.now().strftime("%H:%M:%S")
    ))

    conn.commit()
    conn.close()

    return render_template(
        'token_success.html',
        name=name,
        service=service,
        token_number=token_number
    )


# Live Queue Page
@app.route('/queue')
def queue():

    today = date.today().isoformat()

    conn = sqlite3.connect("tokens.db")
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    cursor.execute("""
        SELECT * FROM tokens
        WHERE token_date = ?
        ORDER BY token_number ASC
    """, (today,))

    tokens = cursor.fetchall()
    conn.close()

    return render_template('queue.html', tokens=tokens)


# Peak Hour Analysis Page
@app.route('/peak-hours')
def peak_hours():

    conn = sqlite3.connect("tokens.db")
    cursor = conn.cursor()

    cursor.execute("""
        SELECT substr(created_at, 1, 2) AS hour,
               COUNT(*) AS total
        FROM tokens
        GROUP BY hour
        ORDER BY total DESC
    """)

    results = cursor.fetchall()
    conn.close()

    peak_data = []

    for hour, total in results:
        time_label = datetime.strptime(
            hour, "%H"
        ).strftime("%I %p")

        peak_data.append({
            "time": time_label,
            "total": total
        })

    return render_template(
        'peak_hours.html',
        peak_data=peak_data
    )

# Update Office Status
@app.route('/update-office-status', methods=['POST'])
def update_office_status():

    status = request.form.get('status')

    if status == 'closed':
        save_office_status(True)

    elif status == 'open':
        save_office_status(False)

    return redirect('/admin')
# Run application
# Admin Dashboard
@app.route('/admin')
def admin():

    today = date.today().isoformat()

    conn = sqlite3.connect("tokens.db")
    cursor = conn.cursor()

    # Total tokens today
    cursor.execute(
        "SELECT COUNT(*) FROM tokens WHERE token_date = ?",
        (today,)
    )
    total_tokens = cursor.fetchone()[0]

    # Remaining tokens today
    remaining_tokens = max(0, DAILY_LIMIT - total_tokens)
    #calculate token usage percentage
    token_percentage=min(100,(total_tokens / DAILY_LIMIT) * 100)

    # Service-wise token count
    cursor.execute("""
        SELECT service, COUNT(*)
        FROM tokens
        WHERE token_date = ?
        GROUP BY service
    """, (today,))

    service_data = cursor.fetchall()

    # Peak hour analysis
    cursor.execute("""
        SELECT substr(created_at, 1, 2), COUNT(*)
        FROM tokens
        WHERE token_date = ?
        GROUP BY substr(created_at, 1, 2)
        ORDER BY COUNT(*) DESC
    """, (today,))

    results = cursor.fetchall()
    conn.close()

    peak_data = []

    for hour, total in results:
        time_label = datetime.strptime(
            hour, "%H"
        ).strftime("%I %p")

        peak_data.append({
            "time": time_label,
            "total": total
        })

    office_status = "Closed" if get_office_status() else "Open"

    return render_template(
        'admin.html',
        total_tokens=total_tokens,
        service_data=service_data,
        peak_data=peak_data,
        office_status=office_status,
        daily_limit=DAILY_LIMIT,
        remaining_tokens=remaining_tokens,
        token_percentage=token_percentage
    )
if __name__ == '__main__':
    create_database()
    app.run(debug=True)
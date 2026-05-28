import os
from flask import Flask, render_template, request, jsonify, redirect, url_for, flash, send_file
from models import db, Customer, Subscription, Bill, SocialPost, ChatMessage, User, SocialConnection, UserSettings, BankAccount
from datetime import datetime, timedelta
import random
import threading
import time
from flask_apscheduler import APScheduler
from flask_login import LoginManager, login_user, login_required, logout_user, current_user
from flask_bcrypt import Bcrypt
from fpdf import FPDF
import openai
import requests
import tweepy
from io import BytesIO
import logging
try:
    from twilio.rest import Client as TwilioClient
    TWILIO_AVAILABLE = True
except ImportError:
    TWILIO_AVAILABLE = False

from dotenv import load_dotenv
from flask_wtf.csrf import CSRFProtect
from cryptography.fernet import Fernet

# Load environment variables from .env
load_dotenv()

# Configure logging
logging.basicConfig(filename='app.log', level=logging.INFO, 
                    format='%(asctime)s - %(levelname)s - %(message)s')

app = Flask(__name__)

class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "autotracker-secret")
    SQLALCHEMY_DATABASE_URI = os.environ.get("DATABASE_URL", "sqlite:///autotracker.db")
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    
    # Twitter API Credentials
    TWITTER_API_KEY = os.environ.get("TWITTER_API_KEY")
    TWITTER_API_SECRET = os.environ.get("TWITTER_API_SECRET")
    TWITTER_ACCESS_TOKEN = os.environ.get("TWITTER_ACCESS_TOKEN")
    TWITTER_ACCESS_TOKEN_SECRET = os.environ.get("TWITTER_ACCESS_TOKEN_SECRET")

    # Twilio WhatsApp Credentials
    TWILIO_ACCOUNT_SID = os.environ.get("TWILIO_ACCOUNT_SID")
    TWILIO_AUTH_TOKEN = os.environ.get("TWILIO_AUTH_TOKEN")
    TWILIO_WHATSAPP_NUMBER = os.environ.get("TWILIO_WHATSAPP_NUMBER", 'whatsapp:+13512137374')

    # Encryption key for social secrets
    ENCRYPTION_KEY = os.environ.get("ENCRYPTION_KEY", "").strip()
    
    # Unified Social Post API
    AYRSHARE_API_KEY = os.environ.get("AYRSHARE_API_KEY", "").strip()

app.config.from_object(Config)
csrf = CSRFProtect(app)
db.init_app(app)
bcrypt = Bcrypt(app)

# Initialize Scheduler
scheduler = APScheduler()
scheduler.init_app(app)
scheduler.start()

# Encryption Helper
fernet = Fernet(app.config['ENCRYPTION_KEY'].encode()) if app.config['ENCRYPTION_KEY'] else None

def encrypt_val(val):
    if not val or not fernet: return val
    return fernet.encrypt(val.encode()).decode()

def decrypt_val(val):
    if not val or not fernet: return val
    try:
        return fernet.decrypt(val.encode()).decode()
    except:
        return val # Fallback for old plaintext data
login_manager = LoginManager(app)
login_manager.login_view = 'login'

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# SQLite Retry Decorator to prevent "Database is locked"
def db_retry(func):
    def wrapper(*args, **kwargs):
        retries = 5
        while retries > 0:
            try:
                return func(*args, **kwargs)
            except Exception as e:
                if 'locked' in str(e).lower() and retries > 1:
                    time.sleep(1)
                    retries -= 1
                    continue
                raise e
    return wrapper

# --- Background Scheduler ---
def run_schedule():
    while True:
        schedule.run_pending()
        time.sleep(60)

@db_retry
def post_to_social_media(post_id=None):
    with app.app_context():
        if post_id:
            posts = [SocialPost.query.get(post_id)]
        else:
            # Fallback/Safety Check: find anything that missed its window
            now = datetime.now()
            posts = SocialPost.query.filter(SocialPost.status == 'Scheduled', SocialPost.scheduled_time <= now).all()
        
        for post in [p for p in posts if p]:
            # Try to post via real API
            conn = SocialConnection.query.filter_by(user_id=post.user_id, platform=post.platform, is_connected=True).first()
            
            # Priority 1: User-entered Ayrshare Key (no access token), Priority 2: Global Ayrshare Key
            conn_ayrshare = conn.api_key if (conn and not conn.access_token) else None
            global_ayrshare = app.config.get('AYRSHARE_API_KEY')
            
            ayrshare_key = conn_ayrshare or global_ayrshare
            
            if ayrshare_key and len(ayrshare_key) > 20:
                try:
                    import requests
                    headers = {'Authorization': f'Bearer {ayrshare_key}', 'Content-Type': 'application/json'}
                    plat = post.platform.lower()
                    if plat == 'twitter / x' or plat == 'twitter': plat = 'twitter'
                    
                    payload = {'post': post.content, 'platforms': [plat]}
                    r = requests.post("https://app.ayrshare.com/api/post", json=payload, headers=headers)
                    res = r.json()
                    
                    if r.status_code == 200 and res.get('status') == 'success':
                        post.status = 'Posted'
                        post.error_message = None
                        print(f"✅ REAL Ayrshare Post: {post.content} to {plat}")
                        logging.info(f"Successfully posted via Ayrshare: {post.content}")
                    else:
                        post.status = 'Failed'
                        post.error_message = res.get('message', 'Ayrshare API Error')
                        logging.error(f"Ayrshare Post Failed: {res}")
                except Exception as e:
                    post.status = 'Failed'
                    post.error_message = f"API Error: {str(e)}"
                    logging.error(f"Ayrshare Post Failed: {e}", exc_info=True)
            elif conn and post.platform == 'Twitter' and conn.api_key and conn.access_token:
                try:
                    import tweepy
                    client = tweepy.Client(
                        consumer_key=conn.api_key,
                        consumer_secret=decrypt_val(conn.api_secret),
                        access_token=decrypt_val(conn.access_token),
                        access_token_secret=decrypt_val(conn.access_token_secret)
                    )
                    client.create_tweet(text=post.content)
                    post.status = 'Posted'
                    post.error_message = None
                    print(f"✅ REAL Tweet Posted: {post.content}")
                    logging.info(f"Successfully posted to Twitter: {post.content}")
                except Exception as e:
                    post.status = 'Failed'
                    err_msg = str(e)
                    if "402" in err_msg or "credits" in err_msg:
                        post.error_message = "Twitter API: Payment Required / No Credits (Free tier limit)"
                    else:
                        post.error_message = err_msg
                    print(f"❌ Tweet Failed: {e}")
                    logging.error(f"Twitter Post Failed: {e}", exc_info=True)
            else:
                # Mock API Fallback with realistic delay to simulate network requests
                import time
                time.sleep(1.5)
                # Ensure the failure is not 100%, but for realism let's say mostly it passes, maybe check content length
                if len(post.content) > 500:
                    post.status = 'Failed'
                    post.error_message = "Platform API Error: Content exceeds allowed length"
                else:
                    post.status = 'Posted'
                    post.error_message = None
                print(f"Demo Post: {post.content} to {post.platform}")
        
        db.session.commit()


# Background job to catch anything the event-scheduler missed (e.g. server was down)
@scheduler.task('interval', id='periodic_post_check', minutes=5)
def periodic_post_check():
    post_to_social_media()


# --- Startup DB Migration (safe: adds columns if missing) ---
def run_migrations():
    """Add new columns to existing DB without requiring a full reset."""
    import sqlite3
    # Flask stores DBs in instance/ subfolder by default
    instance_db = os.path.join(app.root_path, 'instance', 'autotracker.db')
    root_db     = os.path.join(app.root_path, 'autotracker.db')
    db_path = instance_db if os.path.exists(instance_db) else root_db
    if not os.path.exists(db_path):
        return  # fresh DB — create_all handles schema
    try:
        conn = sqlite3.connect(db_path)
        cur  = conn.cursor()
        cur.execute("PRAGMA table_info(customer)")
        cols = [row[1] for row in cur.fetchall()]
        if 'user_id' not in cols:
            cur.execute("ALTER TABLE customer ADD COLUMN user_id INTEGER REFERENCES user(id)")
            conn.commit()
            logging.info("Migration: added user_id column to customer table")
        if 'whatsapp_number' not in cols:
            cur.execute("ALTER TABLE customer ADD COLUMN whatsapp_number VARCHAR(20)")
            conn.commit()
            logging.info("Migration: added whatsapp_number column to customer table")
        
        cur.execute("PRAGMA table_info(social_post)")
        social_cols = [row[1] for row in cur.fetchall()]
        if 'user_id' not in social_cols:
            cur.execute("ALTER TABLE social_post ADD COLUMN user_id INTEGER REFERENCES user(id)")
            conn.commit()
            logging.info("Migration: added user_id column to social_post table")
        
        # Data Fix: Ensure existing posts are owned by User 1 (admin) if user_id is null
        cur.execute("UPDATE social_post SET user_id = 1 WHERE user_id IS NULL")
        conn.commit()

        if 'error_message' not in social_cols:
            cur.execute("ALTER TABLE social_post ADD COLUMN error_message TEXT")
            conn.commit()
            logging.info("Migration: added error_message column to social_post table")

        # Add auto_pay and bank_account_id to bill
        cur.execute("PRAGMA table_info(bill)")
        bill_cols = [row[1] for row in cur.fetchall()]
        if 'auto_pay' not in bill_cols:
            cur.execute("ALTER TABLE bill ADD COLUMN auto_pay BOOLEAN DEFAULT 0")
            conn.commit()
            logging.info("Migration: added auto_pay column to bill table")
        if 'bank_account_id' not in bill_cols:
            cur.execute("ALTER TABLE bill ADD COLUMN bank_account_id INTEGER REFERENCES bank_account(id)")
            conn.commit()
            logging.info("Migration: added bank_account_id column to bill table")

        # Add auto_pay and bank_account_id to subscription
        cur.execute("PRAGMA table_info(subscription)")
        sub_cols = [row[1] for row in cur.fetchall()]
        if 'auto_pay' not in sub_cols:
            cur.execute("ALTER TABLE subscription ADD COLUMN auto_pay BOOLEAN DEFAULT 0")
            conn.commit()
            logging.info("Migration: added auto_pay column to subscription table")
        if 'bank_account_id' not in sub_cols:
            cur.execute("ALTER TABLE subscription ADD COLUMN bank_account_id INTEGER REFERENCES bank_account(id)")
            conn.commit()
            logging.info("Migration: added bank_account_id column to subscription table")

        # Update bank_account columns
        cur.execute("PRAGMA table_info(bank_account)")
        acc_cols = [row[1] for row in cur.fetchall()]
        if 'platform' not in acc_cols:
            cur.execute("ALTER TABLE bank_account ADD COLUMN platform VARCHAR(50)")
        if 'account_number' not in acc_cols:
            cur.execute("ALTER TABLE bank_account ADD COLUMN account_number VARCHAR(50)")
        if 'last_synced' not in acc_cols:
            cur.execute("ALTER TABLE bank_account ADD COLUMN last_synced DATETIME")
        conn.commit()
        
        conn.close()
    except Exception as e:
        logging.warning(f"Migration warning: {e}")


# Helper function to seed data
def seed_data():
    if User.query.first():
        return

    # Create Admin User
    hashed_pw = bcrypt.generate_password_hash('password').decode('utf-8')
    admin = User(username='admin', password_hash=hashed_pw)
    db.session.add(admin)
    db.session.flush()  # Get admin.id before commit

    # Create Customers (owned by admin)
    c1 = Customer(user_id=admin.id, name="John Doe", email="john@example.com", phone="555-0101", status="Active", address="123 tech lane")
    c2 = Customer(user_id=admin.id, name="Sarah Smith", email="sarah@global.com", phone="555-0202", status="Lead", address="456 corporate blvd")
    c3 = Customer(user_id=admin.id, name="TechCorp Inc", email="billing@techcorp.com", phone="555-0900", status="Active", address="888 innovation way")

    db.session.add_all([c1, c2, c3])
    db.session.flush()

    # Create Subscriptions
    s1 = Subscription(name="Cloud Hosting", cost=49.99, next_renewal=datetime.now() + timedelta(days=5), customer_id=c1.id)
    s2 = Subscription(name="CRM Pro", cost=120.00, next_renewal=datetime.now() + timedelta(days=2), customer_id=c3.id)
    s3 = Subscription(name="Email API", cost=15.00, next_renewal=datetime.now() + timedelta(days=12), customer_id=c1.id)

    db.session.add_all([s1, s2, s3])

    # Create Bills
    b1 = Bill(amount=1240.00, due_date=datetime.now(), status="Paid", category="Business", customer_id=c1.id)
    b2 = Bill(amount=450.00, due_date=datetime.now() + timedelta(days=1), status="Unpaid", category="Services", customer_id=c3.id)
    b3 = Bill(amount=85.00, due_date=datetime.now() + timedelta(days=3), status="Unpaid", category="Utility", customer_id=c1.id)

    db.session.add_all([b1, b2, b3])

    # Create Chat Messages
    msg1 = ChatMessage(customer_id=c1.id, message="Hi, I have a question about my bill.", sender="user", timestamp=datetime.now() - timedelta(minutes=30))
    msg2 = ChatMessage(customer_id=c1.id, message="Sure, I can help with that. What's the issue?", sender="support", timestamp=datetime.now() - timedelta(minutes=28))

    db.session.add_all([msg1, msg2])
    db.session.commit()

# --- Auth Routes ---
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        user = User.query.filter_by(username=username).first()
        if user and bcrypt.check_password_hash(user.password_hash, password):
            login_user(user)
            return redirect(url_for('dashboard'))
        else:
            flash('Login Failed. Check username and password')
    return render_template('login.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        hashed_pw = bcrypt.generate_password_hash(password).decode('utf-8')
        user = User(username=username, password_hash=hashed_pw)
        db.session.add(user)
        try:
            db.session.commit()
            login_user(user)
            return redirect(url_for('dashboard'))
        except:
            flash('Username already exists')
    return render_template('register.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('login'))

# --- Main Routes ---
@app.route('/')
@login_required
def dashboard():
    uid = current_user.id
    # Only aggregate data owned by this user's customers
    my_customer_ids = [c.id for c in Customer.query.filter_by(user_id=uid).all()]
    stats = {
        "total_subs": Subscription.query.filter(Subscription.customer_id.in_(my_customer_ids)).count(),
        "paid_today": sum(b.amount for b in Bill.query.filter(Bill.customer_id.in_(my_customer_ids), Bill.status=="Paid").all()),
        "upcoming_renewals": Subscription.query.filter(
            Subscription.customer_id.in_(my_customer_ids),
            Subscription.next_renewal <= datetime.now() + timedelta(days=7)
        ).count(),
        "new_leads": Customer.query.filter_by(user_id=uid, status="Lead").count()
    }
    recent_tasks = SocialPost.query.filter_by(user_id=uid).order_by(SocialPost.scheduled_time.desc()).limit(5).all()
    return render_template('dashboard.html', stats=stats, recent_tasks=recent_tasks)

@app.route('/crm')
@login_required
def crm_view():
    logging.info(f"CRM view accessed by User ID: {current_user.id}")
    customers = Customer.query.filter_by(user_id=current_user.id).all()
    logging.info(f"Found {len(customers)} customers for User ID: {current_user.id}")
    customers_data = [{
        "id": c.id,
        "name": c.name,
        "email": c.email,
        "phone": c.phone,
        "status": c.status,
        "address": c.address
    } for c in customers]
    return render_template('crm.html', customers=customers_data)

@app.route('/subscriptions')
@login_required
def subscriptions_view():
    uid = current_user.id
    customers = Customer.query.filter_by(user_id=uid).all()
    my_ids = [c.id for c in customers]
    subs = Subscription.query.filter(Subscription.customer_id.in_(my_ids)).all()
    accounts = BankAccount.query.filter_by(user_id=uid).all()
    return render_template('subscriptions.html', subs=subs, accounts=accounts, customers=customers)

@app.route('/bills')
@login_required
def bills_view():
    uid = current_user.id
    customers = Customer.query.filter_by(user_id=uid).all()
    my_ids = [c.id for c in customers]
    bills = Bill.query.filter(Bill.customer_id.in_(my_ids)).all()
    accounts = BankAccount.query.filter_by(user_id=uid).all()
    return render_template('bills.html', bills=bills, now=datetime.now(), accounts=accounts, customers=customers)

@app.route('/social')
@login_required
def social_view():
    posts = SocialPost.query.filter_by(user_id=current_user.id).order_by(SocialPost.scheduled_time).all()
    return render_template('social.html', posts=posts)

@app.route('/chat')
@login_required
def chat_view():
    logging.info(f"Chat view accessed by User ID: {current_user.id} ({current_user.username})")
    customers = Customer.query.filter_by(user_id=current_user.id).all()
    logging.info(f"Found {len(customers)} customers for User ID: {current_user.id}")
    twilio_config = {
        'sid': app.config.get('TWILIO_ACCOUNT_SID'),
        'token': app.config.get('TWILIO_AUTH_TOKEN'),
        'number': app.config.get('TWILIO_WHATSAPP_NUMBER')
    }
    return render_template('chat.html', customers=customers, twilio_config=twilio_config)

@app.route('/leads')
@login_required
def leads_view():
    return render_template('business_search.html')

@app.route('/banking')
@login_required
def banking_view():
    accounts = BankAccount.query.filter_by(user_id=current_user.id).all()
    return render_template('banking.html', accounts=accounts)

# --- API Routes ---

# ... (Existing CRM Routes) ...
@app.route('/api/customers/add', methods=['POST'])
@login_required
def add_customer():
    data = request.json
    try:
        new_c = Customer(
            user_id=current_user.id,
            name=data['name'],
            email=data['email'],
            phone=data['phone'],
            whatsapp_number=data.get('whatsapp_number', ''),
            status=data.get('status', 'Active'),
            address=data.get('address', '')
        )
        db.session.add(new_c)
        db.session.commit()
        return jsonify({"success": True})
    except Exception as e:
        db.session.rollback()
        logging.error(f"Error adding customer: {e}")
        return jsonify({"error": str(e)}), 400

@app.route('/api/customers/<int:id>/update', methods=['POST'])
@login_required
def update_customer(id):
    c = Customer.query.get_or_404(id)
    if c.user_id != current_user.id:
        return jsonify({"error": "Unauthorized"}), 403
    data = request.json
    try:
        c.name = data.get('name', c.name)
        c.email = data.get('email', c.email)
        c.phone = data.get('phone', c.phone)
        c.whatsapp_number = data.get('whatsapp_number', c.whatsapp_number)
        c.status = data.get('status', c.status)
        c.address = data.get('address', c.address)
        db.session.commit()
        return jsonify({"success": True})
    except Exception as e:
        db.session.rollback()
        logging.error(f"Error updating customer {id}: {e}")
        return jsonify({"error": str(e)}), 400

@app.route('/api/customers/<int:id>/delete', methods=['POST'])
@login_required
def delete_customer(id):
    c = Customer.query.get_or_404(id)
    if c.user_id != current_user.id:
        return jsonify({"error": "Unauthorized"}), 403
    db.session.delete(c)
    db.session.commit()
    return jsonify({"success": True})

@app.route('/api/customers/search')
@login_required
def search_customers():
    query = request.args.get('q', '')
    customers = Customer.query.filter(
        Customer.user_id == current_user.id,
        Customer.name.ilike(f'%{query}%')
    ).all()
    return jsonify([{
        "id": c.id,
        "name": c.name,
        "status": c.status,
        "email": c.email,
        "phone": c.phone
    } for c in customers])

# --- Subscriptions API ---
@app.route('/api/subs/add', methods=['POST'])
@login_required
def add_sub():
    data = request.json
    try:
        next_renewal = datetime.strptime(data['next_renewal'], '%Y-%m-%d')
    except:
        return jsonify({"error": "Invalid date"}), 400
        
    customer = Customer.query.get_or_404(data['customer_id'])
    if customer.user_id != current_user.id:
        return jsonify({"error": "Unauthorized"}), 403

    sub = Subscription(
        name=data['name'],
        cost=float(data['cost']),
        next_renewal=next_renewal,
        customer_id=data['customer_id']
    )
    db.session.add(sub)
    db.session.commit()
    return jsonify({"success": True})

@app.route('/api/subs/<int:id>/delete', methods=['POST'])
@login_required
def delete_sub(id):
    s = Subscription.query.get_or_404(id)
    if s.customer.user_id != current_user.id:
        return jsonify({"error": "Unauthorized"}), 403
    db.session.delete(s)
    db.session.commit()
    return jsonify({"success": True})

# --- Bills API ---
@app.route('/api/bills/add', methods=['POST'])
@login_required
def add_bill():
    data = request.json
    try:
        due_date = datetime.strptime(data['due_date'], '%Y-%m-%d')
    except:
        return jsonify({"error": "Invalid date"}), 400
        
    customer = Customer.query.get_or_404(data['customer_id'])
    if customer.user_id != current_user.id:
        return jsonify({"error": "Unauthorized"}), 403

    bill = Bill(
        amount=float(data['amount']),
        due_date=due_date,
        status='Unpaid',
        category=data.get('category', 'Utility'),
        customer_id=data['customer_id']
    )
    db.session.add(bill)
    db.session.commit()
    return jsonify({"success": True})

@app.route('/api/bills/<int:id>/pay', methods=['POST'])
@login_required
def pay_bill(id):
    bill = Bill.query.get_or_404(id)
    if bill.customer.user_id != current_user.id:
        return jsonify({"error": "Unauthorized"}), 403
    bill.status = 'Paid'
    db.session.commit()
    return jsonify({"success": True})

@app.route('/api/bills/<int:id>/delete', methods=['POST'])
@login_required
def delete_bill(id):
    b = Bill.query.get_or_404(id)
    if b.customer.user_id != current_user.id:
        return jsonify({"error": "Unauthorized"}), 403
    db.session.delete(b)
    db.session.commit()
    return jsonify({"success": True})

@app.route('/api/bills/report/pdf')
@login_required
def generate_bill_report():
    my_ids = [c.id for c in Customer.query.filter_by(user_id=current_user.id).all()]
    bills = Bill.query.filter(Bill.customer_id.in_(my_ids)).all()
    
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Arial", size=12)
    pdf.cell(200, 10, txt="Monthly Bill Report", ln=1, align="C")
    
    pdf.cell(200, 10, txt=f"Generated on: {datetime.now().strftime('%Y-%m-%d')}", ln=1, align="L")
    pdf.ln(10)
    
    # Header
    pdf.set_font("Arial", 'B', 10)
    pdf.cell(40, 10, "Category", 1)
    pdf.cell(40, 10, "Amount", 1)
    pdf.cell(40, 10, "Due Date", 1)
    pdf.cell(40, 10, "Status", 1)
    pdf.ln()
    
    # Rows
    pdf.set_font("Arial", size=10)
    for bill in bills:
        pdf.cell(40, 10, bill.category, 1)
        pdf.cell(40, 10, f"Rs. {bill.amount:.2f}", 1)
        pdf.cell(40, 10, bill.due_date.strftime('%Y-%m-%d'), 1)
        pdf.cell(40, 10, bill.status, 1)
        pdf.ln()
        
        pdf.cell(40, 10, bill.status, 1)
        pdf.ln()
        
    try:
        # Use a more robust way to generate PDF with Unicode support if possible
        # For now, ensure we don't crash on standard symbols by replacing them if latin-1 fails
        pdf_content = pdf.output(dest='S')
        if isinstance(pdf_content, str):
            pdf_content = pdf_content.encode('latin-1', 'replace')
        return send_file(BytesIO(pdf_content), download_name='bill_report.pdf', as_attachment=True)
    except Exception as e:
        print(f"PDF Error: {e}")
        return jsonify({"error": "Failed to generate PDF"}), 500

# --- Social API ---
@app.route('/api/social/connect/<platform>', methods=['POST'])
@login_required
def connect_social(platform):
    data = request.json or {}
    
    # For Twitter, auto-fill from config if not provided
    if platform == 'Twitter':
        api_key = data.get('api_key') or app.config.get('TWITTER_API_KEY')
        api_secret = data.get('api_secret') or app.config.get('TWITTER_API_SECRET')
        access_token = data.get('access_token') or app.config.get('TWITTER_ACCESS_TOKEN')
        access_token_secret = data.get('access_token_secret') or app.config.get('TWITTER_ACCESS_TOKEN_SECRET')
    else:
        api_key = data.get('api_key')
        api_secret = data.get('api_secret')
        access_token = data.get('access_token')
        access_token_secret = data.get('access_token_secret')
    
    conn = SocialConnection.query.filter_by(user_id=current_user.id, platform=platform).first()
    if not conn:
        conn = SocialConnection(user_id=current_user.id, platform=platform)
        db.session.add(conn)
    
    conn.is_connected = True
    conn.api_key = api_key
    conn.api_secret = encrypt_val(api_secret)
    conn.access_token = encrypt_val(access_token)
    conn.access_token_secret = encrypt_val(access_token_secret)
    
    # Verify Ayrshare or Twitter connection
    if api_key:
        if not access_token: # Treat as Ayrshare Key
            try:
                import requests
                headers = {'Authorization': f'Bearer {api_key}'}
                r = requests.get("https://app.ayrshare.com/api/profiles", headers=headers)
                if r.status_code == 200:
                    db.session.commit()
                    return jsonify({"success": True, "status": "Connected", "username": "Ayrshare Linked"})
                else:
                    db.session.rollback()
                    return jsonify({"success": False, "error": r.json().get('message', 'Invalid Ayrshare API Key')}), 400
            except Exception as e:
                db.session.rollback()
                return jsonify({"success": False, "error": f"API Request Failed: {str(e)}"}), 400
        elif platform == 'Twitter':
            try:
                import tweepy
                client = tweepy.Client(
                    consumer_key=api_key,
                    consumer_secret=api_secret,
                    access_token=access_token,
                    access_token_secret=access_token_secret
                )
                me = client.get_me()
                db.session.commit()
                return jsonify({"success": True, "status": "Connected", "username": me.data.username})
            except Exception as e:
                db.session.rollback()
                return jsonify({"success": False, "error": f"Twitter auth failed: {str(e)}"}), 400
    
    db.session.commit()
    return jsonify({"success": True, "status": "Connected"})

@app.route('/api/social/status')
@login_required
def social_status():
    conns = SocialConnection.query.filter_by(user_id=current_user.id).all()
    return jsonify({c.platform: c.is_connected for c in conns})

@app.route('/api/social/posts/status')
@login_required
def social_posts_status():
    posts = SocialPost.query.filter_by(user_id=current_user.id).all()
    return jsonify([{
        "id": p.id,
        "status": p.status,
        "error_message": p.error_message
    } for p in posts])

@app.route('/api/social/posts', methods=['POST'])
@login_required
def create_post():
    data = request.json
    
    # Check connection
    conn = SocialConnection.query.filter_by(user_id=current_user.id, platform=data['platform']).first()
    if not conn or not conn.is_connected:
         return jsonify({"error": f"Please connect {data['platform']} account first."}), 400

    try:
        scheduled_time = datetime.strptime(data['scheduled_time'], '%Y-%m-%dT%H:%M')
    except ValueError:
        return jsonify({"error": "Invalid date format"}), 400
        
    post = SocialPost(
        user_id=current_user.id,
        platform=data['platform'],
        content=data['content'],
        scheduled_time=scheduled_time,
        status='Scheduled'
    )
    db.session.add(post)
    db.session.commit()

    # Dynamic Schedule: Run exactly at time
    scheduler.add_job(
        id=f'post_{post.id}',
        func=post_to_social_media,
        trigger='date',
        run_date=scheduled_time,
        args=[post.id],
        misfire_grace_time=3600
    )

    return jsonify({"success": True, "id": post.id})

@app.route('/api/social/posts/<int:id>/update', methods=['POST'])
@login_required
def update_post(id):
    post = SocialPost.query.get_or_404(id)
    if post.user_id != current_user.id:
        return jsonify({"error": "Unauthorized"}), 403
    if post.status == 'Posted':
        return jsonify({"error": "Cannot edit a posted item."}), 400
        
    data = request.json
    try:
        if 'scheduled_time' in data:
            post.scheduled_time = datetime.strptime(data['scheduled_time'], '%Y-%m-%dT%H:%M')
        if 'content' in data:
            post.content = data['content']
        post.status = 'Scheduled' # Reset to scheduled if it was Failed
        db.session.commit()

        # Update Schedule
        try:
            scheduler.remove_job(f'post_{post.id}')
        except:
            pass
            
        scheduler.add_job(
            id=f'post_{post.id}',
            func=post_to_social_media,
            trigger='date',
            run_date=post.scheduled_time,
            args=[post.id],
            misfire_grace_time=3600
        )

        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"error": str(e)}), 400

@app.route('/api/social/posts/<int:id>/delete', methods=['POST'])
@login_required
def delete_post(id):
    post = SocialPost.query.get_or_404(id)
    if post.user_id != current_user.id:
        logging.warning(f"Unauthorized delete attempt for post {id} by user {current_user.id}")
        return jsonify({"error": "Unauthorized"}), 403
    if post.status == 'Posted':
        return jsonify({"error": "Cannot delete a posted item."}), 400
        
    db.session.delete(post)
    db.session.commit()
    return jsonify({"success": True})

# --- AI Chat API ---
@app.route('/api/chat/ai-suggest', methods=['POST'])
@login_required
def ai_suggest():
    data = request.json
    customer_id = data.get('customer_id')

    customer = Customer.query.get_or_404(customer_id)
    if customer.user_id != current_user.id:
        return jsonify({"reply": "Unauthorized"}), 403

    # Get last customer message for context
    last_msg = ChatMessage.query.filter_by(customer_id=customer_id, sender='user')\
        .order_by(ChatMessage.timestamp.desc()).first()

    trigger = last_msg.message if last_msg else "hello"

    # Use the same AI chatbot engine as the WhatsApp bot
    suggested_reply = generate_ai_reply(customer, trigger)
    return jsonify({"reply": suggested_reply})

@app.route('/api/chat/<int:customer_id>')
@login_required
def get_chat(customer_id):
    customer = Customer.query.get_or_404(customer_id)
    if customer.user_id != current_user.id:
        return jsonify({"error": "Unauthorized"}), 403
    messages = ChatMessage.query.filter_by(customer_id=customer_id).order_by(ChatMessage.timestamp).all()
    return jsonify([{
        "message": m.message,
        "sender": m.sender,
        "timestamp": m.timestamp.strftime('%H:%M')
    } for m in messages])

@app.route('/demo/customer/<int:customer_id>')
def customer_demo_portal(customer_id):
    customer = Customer.query.get_or_404(customer_id)
    return render_template('customer_chat.html', customer=customer)

@app.route('/api/chat/<int:customer_id>/send', methods=['POST'])
def send_chat(customer_id):
    # For demo purposes, we allow sending without login if it's from the customer view
    # In a real app, this would use token-based auth for customers
    data = request.json
    message_text = data['message']
    sender = data.get('sender', 'support')

    customer = Customer.query.get_or_404(customer_id)
    # Check ownership ONLY if sender is support (authenticated user)
    if sender == 'support':
        if not current_user.is_authenticated or customer.user_id != current_user.id:
            return jsonify({"error": "Unauthorized"}), 403

    msg = ChatMessage(
        customer_id=customer_id,
        message=message_text,
        sender=sender,
        timestamp=datetime.now()
    )
    db.session.add(msg)
    db.session.commit()

    # --- Auto-Reply Logic for Demo ---
    if sender == 'user':
        # Simulate AI thinking and reply automatically
        ai_reply = generate_ai_reply(customer, message_text)
        db.session.add(ChatMessage(
            customer_id=customer_id,
            message=f"🤖 Chatbot: {ai_reply}",
            sender='support',
            timestamp=datetime.now() + timedelta(seconds=1)
        ))
        db.session.commit()

    # --- Send via WhatsApp if customer has a phone number ---
    if sender == 'support' and TWILIO_AVAILABLE:
        sid = app.config.get('TWILIO_ACCOUNT_SID')
        token = app.config.get('TWILIO_AUTH_TOKEN')
        from_number = app.config.get('TWILIO_WHATSAPP_NUMBER')
        if sid and token:
            whatsapp_phone = customer.whatsapp_number or customer.phone
            if whatsapp_phone:
                # Normalize phone: ensure it starts with +
                phone = whatsapp_phone.strip().replace(' ', '')
                if not phone.startswith('+'):
                    phone = '+' + phone
                try:
                    twilio_client = TwilioClient(sid, token)
                    twilio_client.messages.create(
                        body=message_text,
                        from_=from_number,
                        to=f'whatsapp:{phone}'
                    )
                    logging.info(f"WhatsApp sent to {phone}: {message_text}")
                except Exception as e:
                    logging.error(f"WhatsApp send failed: {e}")
                    # Don't fail the request — message is saved in-app regardless

    return jsonify({"success": True, "whatsapp": TWILIO_AVAILABLE})


# --- AI Chatbot Engine ---
def generate_ai_reply(customer, message):
    """Smart AI chatbot: detects intent from the message and responds using real customer data."""
    msg = message.lower().strip()
    name = customer.name.split()[0]

    # Greeting
    if any(w in msg for w in ['hi', 'hello', 'hey', 'helo', 'good morning', 'good evening', 'namaste', 'hii', 'hiya']):
        bills = Bill.query.filter_by(customer_id=customer.id, status='Unpaid').count()
        subs  = Subscription.query.filter_by(customer_id=customer.id).count()
        return (f"Hello {name}! \U0001f44b Welcome to AutoTracker Support.\n\n"
                f"You have *{subs} active subscription(s)* and *{bills} unpaid bill(s)*.\n\n"
                f"How can I help? Reply:\n"
                f"\U0001f4c4 *BILLS* \u2013 View bills\n"
                f"\U0001f4e6 *SUBSCRIPTIONS* \u2013 View plans\n"
                f"\U0001f4b0 *PAY* \u2013 Payment info\n"
                f"\U0001f4ca *STATUS* \u2013 Account overview\n"
                f"\U0001f198 *HELP* \u2013 All options")

    # Bills
    if any(w in msg for w in ['bill', 'bills', 'invoice', 'amount due', 'outstanding', 'payment due']):
        bills = Bill.query.filter_by(customer_id=customer.id).all()
        if not bills:
            return f"Hi {name}, you have no bills on record \u2705"
        unpaid = [b for b in bills if b.status == 'Unpaid']
        paid   = [b for b in bills if b.status == 'Paid']
        reply  = f"\U0001f4c4 *Bills for {name}:*\n\n"
        if unpaid:
            reply += "*Unpaid:*\n"
            for b in unpaid:
                reply += f"\u2022 \u20b9{b.amount:.2f} \u2013 {b.category} (Due: {b.due_date.strftime('%d %b %Y')})\n"
        if paid:
            reply += f"\n\u2705 *{len(paid)} bill(s) paid.*"
        reply += "\n\nReply *PAY* for payment instructions."
        return reply

    # Subscriptions
    if any(w in msg for w in ['subscription', 'subscriptions', 'plan', 'plans', 'renewal', 'service']):
        subs = Subscription.query.filter_by(customer_id=customer.id).all()
        if not subs:
            return f"Hi {name}, you have no active subscriptions. Contact us to get started \U0001f680"
        reply = f"\U0001f4e6 *Your Subscriptions, {name}:*\n\n"
        for s in subs:
            days_left = (s.next_renewal - datetime.now()).days
            icon = "\u26a0\ufe0f" if days_left <= 5 else "\u2705"
            reply += f"{icon} *{s.name}* \u2013 \u20b9{s.cost:.2f}/mo\n   Renews in {days_left} day(s)\n\n"
        return reply.strip()

    # Payment
    if any(w in msg for w in ['pay', 'payment', 'how to pay', 'upi', 'bank', 'transfer', 'paytm', 'gpay', 'phonepay']):
        total_due = sum(b.amount for b in Bill.query.filter_by(customer_id=customer.id, status='Unpaid').all())
        return (f"\U0001f4b0 *Payment Info for {name}:*\n\n"
                f"Total Outstanding: *\u20b9{total_due:.2f}*\n\n"
                f"Payment options:\n"
                f"\u2022 UPI / GPay / PhonePe\n"
                f"\u2022 Bank Transfer\n"
                f"\u2022 Contact our billing team\n\n"
                f"Bills are updated within 24 hours after payment. \u2705")

    # Account Status
    if any(w in msg for w in ['status', 'account', 'my account', 'details', 'info', 'profile']):
        unpaid_bills = Bill.query.filter_by(customer_id=customer.id, status='Unpaid').all()
        total_due = sum(b.amount for b in unpaid_bills)
        subs_count = Subscription.query.filter_by(customer_id=customer.id).count()
        return (f"\U0001f4ca *Account Summary \u2013 {name}*\n\n"
                f"\U0001f4e7 {customer.email}\n"
                f"\U0001f4f1 {customer.phone}\n"
                f"\U0001f516 Status: {customer.status}\n"
                f"\U0001f4e6 Subscriptions: {subs_count}\n"
                f"\U0001f4b2 Unpaid Bills: {len(unpaid_bills)} (\u20b9{total_due:.2f} due)\n\n"
                f"Reply *HELP* to see more options.")

    # Renewal
    if any(w in msg for w in ['expire', 'expiry', 'renew', 'expiring', 'when']):
        subs = Subscription.query.filter_by(customer_id=customer.id).order_by(Subscription.next_renewal).all()
        if not subs:
            return f"No subscriptions expiring soon, {name}. \u2705"
        s = subs[0]
        days = (s.next_renewal - datetime.now()).days
        return (f"\u23f0 Next renewal:\n\n*{s.name}* \u2013 \u20b9{s.cost:.2f}\n"
                f"Due in *{days} day(s)* on {s.next_renewal.strftime('%d %b %Y')}")

    # Menu / Help
    if any(w in msg for w in ['help', 'support', 'options', 'menu', 'what can']):
        return (f"\U0001f198 *AutoTracker Bot Menu*\n\n"
                f"\U0001f4c4 *BILLS* \u2013 Your bills\n"
                f"\U0001f4e6 *SUBSCRIPTIONS* \u2013 Your plans\n"
                f"\U0001f4b0 *PAY* \u2013 How to pay\n"
                f"\U0001f4ca *STATUS* \u2013 Account info\n"
                f"\u23f0 *RENEW* \u2013 Upcoming renewals\n"
                f"\U0001f44b *HELLO* \u2013 Start over\n\n"
                f"For urgent help, contact us directly.")

    # Thanks
    if any(w in msg for w in ['thank', 'thanks', 'thankyou', 'ok', 'okay', 'got it', 'noted', 'great']):
        return f"You're welcome, {name}! \U0001f60a Anything else I can help with?"

    # Bye
    if any(w in msg for w in ['bye', 'goodbye', 'see you', 'later', 'done', 'no thanks', 'that\'s all']):
        return f"Goodbye {name}! \U0001f44b Have a great day. Message anytime."

    # --- Real OpenAI Fallback ---
    if app.config['OPENAI_API_KEY']:
        try:
            from openai import OpenAI
            client = OpenAI(api_key=app.config['OPENAI_API_KEY'])
            
            # Context for AI
            context = f"You are AutoTracker AI. The customer's name is {customer.name}. " \
                      f"They have {Subscription.query.filter_by(customer_id=customer.id).count()} subs. " \
                      f"Respond concisely to: {message}"
            
            response = client.chat.completions.create(
                model="gpt-3.5-turbo",
                messages=[{"role": "system", "content": context}],
                max_tokens=150
            )
            return response.choices[0].message.content.strip()
        except Exception as e:
            logging.error(f"OpenAI Error: {e}")

    # Final fallback
    return (f"Hi {name}, I'm here to help! \U0001f60a\n\n"
            f"You can ask me about your *bills*, *subscriptions*, or *payment* status.\n"
            f"Just type one of these keywords or *HELP*.")

@app.route('/api/chat/simulate', methods=['POST'])
@login_required
def simulate_chat():
    """Simulates a customer asking a common question and triggers an AI response immediately."""
    data = request.json
    customer_id = data.get('customer_id')
    question_type = data.get('type', 'general') # general, bill, sub, pay

    customer = Customer.query.get_or_404(customer_id)
    if customer.user_id != current_user.id:
        return jsonify({"error": "Unauthorized"}), 403

    questions = {
        'general': ["Hi, how are you?", "Help me with my account", "Hello AutoTracker"],
        'bill': ["When is my next bill due?", "Show me my unpaid invoices", "How much do I owe?"],
        'sub': ["What subscriptions do I have?", "Check my current plans", "My subscription details"],
        'pay': ["How can I pay my bill?", "Give me UPI details for payment", "Payment options?"]
    }

    selected_question = random.choice(questions.get(question_type, questions['general']))

    # 1. Save customer message
    cust_msg = ChatMessage(
        customer_id=customer_id,
        message=selected_question,
        sender='user',
        timestamp=datetime.now()
    )
    db.session.add(cust_msg)

    # 2. Generate and save AI suggestions/reply
    reply_text = generate_ai_reply(customer, selected_question)
    ai_msg = ChatMessage(
        customer_id=customer_id,
        message=reply_text,
        sender='support',
        timestamp=datetime.now() + timedelta(seconds=1)
    )
    db.session.add(ai_msg)
    db.session.commit()

    return jsonify({
        "success": True, 
        "customer_message": selected_question,
        "ai_reply": reply_text
    })

# --- AI Chat API ---
    return (f"Hi {name}, I didn't understand that. \U0001f914\n\n"
            f"Try: *BILLS* | *SUBSCRIPTIONS* | *PAY* | *STATUS* | *HELP*")


# --- WhatsApp Inbound Webhook (AI Auto-Reply) ---
@app.route('/webhook/whatsapp', methods=['POST'])
def whatsapp_webhook():
    """Receives WhatsApp messages from Twilio, auto-replies using AI chatbot."""
    from_number = request.form.get('From', '')
    body        = request.form.get('Body', '').strip()

    if not from_number or not body:
        return '', 204

    phone = from_number.replace('whatsapp:', '').strip()
    if not phone.startswith('+'):
        phone = '+' + phone

    customer = Customer.query.filter(
        db.or_(Customer.phone == phone, Customer.phone == phone.lstrip('+'))
    ).first()

    # Unknown number — send a polite fallback
    if not customer:
        logging.warning(f"WhatsApp from unknown number {phone}: {body}")
        twiml = ('<?xml version="1.0" encoding="UTF-8"?>'
                 '<Response><Message>Hello! We could not find your account. '
                 'Please contact support or register on our portal.</Message></Response>')
        return twiml, 200, {'Content-Type': 'text/xml'}

    # Save incoming message
    db.session.add(ChatMessage(customer_id=customer.id, message=body,
                               sender='user', timestamp=datetime.now()))

    # Generate AI reply
    ai_reply = generate_ai_reply(customer, body)

    # Save Bot reply to chat log (visible in the web chat)
    db.session.add(ChatMessage(customer_id=customer.id, message=f"\U0001f916 {ai_reply}",
                               sender='support', timestamp=datetime.now()))
    db.session.commit()
    logging.info(f"WhatsApp AI reply → {phone} ({customer.name}): {ai_reply[:80]}")

    # Send reply back via TwiML (Twilio delivers it to customer on WhatsApp)
    twiml = f'<?xml version="1.0" encoding="UTF-8"?><Response><Message>{ai_reply}</Message></Response>'
    return twiml, 200, {'Content-Type': 'text/xml'}


# --- WhatsApp Configuration API ---
@app.route('/api/whatsapp/configure', methods=['POST'])
@login_required
def configure_whatsapp():
    """Save Twilio credentials to app config at runtime (no restart needed)."""
    data = request.json
    sid = data.get('sid', '').strip()
    token = data.get('token', '').strip()
    number = data.get('number', 'whatsapp:+14155238886').strip()

    if not sid or not token:
        return jsonify({"success": False, "error": "SID and Auth Token are required."}), 400

    # Validate credentials by checking Twilio account
    if TWILIO_AVAILABLE:
        try:
            client = TwilioClient(sid, token)
            client.api.accounts(sid).fetch()  # Will raise if creds are invalid
        except Exception as e:
            return jsonify({"success": False, "error": f"Invalid Twilio credentials: {str(e)}"}), 400

    # Update live config
    app.config['TWILIO_ACCOUNT_SID'] = sid
    app.config['TWILIO_AUTH_TOKEN'] = token
    app.config['TWILIO_WHATSAPP_NUMBER'] = number
    logging.info(f"WhatsApp credentials updated by {current_user.username}")
    return jsonify({"success": True})


# --- Lead Finder & Stats ---
@app.route('/api/search-businesses')
@login_required
def search_businesses():
    category = request.args.get('category', 'Business')
    location_query = request.args.get('location', 'Global')
    
    lat = request.args.get('lat')
    lng = request.args.get('lng')

    search_lat = 28.6139 # Default New Delhi, India
    search_lng = 77.2090

    # 1. Resolve Location (Geocoding)
    # If lat/lng provided, use them. Else, geocode the string.
    if lat and lng:
        try:
            search_lat = float(lat)
            search_lng = float(lng)
        except: pass
    elif location_query and location_query != 'Global':
        try:
            # Use Nominatim API (OpenStreetMap)
            headers = {
                'User-Agent': 'AutoTracker/1.0',
                'From': 'support@autotracker.pro' # Optional but good practice
            }
            url = f"https://nominatim.openstreetmap.org/search?format=json&q={location_query}&countrycodes=in"
            resp = requests.get(url, headers=headers)
            data = resp.json()
            if data:
                search_lat = float(data[0]['lat'])
                search_lng = float(data[0]['lon'])
        except Exception as e:
            print(f"Geocoding error: {e}")
    
    suffixes = ["Solutions", "Group", "Logistics", "Services", "Partners", "Hub", "Digital"]
    streets = ["Main St", "Industrial Way", "Commerce Ave", "Broadview Rd", "Market Square"]
    
    results = []
    # Generate leads AROUND the resolved location
    for i in range(5):
        # Random offset within ~10km
        offset_lat = (random.random() - 0.5) * 0.1 
        offset_lng = (random.random() - 0.5) * 0.1
        
        results.append({
            "name": f"{category} {random.choice(suffixes)} {chr(65+i)}",
            "phone": f"555-0{random.randint(100, 999)}",
            "address": f"{random.randint(10, 999)} {random.choice(streets)}, {location_query}",
            "lat": search_lat + offset_lat,
            "lng": search_lng + offset_lng
        })
    return jsonify(results)

@app.route('/api/stats/notifications')
@login_required
def get_notifications():
    my_ids = [c.id for c in Customer.query.filter_by(user_id=current_user.id).all()]
    imminent_subs = Subscription.query.filter(
        Subscription.customer_id.in_(my_ids),
        Subscription.next_renewal <= datetime.now() + timedelta(days=2)
    ).all()
    unpaid_bills = Bill.query.filter(
        Bill.customer_id.in_(my_ids),
        Bill.due_date <= datetime.now() + timedelta(days=2), 
        Bill.status == 'Unpaid'
    ).all()
    
    alerts = []
    for s in imminent_subs:
        alerts.append({
            "message": f"Renewal Alert: {s.name} (Rs. {s.cost}) expires in { (s.next_renewal - datetime.now()).days } days",
            "type": "warning"
        })
    for b in unpaid_bills:
        alerts.append({
            "message": f"Bill Due: Rs. {b.amount} for {b.category}",
            "type": "danger"
        })
    return jsonify(alerts[:5])

@app.route('/api/stats/revenue')
@login_required
def revenue_stats():
    my_ids = [c.id for c in Customer.query.filter_by(user_id=current_user.id).all()]
    # Get bills from last 6 months
    six_months_ago = datetime.now() - timedelta(days=180)
    bills = Bill.query.filter(
        Bill.customer_id.in_(my_ids),
        Bill.due_date >= six_months_ago
    ).all()
    
    # Initialize data structure for last 6 months
    data = {}
    for i in range(6):
        date = datetime.now() - timedelta(days=i*30)
        key = date.strftime('%b %Y')
        data[key] = {'Paid': 0, 'Unpaid': 0}
        
    # Aggregate data
    for bill in bills:
        key = bill.due_date.strftime('%b %Y')
        if key in data:
            if bill.status == 'Paid':
                data[key]['Paid'] += bill.amount
            else:
                data[key]['Unpaid'] += bill.amount
                
    # Format for Chart.js
    labels = list(reversed(list(data.keys())))
    paid = [data[l]['Paid'] for l in labels]
    unpaid = [data[l]['Unpaid'] for l in labels]
    
    return jsonify({
        "labels": labels,
        "paid": paid,
        "unpaid": unpaid
    })

@app.route('/api/accounts/add', methods=['POST'])
@login_required
def add_account():
    data = request.json
    new_acc = BankAccount(
        user_id=current_user.id,
        account_name=data['account_name'],
        bank_name=data['bank_name'],
        platform=data.get('platform', 'Direct'),
        account_number=data.get('account_number', ''),
        balance=float(data.get('balance', 0.0)),
        last_synced=datetime.utcnow()
    )
    db.session.add(new_acc)
    db.session.commit()
    return jsonify({"success": True})

@app.route('/api/accounts/sync/<int:id>', methods=['POST'])
@login_required
def sync_account(id):
    acc = BankAccount.query.get_or_404(id)
    if acc.user_id != current_user.id:
        return jsonify({"error": "Unauthorized"}), 403
    
    # Simulate real-time fetching: random balance variation +/- 500
    variation = random.uniform(-500, 500)
    acc.balance = max(0, acc.balance + variation)
    acc.last_synced = datetime.utcnow()
    db.session.commit()
    
    return jsonify({
        "success": True, 
        "new_balance": f"{acc.balance:.2f}",
        "last_synced": acc.last_synced.strftime('%Y-%m-%d %H:%M:%S')
    })

@app.route('/api/accounts/<int:id>/delete', methods=['POST'])
@login_required
def delete_account(id):
    acc = BankAccount.query.get_or_404(id)
    if acc.user_id != current_user.id:
        return jsonify({"error": "Unauthorized"}), 403
    db.session.delete(acc)
    db.session.commit()
    return jsonify({"success": True})

@app.route('/api/bills/<int:id>/auto-pay', methods=['POST'])
@login_required
def toggle_bill_autopay(id):
    bill = Bill.query.get_or_404(id)
    if bill.customer.user_id != current_user.id:
        return jsonify({"error": "Unauthorized"}), 403
    data = request.json
    bill.auto_pay = data.get('auto_pay', False)
    bill.bank_account_id = data.get('bank_account_id')
    db.session.commit()
    return jsonify({"success": True})

@app.route('/api/subs/<int:id>/auto-pay', methods=['POST'])
@login_required
def toggle_sub_autopay(id):
    sub = Subscription.query.get_or_404(id)
    if sub.customer.user_id != current_user.id:
        return jsonify({"error": "Unauthorized"}), 403
    data = request.json
    sub.auto_pay = data.get('auto_pay', False)
    sub.bank_account_id = data.get('bank_account_id')
    db.session.commit()
    return jsonify({"success": True})

@db_retry
def process_auto_payments():
    with app.app_context():
        now = datetime.now()
        
        # Process Bills
        unpaid_bills = Bill.query.filter(Bill.status != 'Paid', Bill.auto_pay == True, Bill.due_date <= now).all()
        for bill in unpaid_bills:
            if bill.bank_account_id:
                account = BankAccount.query.get(bill.bank_account_id)
                if account and account.balance >= bill.amount:
                    account.balance -= bill.amount
                    bill.status = 'Paid'
                    logging.info(f"Auto-paid bill {bill.id} for amount {bill.amount} using account {account.id}")
        
        # Process Subscriptions
        due_subs = Subscription.query.filter(Subscription.auto_pay == True, Subscription.next_renewal <= now).all()
        for sub in due_subs:
            if sub.bank_account_id:
                account = BankAccount.query.get(sub.bank_account_id)
                if account and account.balance >= sub.cost:
                    account.balance -= sub.cost
                    # Update renewal date
                    if sub.billing_cycle == 'Monthly':
                        sub.next_renewal += timedelta(days=30)
                    else:
                        sub.next_renewal += timedelta(days=365)
                    logging.info(f"Auto-paid subscription {sub.id} for amount {sub.cost} using account {account.id}")
        
        db.session.commit()
# Periodic tasks handled by APScheduler
@scheduler.task('interval', id='periodic_post_check', minutes=5)
def periodic_post_check():
    post_to_social_media()

@scheduler.task('interval', id='periodic_auto_payment_check', hours=1)
def periodic_auto_payment_check():
    process_auto_payments()

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
        run_migrations() # safe ALTER TABLE for schema changes
        # seed_data() # Uncomment to seed
    
    app.run(debug=True, port=5000)

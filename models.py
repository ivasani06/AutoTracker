from flask_sqlalchemy import SQLAlchemy
from datetime import datetime
from flask_login import UserMixin

db = SQLAlchemy()

class User(db.Model, UserMixin):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(150), unique=True, nullable=False)
    password_hash = db.Column(db.String(200), nullable=False)

class SocialConnection(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    platform = db.Column(db.String(50), nullable=False)
    is_connected = db.Column(db.Boolean, default=False)
    # Storing keys in plain text for this demo. In production, these should be encrypted.
    api_key = db.Column(db.String(200), nullable=True) 
    api_secret = db.Column(db.String(200), nullable=True)
    access_token = db.Column(db.String(200), nullable=True)
    access_token_secret = db.Column(db.String(200), nullable=True)

class UserSettings(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    openai_api_key = db.Column(db.String(200), nullable=True)

class BankAccount(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    account_name = db.Column(db.String(100), nullable=False)
    bank_name = db.Column(db.String(100), nullable=False)
    platform = db.Column(db.String(50), nullable=True) # GPay, PhonePe, Net Banking, etc.
    account_number = db.Column(db.String(50), nullable=True)
    balance = db.Column(db.Float, default=0.0)
    is_active = db.Column(db.Boolean, default=True)
    last_synced = db.Column(db.DateTime, default=datetime.utcnow)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    user = db.relationship('User', backref=db.backref('bank_accounts', lazy=True))

class Customer(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=True)  # owner
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), nullable=False)
    phone = db.Column(db.String(20))
    whatsapp_number = db.Column(db.String(20)) # Added for direct contact
    status = db.Column(db.String(20), default='Active')  # Active, Lead, Inactive
    address = db.Column(db.String(200))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    subscriptions = db.relationship('Subscription', backref='customer', lazy=True)

class Subscription(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    cost = db.Column(db.Float, nullable=False)
    billing_cycle = db.Column(db.String(20), default='Monthly') # Monthly, Yearly
    next_renewal = db.Column(db.DateTime, nullable=False)
    status = db.Column(db.String(20), default='Active')
    customer_id = db.Column(db.Integer, db.ForeignKey('customer.id'), nullable=True)
    auto_pay = db.Column(db.Boolean, default=False)
    bank_account_id = db.Column(db.Integer, db.ForeignKey('bank_account.id'), nullable=True)

class Bill(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    amount = db.Column(db.Float, nullable=False)
    due_date = db.Column(db.DateTime, nullable=False)
    status = db.Column(db.String(20), default='Unpaid') # Paid, Unpaid, Overdue
    category = db.Column(db.String(50), default='Utility') # Utility, Internet, Rent, etc.
    customer_id = db.Column(db.Integer, db.ForeignKey('customer.id'), nullable=False)
    auto_pay = db.Column(db.Boolean, default=False)
    bank_account_id = db.Column(db.Integer, db.ForeignKey('bank_account.id'), nullable=True)

class ChatMessage(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    customer_id = db.Column(db.Integer, db.ForeignKey('customer.id'), nullable=False)
    message = db.Column(db.Text, nullable=False)
    sender = db.Column(db.String(10), nullable=False) # 'user' or 'support'
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)

class SocialPost(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=True) # owner
    platform = db.Column(db.String(50)) # Twitter, LinkedIn, Facebook
    content = db.Column(db.Text, nullable=False)
    scheduled_time = db.Column(db.DateTime, nullable=False)
    status = db.Column(db.String(20), default='Scheduled') # Scheduled, Posted, Failed
    error_message = db.Column(db.Text, nullable=True)

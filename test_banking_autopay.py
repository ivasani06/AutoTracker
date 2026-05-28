import os
from app import app, db
from models import User, Customer, Bill, Subscription, BankAccount
from datetime import datetime, timedelta

def verify_banking_autopay():
    with app.app_context():
        # Ensure schema is up to date
        from app import run_migrations
        db.create_all()
        run_migrations()
        
        print("Starting Verification...")
        
        # 1. Create a test user and customer if not exists
        user = User.query.filter_by(username='testuser').first()
        if not user:
            from app import bcrypt
            hashed_pw = bcrypt.generate_password_hash('password').decode('utf-8')
            user = User(username='testuser', password_hash=hashed_pw)
            db.session.add(user)
            db.session.commit()
            print(f"Created test user: {user.username}")
        
        customer = Customer.query.filter_by(user_id=user.id).first()
        if not customer:
            customer = Customer(user_id=user.id, name="Test Customer", email="test@example.com")
            db.session.add(customer)
            db.session.commit()
            print(f"Created test customer: {customer.name}")

        # 2. Add a GPay account
        gpay_acc = BankAccount(
            user_id=user.id, 
            account_name="GPay Account", 
            bank_name="HDFC Bank", 
            platform="GPay",
            account_number="test-gpay-123",
            balance=1000.0,
            last_synced=datetime.utcnow()
        )
        db.session.add(gpay_acc)
        db.session.commit()
        print(f"Added GPay account: {gpay_acc.account_name} with balance {gpay_acc.balance}")

        # 3. Test sync endpoint
        from app import app as flask_app
        client = flask_app.test_client()
        with flask_app.test_request_context():
            # Mock login
            from flask_login import login_user
            login_user(user)
            
            print("Testing sync endpoint...")
            res = client.post(f'/api/accounts/sync/{gpay_acc.id}')
            data = res.get_json()
            if data and data.get('success'):
                print(f"✅ Sync successful. New balance: {data['new_balance']}, Last synced: {data['last_synced']}")
            else:
                print(f"❌ Sync failed {res.status_code}: {data}")

        # Cleanup
        db.session.delete(gpay_acc)
        db.session.commit()
        print("Cleanup completed.")

if __name__ == "__main__":
    verify_banking_autopay()

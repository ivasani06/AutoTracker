from app import app, db, Bill, Customer
from datetime import datetime, timedelta
import random

def add_mock_data():
    with app.app_context():
        customer = Customer.query.first()
        if not customer:
            print("No customer found! Please run the app once to seed basic data.")
            return

        print("Adding mock bills for the last 6 months...")
        
        # Categories
        categories = ['Utility', 'Subscription', 'Service', 'One-time']
        
        # Add 20 random bills in the last 6 months
        for _ in range(20):
            days_ago = random.randint(1, 180)
            date = datetime.now() - timedelta(days=days_ago)
            
            amount = random.randint(50, 500)
            status = 'Paid' if days_ago > 30 else random.choice(['Paid', 'Unpaid'])
            
            bill = Bill(
                amount=amount,
                due_date=date,
                status=status,
                category=random.choice(categories),
                customer_id=customer.id
            )
            db.session.add(bill)
        
        db.session.commit()
        print("✅ Added 20 mock bills.")

if __name__ == "__main__":
    add_mock_data()

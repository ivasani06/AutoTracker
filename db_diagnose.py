from app import app, db, Customer, User, BankAccount
import os

def diagnose():
    with app.app_context():
        print(f"DATABASE PATH: {app.config['SQLALCHEMY_DATABASE_URI']}")
        
        users = User.query.all()
        print(f"\nUSERS: {len(users)}")
        for u in users:
            cust_count = Customer.query.filter_by(user_id=u.id).count()
            acc_count = BankAccount.query.filter_by(user_id=u.id).count()
            print(f"  ID: {u.id}, Username: {u.username}, Customers: {cust_count}, Accounts: {acc_count}")
            
        all_customers = Customer.query.all()
        print(f"\nTOTAL CUSTOMERS IN DB: {len(all_customers)}")
        if all_customers:
            print("  Associations (Sample):")
            for c in all_customers[:5]:
                print(f"    Name: {c.name}, UserID: {c.user_id}")

if __name__ == "__main__":
    diagnose()

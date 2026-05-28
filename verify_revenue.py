import unittest
from app import app, db, User, Bill, bcrypt
from datetime import datetime, timedelta

class TestRevenueGraph(unittest.TestCase):
    def setUp(self):
        app.config['TESTING'] = True
        app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///:memory:'
        app.config['WTF_CSRF_ENABLED'] = False
        self.app = app.test_client()
        with app.app_context():
            db.create_all()

    def test_revenue_data(self):
        print("Starting revenue test...")
        try:
            with app.app_context():
                # Re-bind engine if needed? No, let's try just printing first.
                print("Creating test data...")
                
                # Create Admin User
                hashed_pw = bcrypt.generate_password_hash('password').decode('utf-8')
                admin = User(username='admin_test', password_hash=hashed_pw)
                db.session.add(admin)
                
                # Create Bills
                # Current Month Paid
                b1 = Bill(amount=100.0, due_date=datetime.now(), status='Paid', customer_id=1, category='Test')
                # Last Month Paid
                b2 = Bill(amount=200.0, due_date=datetime.now() - timedelta(days=32), status='Paid', customer_id=1, category='Test')
                # Current Month Unpaid
                b3 = Bill(amount=50.0, due_date=datetime.now(), status='Unpaid', customer_id=1, category='Test')
                
                # Dummy Customer (FK constraint)
                from models import Customer
                c1 = Customer(name="Test Cust", email="test@test.com")
                db.session.add(c1)
                
                db.session.add_all([b1, b2, b3])
                db.session.commit()

            # Login
            print("Logging in...")
            self.app.post('/login', data={'username': 'admin_test', 'password': 'password'})
            
            # Test Endpoint
            print("Calling endpoint...")
            response = self.app.get('/api/stats/revenue')
            print(f"Status Code: {response.status_code}")
            
            if response.status_code != 200:
                print("Error Response:", response.data)
            
            self.assertEqual(response.status_code, 200)
            
            data = response.get_json()
            print("\nJSON Data:", data)
            
            self.assertIn('labels', data)
            self.assertEqual(len(data['labels']), 6)
            
            # Check values
            self.assertEqual(data['paid'][-1], 100.0)
            self.assertEqual(data['unpaid'][-1], 50.0)
            
            # Check previous month (index -2)
            self.assertEqual(data['paid'][-2], 200.0)
            print("SUCCESS: Revenue test passed.")
            
        except Exception as e:
            print(f"\n\n[ERROR] Test Failed: {e}")
            import traceback
            traceback.print_exc()
            raise

if __name__ == '__main__':
    unittest.main()

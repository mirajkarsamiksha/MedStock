
import pytest
from datetime import date, timedelta

from app import app, db
from models import User, Medicine


@pytest.fixture
def client():
    app.config.update(
        TESTING=True,
        SECRET_KEY="test-secret-key",
        SQLALCHEMY_DATABASE_URI="sqlite:///:memory:",
        WTF_CSRF_ENABLED=False
    )

    with app.app_context():
        db.create_all()

        # Create a test admin account
        admin = User(username="testadmin")
        admin.set_password("Test@123")

        db.session.add(admin)
        db.session.commit()

        yield app.test_client()

        db.session.remove()
        db.drop_all()


def login(client):
    return client.post(
        "/login",
        data={
            "username": "testadmin",
            "password": "Test@123"
        },
        follow_redirects=True
    )


def test_home_redirects_to_login(client):
    response = client.get("/")
    assert response.status_code == 302


def test_login_page_loads(client):
    response = client.get("/login")
    assert response.status_code == 200


def test_successful_login(client):
    response = login(client)
    assert response.status_code == 200
    assert b"Welcome to MedStock!" in response.data


def test_invalid_login(client):
    response = client.post(
        "/login",
        data={
            "username": "wronguser",
            "password": "wrongpassword"
        },
        follow_redirects=True
    )

    assert response.status_code == 200
    assert b"Invalid username or password." in response.data


def test_dashboard_requires_login(client):
    response = client.get("/dashboard")
    assert response.status_code == 302


def test_dashboard_loads_after_login(client):
    login(client)

    response = client.get("/dashboard")

    assert response.status_code == 200
    assert b"MedStock" in response.data


def test_dashboard_counts_medicines_expiring_within_30_days(client):
    today = date.today()
    with app.app_context():
        db.session.add_all([
            Medicine(
                name="Expires Today",
                category="Tablet",
                batch_number="EXP001",
                quantity=5,
                minimum_stock=0,
                price=1.0,
                expiry_date=today
            ),
            Medicine(
                name="Expires In 30 Days",
                category="Tablet",
                batch_number="EXP030",
                quantity=5,
                minimum_stock=0,
                price=1.0,
                expiry_date=today + timedelta(days=30)
            ),
            Medicine(
                name="Already Expired",
                category="Tablet",
                batch_number="EXPOLD",
                quantity=5,
                minimum_stock=0,
                price=1.0,
                expiry_date=today - timedelta(days=1)
            ),
            Medicine(
                name="Expires In 31 Days",
                category="Tablet",
                batch_number="EXP031",
                quantity=5,
                minimum_stock=0,
                price=1.0,
                expiry_date=today + timedelta(days=31)
            )
        ])
        db.session.commit()

    login(client)
    response = client.get("/dashboard")

    assert response.status_code == 200
    assert b"Expiring Within 30 Days" in response.data
    assert b"<h2>2</h2>" in response.data


def test_add_medicine(client):
    login(client)

    response = client.post(
        "/medicines/add",
        data={
            "name": "Test Paracetamol",
            "category": "Tablet",
            "batch_number": "TEST001",
            "quantity": "100",
            "minimum_stock": "10",
            "price": "5.50",
            "expiry_date": (
                date.today() + timedelta(days=365)
            ).strftime("%Y-%m-%d")
        },
        follow_redirects=True
    )

    assert response.status_code == 200
    assert b"Medicine added successfully." in response.data

    with app.app_context():
        medicine = Medicine.query.filter_by(
            batch_number="TEST001"
        ).first()

        assert medicine is not None
        assert medicine.quantity == 100


def test_medicine_inventory_search_form(client):
    with app.app_context():
        db.session.add_all([
            Medicine(
                name="Searchable Paracetamol",
                category="Tablet",
                batch_number="SEARCH001",
                quantity=20,
                minimum_stock=5,
                price=2.5,
                expiry_date=date.today() + timedelta(days=365)
            ),
            Medicine(
                name="Other Medicine",
                category="Capsule",
                batch_number="OTHER001",
                quantity=10,
                minimum_stock=2,
                price=3.0,
                expiry_date=date.today() + timedelta(days=365)
            )
        ])
        db.session.commit()

    login(client)
    response = client.get("/medicines?search=SEARCH001")

    assert response.status_code == 200
    assert b"Searchable Paracetamol" in response.data
    assert b"Other Medicine" not in response.data
    assert b'value="SEARCH001"' in response.data
    assert b">Clear</a>" in response.data


def test_medicine_inventory_stock_status_filter(client):
    with app.app_context():
        db.session.add_all([
            Medicine(
                name="Low Stock Medicine",
                category="Tablet",
                batch_number="LOW001",
                quantity=2,
                minimum_stock=5,
                price=2.5,
                expiry_date=date.today() + timedelta(days=365)
            ),
            Medicine(
                name="Sufficient Stock Medicine",
                category="Capsule",
                batch_number="GOOD001",
                quantity=10,
                minimum_stock=5,
                price=3.0,
                expiry_date=date.today() + timedelta(days=365)
            )
        ])
        db.session.commit()

    login(client)
    low_stock_response = client.get(
        "/medicines?search=Medicine&status=low_stock"
    )
    in_stock_response = client.get("/medicines?status=in_stock")

    assert low_stock_response.status_code == 200
    assert b"Low Stock Medicine" in low_stock_response.data
    assert b"Sufficient Stock Medicine" not in low_stock_response.data
    assert in_stock_response.status_code == 200
    assert b"Sufficient Stock Medicine" in in_stock_response.data
    assert b"Low Stock Medicine" not in in_stock_response.data
    assert b'name="search" value="Medicine"' in low_stock_response.data


def test_medicine_inventory_rejects_unknown_stock_filter(client):
    login(client)

    response = client.get("/medicines?status=unknown")

    assert response.status_code == 400


def test_health_check(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json["status"] == "healthy"
    assert response.json["database"] == "connected"

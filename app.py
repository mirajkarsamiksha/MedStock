
import os
import csv
import io
from datetime import date, datetime, timedelta

from flask import (
    Flask, abort, render_template, request, redirect,
    url_for, flash, jsonify, send_file
)

from flask_login import (
    LoginManager, login_user, login_required,
    logout_user, current_user
)

from sqlalchemy import func, text
from sqlalchemy.exc import IntegrityError

from config import Config
from models import db, User, Medicine, StockTransaction

from services.expiry_predictor import predict_expiry_risk
from services.demand_forecaster import forecast_medicine_demand
from services.redistribution_advisor import generate_redistribution_advice


# --------------------------------------------------
# APPLICATION CONFIGURATION
# --------------------------------------------------

app = Flask(__name__)
app.config.from_object(Config)

db.init_app(app)

login_manager = LoginManager()
login_manager.login_view = "login"
login_manager.login_message = "Please log in to access MedStock."
login_manager.init_app(app)


@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))


# --------------------------------------------------
# DATABASE INITIALIZATION
# --------------------------------------------------

@app.cli.command("init-db")
def init_db():
    db.create_all()

    if not User.query.filter_by(username="admin").first():
        admin = User(username="admin")
        admin.set_password(
            os.getenv("ADMIN_PASSWORD", "Admin@123")
        )

        db.session.add(admin)
        db.session.commit()

        print("Demo admin created successfully.")
    else:
        print("Database already initialized.")


# --------------------------------------------------
# HOME PAGE
# --------------------------------------------------

@app.route("/")
def index():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))

    return redirect(url_for("login"))


# --------------------------------------------------
# LOGIN
# --------------------------------------------------

@app.route("/login", methods=["GET", "POST"])
def login():

    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))

    if request.method == "POST":

        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        user = User.query.filter_by(username=username).first()

        if user and user.check_password(password):
            login_user(user)
            flash("Welcome to MedStock!", "success")
            return redirect(url_for("dashboard"))

        flash("Invalid username or password.", "danger")

    return render_template("login.html")


# --------------------------------------------------
# LOGOUT
# --------------------------------------------------

@app.route("/logout")
@login_required
def logout():

    logout_user()
    flash("You have been logged out.", "success")

    return redirect(url_for("login"))


# --------------------------------------------------
# DASHBOARD
# --------------------------------------------------

@app.route("/dashboard")
@login_required
def dashboard():

    today = date.today()
    upcoming_limit = today + timedelta(days=30)

    total_medicines = Medicine.query.count()

    total_units = db.session.query(
        func.coalesce(func.sum(Medicine.quantity), 0)
    ).scalar()

    total_inventory_value = db.session.query(
        func.coalesce(
            func.sum(Medicine.quantity * Medicine.price), 0
        )
    ).scalar()

    low_stock = Medicine.query.filter(
        Medicine.quantity <= Medicine.minimum_stock
    ).count()

    expired = Medicine.query.filter(
        Medicine.expiry_date < today
    ).count()

    expiring_soon = Medicine.query.filter(
        Medicine.expiry_date >= today,
        Medicine.expiry_date <= upcoming_limit
    ).count()

    recent_transactions = (
        StockTransaction.query
        .order_by(StockTransaction.created_at.desc())
        .limit(8)
        .all()
    )

    return render_template(
        "dashboard.html",
        total_medicines=total_medicines,
        total_stock=total_units,
        total_inventory_value=total_inventory_value,
        low_stock_count=low_stock,
        expired_count=expired,
        expiring_soon_count=expiring_soon,
        recent_transactions=recent_transactions
    )


# --------------------------------------------------
# MEDICINE INVENTORY
# --------------------------------------------------

@app.route("/medicines")
@login_required
def medicines():

    search = request.args.get("search", "").strip()
    status = request.args.get("status", "all")

    if status not in {"all", "low_stock", "in_stock"}:
        abort(400)

    query = Medicine.query

    if search:
        query = query.filter(
            Medicine.name.ilike(f"%{search}%")
            | Medicine.batch_number.ilike(f"%{search}%")
        )

    if status == "low_stock":
        query = query.filter(
            Medicine.quantity <= Medicine.minimum_stock
        )
    elif status == "in_stock":
        query = query.filter(
            Medicine.quantity > Medicine.minimum_stock
        )

    medicine_list = query.order_by(Medicine.name).all()

    return render_template(
        "medicines.html",
        medicines=medicine_list,
        search=search,
        status=status,
        today=date.today(),
        timedelta=timedelta
    )


# --------------------------------------------------
# ADD MEDICINE
# --------------------------------------------------

@app.route("/medicines/add", methods=["GET", "POST"])
@login_required
def add_medicine():

    if request.method == "POST":

        try:
            name = request.form.get("name", "").strip()
            category = request.form.get("category", "").strip()
            batch_number = request.form.get("batch_number", "").strip()

            quantity = int(request.form.get("quantity", 0))
            minimum_stock = int(request.form.get("minimum_stock", 10))
            price = float(request.form.get("price", 0))

            expiry_date = datetime.strptime(
                request.form.get("expiry_date", ""),
                "%Y-%m-%d"
            ).date()

            if not all([name, category, batch_number]):
                raise ValueError("All product details are required.")

            if quantity < 0 or minimum_stock < 0 or price < 0:
                raise ValueError("Values cannot be negative.")

            if Medicine.query.filter_by(
                batch_number=batch_number
            ).first():
                raise ValueError("This batch number already exists.")

            medicine = Medicine(
                name=name,
                category=category,
                batch_number=batch_number,
                quantity=quantity,
                minimum_stock=minimum_stock,
                price=price,
                expiry_date=expiry_date
            )

            db.session.add(medicine)
            db.session.flush()

            if quantity > 0:
                transaction = StockTransaction(
                    medicine_id=medicine.id,
                    transaction_type="IN",
                    quantity=quantity
                )
                db.session.add(transaction)

            db.session.commit()

            flash("Medicine added successfully.", "success")
            return redirect(url_for("medicines"))

        except (ValueError, TypeError) as error:
            db.session.rollback()
            flash(str(error), "danger")

        except IntegrityError:
            db.session.rollback()
            flash("This batch number already exists.", "danger")

    return render_template(
        "medicine_form.html",
        medicine=None
    )


# --------------------------------------------------
# EDIT MEDICINE
# --------------------------------------------------

@app.route(
    "/medicines/edit/<int:medicine_id>",
    methods=["GET", "POST"]
)
@login_required
def edit_medicine(medicine_id):

    medicine = db.get_or_404(Medicine, medicine_id)

    if request.method == "POST":

        try:
            name = request.form.get("name", "").strip()
            category = request.form.get("category", "").strip()
            batch_number = request.form.get("batch_number", "").strip()

            quantity = int(request.form.get("quantity", 0))
            minimum_stock = int(request.form.get("minimum_stock", 10))
            price = float(request.form.get("price", 0))

            expiry_date = datetime.strptime(
                request.form.get("expiry_date", ""),
                "%Y-%m-%d"
            ).date()

            if not all([name, category, batch_number]):
                raise ValueError("All product details are required.")

            if quantity < 0 or minimum_stock < 0 or price < 0:
                raise ValueError("Values cannot be negative.")

            duplicate = Medicine.query.filter(
                Medicine.batch_number == batch_number,
                Medicine.id != medicine.id
            ).first()

            if duplicate:
                raise ValueError("This batch number is already used.")

            difference = quantity - medicine.quantity

            medicine.name = name
            medicine.category = category
            medicine.batch_number = batch_number
            medicine.quantity = quantity
            medicine.minimum_stock = minimum_stock
            medicine.price = price
            medicine.expiry_date = expiry_date

            if difference > 0:
                transaction_type = "IN"
            elif difference < 0:
                transaction_type = "OUT"
            else:
                transaction_type = None

            if transaction_type:
                transaction = StockTransaction(
                    medicine_id=medicine.id,
                    transaction_type=transaction_type,
                    quantity=abs(difference)
                )
                db.session.add(transaction)

            db.session.commit()

            flash("Product updated successfully.", "success")
            return redirect(url_for("medicines"))

        except (ValueError, TypeError) as error:
            db.session.rollback()
            flash(str(error), "danger")

        except IntegrityError:
            db.session.rollback()
            flash("This batch number already exists.", "danger")

    return render_template(
        "medicine_form.html",
        medicine=medicine
    )


# --------------------------------------------------
# DELETE MEDICINE
# --------------------------------------------------

@app.route(
    "/medicines/delete/<int:medicine_id>",
    methods=["POST"]
)
@login_required
def delete_medicine(medicine_id):

    medicine = db.get_or_404(Medicine, medicine_id)

    StockTransaction.query.filter_by(
        medicine_id=medicine.id
    ).delete()

    db.session.delete(medicine)
    db.session.commit()

    flash("Product deleted successfully.", "success")

    return redirect(url_for("medicines"))


# --------------------------------------------------
# STOCK IN AND STOCK OUT
# --------------------------------------------------

@app.route("/stock/<int:medicine_id>", methods=["POST"])
@login_required
def update_stock(medicine_id):

    medicine = db.get_or_404(Medicine, medicine_id)

    try:
        action = request.form.get("action", "").lower()
        quantity = int(request.form.get("quantity", 0))

        if quantity <= 0:
            raise ValueError("Quantity must be greater than zero.")

        if action == "in":
            medicine.quantity += quantity
            transaction_type = "IN"

        elif action == "out":

            if quantity > medicine.quantity:
                raise ValueError("Not enough stock available.")

            medicine.quantity -= quantity
            transaction_type = "OUT"

        else:
            raise ValueError("Invalid stock action.")

        transaction = StockTransaction(
            medicine_id=medicine.id,
            transaction_type=transaction_type,
            quantity=quantity
        )

        db.session.add(transaction)
        db.session.commit()

        flash("Stock updated successfully.", "success")

    except (ValueError, TypeError) as error:
        db.session.rollback()
        flash(str(error), "danger")

    return redirect(url_for("medicines"))


# --------------------------------------------------
# EXPIRY RISK INTELLIGENCE
# --------------------------------------------------

@app.route("/expiry-intelligence")
@login_required
def expiry_intelligence():

    medicines = Medicine.query.order_by(
        Medicine.expiry_date.asc()
    ).all()

    predictions = []

    for medicine in medicines:
        prediction = predict_expiry_risk(medicine)

        predictions.append({
            "medicine": medicine,
            "prediction": prediction
        })

    risk_order = {
        "Expired": 0,
        "Critical": 1,
        "High": 2,
        "Medium": 3,
        "Low": 4,
        "Insufficient Data": 5,
        "No Stock": 6
    }

    predictions.sort(
        key=lambda item: risk_order.get(
            item["prediction"]["risk"], 7
        )
    )

    risk_summary = {
        "Expired": 0,
        "Critical": 0,
        "High": 0,
        "Medium": 0,
        "Low": 0,
        "Insufficient Data": 0,
        "No Stock": 0
    }

    for item in predictions:
        risk = item["prediction"]["risk"]

        if risk in risk_summary:
            risk_summary[risk] += 1

    return render_template(
        "expiry_intelligence.html",
        predictions=predictions,
        risk_summary=risk_summary
    )


# --------------------------------------------------
# DEMAND FORECASTING
# --------------------------------------------------

@app.route("/demand-forecasting")
@login_required
def demand_forecasting():

    medicines = Medicine.query.order_by(
        Medicine.name.asc()
    ).all()

    forecasts = []

    for medicine in medicines:

        forecast = forecast_medicine_demand(medicine)

        forecasts.append({
            "medicine": medicine,
            "forecast": forecast
        })

    status_order = {
        "Reorder Required": 0,
        "Reorder Soon": 1,
        "Low Demand": 2,
        "Sufficient Stock": 3,
        "Insufficient Data": 4
    }

    forecasts.sort(
        key=lambda item: status_order.get(
            item["forecast"]["status"], 5
        )
    )

    forecast_summary = {
        "Reorder Required": 0,
        "Reorder Soon": 0,
        "Sufficient Stock": 0,
        "Low Demand": 0,
        "Insufficient Data": 0
    }

    for item in forecasts:

        status = item["forecast"]["status"]

        if status in forecast_summary:
            forecast_summary[status] += 1

    return render_template(
        "demand_forecasting.html",
        forecasts=forecasts,
        forecast_summary=forecast_summary
    )


# --------------------------------------------------
# INTELLIGENT REDISTRIBUTION ADVISOR
# --------------------------------------------------

@app.route("/redistribution-advisor", methods=["GET", "POST"])
@login_required
def redistribution_advisor():

    medicines = Medicine.query.order_by(
        Medicine.name.asc()
    ).all()

    result = None
    selected_medicine = None

    if request.method == "POST":

        medicine_id = request.form.get(
            "medicine_id", type=int
        )

        selected_medicine = db.session.get(
            Medicine, medicine_id
        ) if medicine_id else None

        if selected_medicine is None:
            flash("Please select a valid product.", "danger")

        else:
            locations = []
            validation_error = False

            for number in range(1, 4):

                name = request.form.get(
                    f"location_{number}_name", ""
                ).strip()

                quantity = request.form.get(
                    f"location_{number}_quantity",
                    type=int
                )

                if not name:
                    flash(
                        f"Enter a name for Location {number}.",
                        "danger"
                    )
                    validation_error = True
                    break

                if quantity is None or quantity < 0:
                    flash(
                        f"Enter a valid non-negative stock quantity "
                        f"for Location {number}.",
                        "danger"
                    )
                    validation_error = True
                    break

                locations.append({
                    "name": name,
                    "quantity": quantity
                })

            if not validation_error and len(locations) == 3:

                result = generate_redistribution_advice(
                    selected_medicine,
                    locations
                )

    return render_template(
        "redistribution_advisor.html",
        medicines=medicines,
        result=result,
        selected_medicine=selected_medicine
    )


# --------------------------------------------------
# MEDICINE ALERTS
# --------------------------------------------------

@app.route("/alerts")
@login_required
def alerts():

    today = date.today()
    upcoming_limit = today + timedelta(days=30)

    expired_medicines = Medicine.query.filter(
        Medicine.expiry_date < today
    ).all()

    expiring_medicines = Medicine.query.filter(
        Medicine.expiry_date >= today,
        Medicine.expiry_date <= upcoming_limit
    ).all()

    low_stock_medicines = Medicine.query.filter(
        Medicine.quantity <= Medicine.minimum_stock
    ).all()

    return render_template(
        "alerts.html",
        expired_medicines=expired_medicines,
        expiring_medicines=expiring_medicines,
        low_stock_medicines=low_stock_medicines
    )


# --------------------------------------------------
# TRANSACTION HISTORY
# --------------------------------------------------

@app.route("/transactions")
@login_required
def transactions():

    records = (
        StockTransaction.query
        .order_by(StockTransaction.created_at.desc())
        .all()
    )

    return render_template(
        "transactions.html",
        transactions=records
    )


# --------------------------------------------------
# CSV PRODUCT CATALOGUE IMPORT
# --------------------------------------------------

@app.route("/products/import", methods=["GET", "POST"])
@login_required
def import_products():

    required_columns = {
        "name", "category", "batch_number", "quantity",
        "minimum_stock", "price", "expiry_date"
    }

    summary = None

    if request.method == "POST":

        uploaded_file = request.files.get("file")

        if not uploaded_file or not uploaded_file.filename:
            flash("Please select a CSV file.", "danger")
            return redirect(url_for("import_products"))

        if not uploaded_file.filename.lower().endswith(".csv"):
            flash("Only CSV files are supported.", "danger")
            return redirect(url_for("import_products"))

        try:
            content = uploaded_file.read(5 * 1024 * 1024 + 1)

            if len(content) > 5 * 1024 * 1024:
                raise ValueError(
                    "File is too large. Maximum size is 5 MB."
                )

            text_content = content.decode("utf-8-sig")
            reader = csv.DictReader(io.StringIO(text_content))

            if not reader.fieldnames:
                raise ValueError("The CSV file is empty.")

            reader.fieldnames = [
                column.strip() for column in reader.fieldnames
            ]

            missing = required_columns - set(reader.fieldnames)

            if missing:
                raise ValueError(
                    "Missing columns: " + ", ".join(sorted(missing))
                )

            existing_batches = {
                batch[0] for batch in
                db.session.query(Medicine.batch_number).all()
            }

            seen_batches = set()
            imported = 0
            skipped = 0
            rejected = 0
            errors = []

            for row_number, row in enumerate(reader, start=2):

                if row_number > 5001:
                    raise ValueError(
                        "Maximum 5000 product rows allowed."
                    )

                try:
                    name = (row.get("name") or "").strip()
                    category = (row.get("category") or "").strip()
                    batch_number = (
                        row.get("batch_number") or ""
                    ).strip()

                    if not all([name, category, batch_number]):
                        raise ValueError(
                            "Name, category and batch number are required."
                        )

                    if (
                        batch_number in existing_batches
                        or batch_number in seen_batches
                    ):
                        skipped += 1
                        continue

                    quantity = int(row["quantity"])
                    minimum_stock = int(row["minimum_stock"])
                    price = float(row["price"])

                    expiry_date = datetime.strptime(
                        row["expiry_date"].strip(), "%Y-%m-%d"
                    ).date()

                    if quantity < 0 or minimum_stock < 0 or price < 0:
                        raise ValueError(
                            "Quantity, minimum stock and price "
                            "cannot be negative."
                        )

                    medicine = Medicine(
                        name=name,
                        category=category,
                        batch_number=batch_number,
                        quantity=quantity,
                        minimum_stock=minimum_stock,
                        price=price,
                        expiry_date=expiry_date
                    )

                    db.session.add(medicine)
                    db.session.flush()

                    if quantity > 0:
                        db.session.add(StockTransaction(
                            medicine_id=medicine.id,
                            transaction_type="IN",
                            quantity=quantity
                        ))

                    seen_batches.add(batch_number)
                    imported += 1

                except (ValueError, TypeError, KeyError) as error:
                    rejected += 1

                    if len(errors) < 20:
                        errors.append(
                            f"Row {row_number}: {error}"
                        )

            db.session.commit()

            summary = {
                "imported": imported,
                "skipped": skipped,
                "rejected": rejected,
                "errors": errors
            }

        except (ValueError, UnicodeDecodeError, csv.Error) as error:
            db.session.rollback()
            flash(str(error), "danger")

        except Exception:
            db.session.rollback()
            app.logger.exception("CSV product import failed")

            flash(
                "Import failed due to a database or file error. "
                "No imported changes were saved.",
                "danger"
            )

    return render_template(
        "product_import.html",
        summary=summary
    )


# --------------------------------------------------
# CSV PRODUCT TEMPLATE DOWNLOAD
# --------------------------------------------------

@app.route("/products/template")
@login_required
def download_product_template():

    output = io.StringIO()
    writer = csv.writer(output)

    writer.writerow([
        "name", "category", "batch_number", "quantity",
        "minimum_stock", "price", "expiry_date"
    ])

    writer.writerow([
        "Example Product", "PPE", "DEMO-BATCH-001",
        100, 20, 15.00, "2027-12-31"
    ])

    memory_file = io.BytesIO(
        output.getvalue().encode("utf-8")
    )

    return send_file(
        memory_file,
        mimetype="text/csv",
        as_attachment=True,
        download_name="medstock_import_template.csv"
    )


# --------------------------------------------------
# HEALTH CHECK
# --------------------------------------------------

@app.route("/health")
def health():

    try:
        db.session.execute(text("SELECT 1"))

        return jsonify({
            "status": "healthy",
            "application": "MedStock",
            "database": "connected"
        }), 200

    except Exception:
        db.session.rollback()

        return jsonify({
            "status": "unhealthy",
            "application": "MedStock",
            "database": "disconnected"
        }), 503


# --------------------------------------------------
# APPLICATION ENTRY POINT
# --------------------------------------------------

if __name__ == "__main__":

    app.run(
        host="0.0.0.0",
        port=int(os.getenv("PORT", 5001)),
        debug=os.getenv("FLASK_DEBUG", "false").lower() == "true"
    )

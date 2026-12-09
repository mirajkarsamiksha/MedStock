# MedStock – Intelligent Medicine Inventory and Expiry Management System

MedStock is a healthcare inventory management application developed using Flask and SQLite. It helps manage and search pharmacy products, monitor stock levels with low-stock and sufficient-stock filters, track expiry dates with a 30-day dashboard count, forecast medicine demand, and identify opportunities for inventory redistribution.

The project demonstrates the integration of DevOps practices into a web application using Git, GitHub, GitHub Actions, Docker, automated testing, monitoring, and database backup and recovery.

## 1. Features

### Core Inventory Management
- Admin login and logout
- Add, update, view, and delete pharmacy products
- Bulk product catalogue import using CSV files
- Manage stock-in and stock-out transactions
- Track product batch numbers and expiry dates
- Identify expired and near-expiry products
- Low-stock alerts
- Dashboard with inventory statistics and inventory value
- Transaction history

### Intelligent Inventory Features
- **Expiry Risk Prediction:** Estimates the risk of products remaining unsold before their expiry dates using stock levels, expiry dates, and consumption patterns.
- **Medicine Demand Forecasting:** Estimates future medicine requirements for 7, 15, and 30 days using historical stock-out transactions or estimated demand.
- **Intelligent Redistribution Advisor:** Analyzes simulated pharmacy inventory locations and recommends transfers from surplus locations to shortage locations when appropriate.
- Explainable recommendations with historical or estimated forecast labels.
- Advisory-only redistribution simulation that does not modify actual inventory.

### Monitoring and Recovery
- Application health-check endpoint
- Docker container health monitoring
- Persistent database storage using Docker volumes
- Automated SQLite database backup script
- Database integrity verification
- Backup and recovery testing

## 2. Technology Stack

| Component | Technology |
|---|---|
| Backend | Python, Flask |
| Frontend | HTML, CSS, Bootstrap |
| Database | SQLite |
| Version Control | Git, GitHub |
| CI/CD | GitHub Actions |
| Containerization | Docker, Docker Compose |
| Testing | Pytest |
| Application Server | Gunicorn |
| Deployment | Local deployment using GitHub Actions self-hosted runner |
| Database Backup | Python, SQLite Backup API |

## 3. DevOps Implementation

### Git and GitHub
- Used Git for source code version control.
- Created separate branches for feature development.
- Used pull requests to review and merge changes.
- Demonstrated merge conflict resolution.
- Maintained the main and development branches.

### Continuous Integration (CI)

Configured GitHub Actions to automatically execute the following steps:

1. Check out the repository.
2. Set up Python 3.12.
3. Install project dependencies.
4. Run automated tests using Pytest.
5. Build the Docker image.

The CI pipeline runs on pushes and pull requests targeting the main and development branches.

### Docker Containerization
- Created a Dockerfile to containerize the Flask application.
- Used Docker Compose to manage the application.
- Configured persistent storage using a named Docker volume.
- Configured container restart policies.
- Added Docker health checks to monitor application availability.

### Continuous Deployment (CD)

- Configured a GitHub Actions self-hosted runner on macOS.
- Automated local deployment when changes are pushed to the development branch.
- Used Docker Compose to rebuild and start the application.
- Verified deployment through the `/health` endpoint.

**Deployment environment:** Local macOS machine using Docker. The application is not publicly cloud-hosted.

### Monitoring

- Monitored container status using Docker.
- Configured Docker health checks at regular intervals.
- Monitored application availability through the `/health` endpoint.
- Inspected application startup and runtime logs.
- Verified database connectivity through the health endpoint.

### Backup and Recovery

- Implemented a Python backup script at `scripts/backup_database.py`.
- Used SQLite's online backup API to create consistent database backups.
- Copied backups from the Docker container to the local project backup directory.
- Generated timestamped backup filenames.
- Verified backup integrity using SQLite's `PRAGMA integrity_check`.
- Verified product, user, and transaction record counts.
- Simulated data loss on a separate test database and successfully restored it from a backup.

Backups are currently triggered manually by executing the backup script.

## 4. Project Structure

```text
MedStock/
│
├── app.py
├── config.py
├── models.py
├── seed.py
├── generate_catalogue.py
├── requirements.txt
├── Dockerfile
├── docker-compose.yml
├── .dockerignore
├── .gitignore
├── README.md
│
├── data/
│   └── product_catalogue.csv
│
├── scripts/
│   └── backup_database.py
│
├── services/
│   ├── __init__.py
│   ├── expiry_predictor.py
│   ├── demand_forecaster.py
│   └── redistribution_advisor.py
│
├── templates/
│   ├── base.html
│   ├── medicine_form.html
│   ├── product_import.html
│   ├── expiry_intelligence.html
│   ├── demand_forecasting.html
│   └── redistribution_advisor.html
│
├── static/
│
├── tests/
│   ├── test_app.py
│   ├── test_expiry_predictor.py
│   ├── test_demand_forecaster.py
│   └── test_redistribution_advisor.py
│
└── .github/
    └── workflows/
        ├── ci.yml
        └── cd.yml
```

## 5. Running the Project Locally

Clone the repository:

```bash
git clone https://github.com/nikhiladevapatla-gif/MedStock.git
cd MedStock
```

Create and activate a virtual environment:

```bash
python3 -m venv venv
source venv/bin/activate
```

Install dependencies:

```bash
pip install -r requirements.txt
```

Initialize the database if required:

```bash
flask --app app init-db
```

Run the application:

```bash
python app.py
```

Open the local application using the port configured by the Flask application.

## 6. Running with Docker

Build and start the application:

```bash
docker compose up -d --build
```

Check container status:

```bash
docker compose ps
```

Check application health:

```bash
curl http://localhost:5001/health
```

View container logs:

```bash
docker compose logs -f medstock
```

Stop the application:

```bash
docker compose down
```

The named Docker volume preserves database data when the container is stopped or recreated. Avoid using `docker compose down -v` unless you intentionally want to remove the volume.

## 7. Automated Testing

Run the complete test suite:

```bash
python -m pytest -v
```

The project includes **25 automated tests** covering:

| Test Category | Tests |
|---|---:|
| Application and authentication | 8 |
| Demand forecasting | 7 |
| Expiry risk prediction | 6 |
| Redistribution advisor | 4 |
| **Total** | **25** |

**Latest verification result:** 25 passed.

## 8. Database Backup

Run the backup script:

```bash
python scripts/backup_database.py
```

The script:
- Creates a consistent backup from the running Docker database.
- Saves a timestamped backup in the `backups/` directory.
- Verifies database integrity.
- Reports the number of products, users, and transactions.

Database files and backups are excluded from Git using `.gitignore`.

## 9. GitHub Actions Workflows

| Workflow | Trigger | Purpose |
|---|---|---|
| MedStock CI Pipeline | Push and Pull Request to main/development | Run tests and build Docker image |
| MedStock CD Pipeline | Push to development | Deploy locally using the self-hosted runner |

GitHub Repository:

https://github.com/nikhiladevapatla-gif/MedStock

## 10. Future Enhancements

- Scheduled automated database backups.
- Cloud deployment.
- Role-based access for multiple pharmacy users.
- Integration with real pharmacy inventory systems.
- Improved demand forecasting using larger historical datasets.
- Automated backup retention and restoration procedures.

## 11. Conclusion

MedStock demonstrates how DevOps practices can be integrated into a healthcare inventory management application.

By combining inventory management, expiry risk prediction, demand forecasting, and intelligent redistribution with Git-based version control, automated testing, CI/CD pipelines, Docker containerization, monitoring, and database recovery, the project provides an end-to-end demonstration of modern DevOps practices.

The project emphasizes deployment consistency, data persistence, application reliability, and maintainability.
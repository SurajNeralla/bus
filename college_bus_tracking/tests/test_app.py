"""Functional tests for College Bus Live Tracking Dashboard (Mid-Term Prototype)."""

import os
import re
import sys
import tempfile

import pytest

# Ensure project root is on sys.path
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)


@pytest.fixture
def client():
    """Create a Flask test client backed by a temporary SQLite database."""
    db_fd, db_path = tempfile.mkstemp(suffix=".db")
    os.close(db_fd)
    os.environ["DATABASE_PATH"] = db_path

    from database import init_db
    init_db()

    from app import app
    app.config["TESTING"] = True

    with app.test_client() as test_client:
        yield test_client

    if os.path.exists(db_path):
        os.remove(db_path)


def extract_csrf(html_bytes):
    """Extract CSRF token from rendered HTML."""
    html = html_bytes.decode("utf-8")
    match = re.search(r'name="csrf_token"\s+value="([^"]+)"', html)
    if match:
        return match.group(1)
    meta = re.search(r'<meta\s+name="csrf-token"\s+content="([^"]+)"', html)
    return meta.group(1) if meta else ""


def login(client, email, password, role=None):
    """Helper to log in through /login with CSRF token."""
    resp = client.get("/login")
    token = extract_csrf(resp.data)
    return client.post(
        "/login",
        data={"email": email, "password": password, "csrf_token": token},
        follow_redirects=True,
    )


def test_student_login_and_logout(client):
    resp = login(client, "student@college.edu", "Student@123", "student")
    assert resp.status_code == 200
    assert b"Student Dashboard" in resp.data
    assert b"Simulated GPS Tracking" in resp.data
    assert b"Not Available" in resp.data

    logout_resp = client.get("/logout", follow_redirects=True)
    assert b"You have been logged out" in logout_resp.data


def test_admin_login_and_dashboard(client):
    resp = login(client, "admin@college.edu", "Admin@123", "admin")
    assert resp.status_code == 200
    assert b"Administrator Dashboard" in resp.data
    assert b"Total Buses" in resp.data


def test_invalid_password_rejected(client):
    resp = login(client, "student@college.edu", "WrongPass")
    assert resp.status_code == 401
    assert b"Invalid email or password" in resp.data


def test_student_cannot_access_admin_pages(client):
    login(client, "student@college.edu", "Student@123", "student")
    resp = client.get("/admin/dashboard", follow_redirects=True)
    assert b"Unauthorized access" in resp.data
    assert b"Student Dashboard" in resp.data


def test_bus_crud_operations(client):
    login(client, "admin@college.edu", "Admin@123", "admin")
    page = client.get("/admin/buses")
    token = extract_csrf(page.data)

    # Add bus
    add_resp = client.post(
        "/admin/buses",
        data={
            "csrf_token": token,
            "bus_number": "BUS-999",
            "vehicle_number": "TS09UB9999",
            "capacity": "40",
            "driver_id": "1",
            "route_id": "1",
            "status": "Stopped",
        },
        follow_redirects=True,
    )
    assert b"Bus added successfully" in add_resp.data
    assert b"BUS-999" in add_resp.data

    # Edit bus (id=4)
    edit_resp = client.post(
        "/admin/buses/4/edit",
        data={
            "csrf_token": token,
            "bus_number": "BUS-999E",
            "vehicle_number": "TS09UB9999",
            "capacity": "42",
            "driver_id": "1",
            "route_id": "1",
            "status": "Running",
        },
        follow_redirects=True,
    )
    assert b"Bus updated successfully" in edit_resp.data
    assert b"BUS-999E" in edit_resp.data

    # Delete bus (id=4)
    del_resp = client.post(
        "/admin/buses/4/delete",
        data={"csrf_token": token},
        follow_redirects=True,
    )
    assert b"Bus deleted successfully" in del_resp.data


def test_driver_route_stop_and_trip_lifecycle(client):
    login(client, "admin@college.edu", "Admin@123", "admin")
    page = client.get("/admin/drivers")
    token = extract_csrf(page.data)

    # Add driver
    d_resp = client.post(
        "/admin/drivers",
        data={
            "csrf_token": token,
            "name": "Kiran Rao",
            "phone": "9988776655",
            "license_number": "TS09-DL-2024-998877",
        },
        follow_redirects=True,
    )
    assert b"Driver added successfully" in d_resp.data

    # Add route
    r_resp = client.post(
        "/admin/routes",
        data={
            "csrf_token": token,
            "route_name": "Route D (Sample)",
            "source": "Madhapur",
            "destination": "College Campus",
        },
        follow_redirects=True,
    )
    assert b"Route added successfully" in r_resp.data

    # Add stop
    s_resp = client.post(
        "/admin/stops",
        data={
            "csrf_token": token,
            "route_id": "4",
            "stop_name": "Hitech City",
            "latitude": "17.4435",
            "longitude": "78.3772",
            "stop_order": "1",
        },
        follow_redirects=True,
    )
    assert b"Pickup stop added successfully" in s_resp.data

    # Start trip (trip_id=2 is Scheduled in seed data)
    start_resp = client.post(
        "/api/trips/2/start",
        headers={"X-CSRFToken": token, "Accept": "application/json"},
    )
    assert start_resp.status_code == 200
    assert start_resp.get_json()["status"] == "Running"

    # Fetch simulated location
    loc_resp = client.get("/api/buses/2/location")
    assert loc_resp.status_code == 200
    loc_data = loc_resp.get_json()
    assert loc_data["simulated"] is True
    assert loc_data["latitude"] is not None

    # Complete trip
    comp_resp = client.post(
        "/api/trips/2/complete",
        headers={"X-CSRFToken": token, "Accept": "application/json"},
    )
    assert comp_resp.status_code == 200
    assert comp_resp.get_json()["status"] == "Completed"


def test_seed_data_not_duplicated(client):
    from database import get_connection, init_db

    init_db()
    conn = get_connection()
    try:
        users = conn.execute("SELECT COUNT(*) FROM Users").fetchone()[0]
        buses = conn.execute("SELECT COUNT(*) FROM Buses").fetchone()[0]
        routes = conn.execute("SELECT COUNT(*) FROM Routes").fetchone()[0]
        stops = conn.execute("SELECT COUNT(*) FROM Stops").fetchone()[0]
    finally:
        conn.close()

    assert users == 2
    assert buses == 3
    assert routes == 3
    assert stops == 12

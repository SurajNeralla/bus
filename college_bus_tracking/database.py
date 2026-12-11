"""SQLite database initialization, connection helper, and seed data."""

import os
import sqlite3
from datetime import datetime, timezone
from werkzeug.security import generate_password_hash

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_DB_PATH = os.path.join(BASE_DIR, "college_bus_tracking.db")


def get_db_path():
    """Return the configured SQLite database path (uses /tmp on Vercel)."""
    if os.environ.get("DATABASE_PATH"):
        return os.environ["DATABASE_PATH"]
    if os.environ.get("VERCEL"):
        return "/tmp/college_bus_tracking.db"
    return DEFAULT_DB_PATH


def get_connection():
    """Create a SQLite connection with foreign keys enabled and Row factory."""
    conn = sqlite3.connect(get_db_path())
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db():
    """Create all six required tables and insert initial demo data if empty."""
    conn = get_connection()
    try:
        cursor = conn.cursor()

        cursor.executescript(
            """
            CREATE TABLE IF NOT EXISTS Users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL CHECK (role IN ('admin', 'student'))
            );

            CREATE TABLE IF NOT EXISTS Drivers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                phone TEXT NOT NULL,
                license_number TEXT NOT NULL UNIQUE
            );

            CREATE TABLE IF NOT EXISTS Routes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                route_name TEXT NOT NULL UNIQUE,
                source TEXT NOT NULL,
                destination TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS Buses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                bus_number TEXT NOT NULL UNIQUE,
                vehicle_number TEXT NOT NULL UNIQUE,
                capacity INTEGER NOT NULL CHECK (capacity > 0),
                driver_id INTEGER,
                route_id INTEGER,
                status TEXT NOT NULL DEFAULT 'Stopped' CHECK (status IN ('Running', 'Stopped')),
                FOREIGN KEY (driver_id) REFERENCES Drivers(id) ON DELETE RESTRICT,
                FOREIGN KEY (route_id) REFERENCES Routes(id) ON DELETE RESTRICT
            );

            CREATE TABLE IF NOT EXISTS Stops (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                route_id INTEGER NOT NULL,
                stop_name TEXT NOT NULL,
                latitude REAL NOT NULL,
                longitude REAL NOT NULL,
                stop_order INTEGER NOT NULL CHECK (stop_order > 0),
                FOREIGN KEY (route_id) REFERENCES Routes(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS Trips (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                bus_id INTEGER NOT NULL,
                shift TEXT NOT NULL CHECK (shift IN ('Morning', 'Evening')),
                status TEXT NOT NULL DEFAULT 'Scheduled' CHECK (status IN ('Scheduled', 'Running', 'Completed')),
                started_at TEXT,
                latitude REAL,
                longitude REAL,
                updated_at TEXT,
                FOREIGN KEY (bus_id) REFERENCES Buses(id) ON DELETE RESTRICT
            );
            """
        )

        # Seed only if Users table is empty (prevents duplicate records on restart)
        user_count = cursor.execute("SELECT COUNT(*) FROM Users").fetchone()[0]
        if user_count == 0:
            _seed_demo_data(cursor)

        conn.commit()
    finally:
        conn.close()


def _seed_demo_data(cursor):
    """Insert demonstration accounts, drivers, routes, stops, buses, and trips."""
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")

    # 1. Users (1 Admin, 1 Student)
    cursor.execute(
        "INSERT INTO Users (name, email, password_hash, role) VALUES (?, ?, ?, ?)",
        ("Transport Administrator", "admin@college.edu", generate_password_hash("Admin@123"), "admin"),
    )
    cursor.execute(
        "INSERT INTO Users (name, email, password_hash, role) VALUES (?, ?, ?, ?)",
        ("Botuku Ushasree", "student@college.edu", generate_password_hash("Student@123"), "student"),
    )

    # 2. Drivers (3 fictional drivers)
    drivers = [
        ("Ramesh Kumar", "9876543210", "TS09-DL-2019-001122"),
        ("Suresh Reddy", "9876543211", "TS09-DL-2020-003344"),
        ("Mahesh Babu", "9876543212", "TS09-DL-2021-005566"),
    ]
    cursor.executemany(
        "INSERT INTO Drivers (name, phone, license_number) VALUES (?, ?, ?)",
        drivers,
    )

    # 3. Routes (3 sample Hyderabad routes)
    routes = [
        ("Route A (Sample)", "Kukatpally", "College Campus"),
        ("Route B (Sample)", "Ameerpet", "College Campus"),
        ("Route C (Sample)", "Secunderabad", "College Campus"),
    ]
    cursor.executemany(
        "INSERT INTO Routes (route_name, source, destination) VALUES (?, ?, ?)",
        routes,
    )

    # 4. Stops (12 sample pickup stops, 4 per route)
    stops = [
        # Route A: Kukatpally -> JNTU -> Miyapur -> College Campus
        (1, "Kukatpally", 17.4849, 78.4138, 1),
        (1, "JNTU", 17.4933, 78.3914, 2),
        (1, "Miyapur", 17.4968, 78.3614, 3),
        (1, "College Campus", 17.5200, 78.3300, 4),
        # Route B: Ameerpet -> SR Nagar -> Erragadda -> College Campus
        (2, "Ameerpet", 17.4375, 78.4482, 1),
        (2, "SR Nagar", 17.4436, 78.4411, 2),
        (2, "Erragadda", 17.4547, 78.4295, 3),
        (2, "College Campus", 17.5200, 78.3300, 4),
        # Route C: Secunderabad -> Begumpet -> Paradise -> College Campus
        (3, "Secunderabad", 17.4399, 78.4983, 1),
        (3, "Paradise", 17.4416, 78.4836, 2),
        (3, "Begumpet", 17.4447, 78.4664, 3),
        (3, "College Campus", 17.5200, 78.3300, 4),
    ]
    cursor.executemany(
        "INSERT INTO Stops (route_id, stop_name, latitude, longitude, stop_order) VALUES (?, ?, ?, ?, ?)",
        stops,
    )

    # 5. Buses (3 buses)
    buses = [
        ("BUS-101", "TS09UB1001", 45, 1, 1, "Running"),
        ("BUS-102", "TS09UB1002", 45, 2, 2, "Stopped"),
        ("BUS-103", "TS09UB1003", 50, 3, 3, "Stopped"),
    ]
    cursor.executemany(
        "INSERT INTO Buses (bus_number, vehicle_number, capacity, driver_id, route_id, status) VALUES (?, ?, ?, ?, ?, ?)",
        buses,
    )

    # 6. Trips (sample morning & evening trips)
    trips = [
        (1, "Morning", "Running", now_iso, 17.4849, 78.4138, now_iso),
        (2, "Morning", "Scheduled", None, 17.4375, 78.4482, now_iso),
        (3, "Evening", "Completed", now_iso, 17.5200, 78.3300, now_iso),
    ]
    cursor.executemany(
        "INSERT INTO Trips (bus_id, shift, status, started_at, latitude, longitude, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
        trips,
    )

"""Main Flask application for College Bus Live Tracking Dashboard (Mid-Term Prototype)."""

import os
import secrets
import sqlite3
from datetime import datetime, timezone
from functools import wraps

from dotenv import load_dotenv
from flask import (
    Flask,
    abort,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash

from database import get_connection, init_db
from simulation import update_running_trip_location

load_dotenv()

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY") or "college-bus-tracking-midterm-secret-key"
GOOGLE_MAPS_API_KEY = os.environ.get("GOOGLE_MAPS_API_KEY", "").strip()

# Initialize SQLite database and seed demo data on startup
init_db()


# ---------------------------------------------------------------------------
# Security Helpers: CSRF Protection & Role-Based Access Control
# ---------------------------------------------------------------------------


def generate_csrf_token():
    """Generate and store a per-session CSRF token."""
    if "_csrf_token" not in session:
        session["_csrf_token"] = secrets.token_hex(32)
    return session["_csrf_token"]


app.jinja_env.globals["csrf_token"] = generate_csrf_token


def validate_csrf():
    """Validate CSRF token on state-changing requests."""
    token = session.get("_csrf_token")
    submitted = request.form.get("csrf_token") or request.headers.get("X-CSRFToken")
    if not token or not submitted or not secrets.compare_digest(token, submitted):
        abort(400, description="Invalid or missing CSRF token.")


def login_required(view):
    """Require an authenticated user session."""

    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            flash("Please log in to continue.", "error")
            return redirect(url_for("login"))
        return view(*args, **kwargs)

    return wrapped


def admin_required(view):
    """Require an authenticated administrator session."""

    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            flash("Please log in to continue.", "error")
            return redirect(url_for("login"))
        if session.get("role") != "admin":
            flash("Unauthorized access. Administrator privileges required.", "error")
            return redirect(url_for("student_dashboard"))
        return view(*args, **kwargs)

    return wrapped


def api_login_required(view):
    """Require an authenticated session for JSON API endpoints."""

    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            return jsonify({"error": "Authentication required"}), 401
        return view(*args, **kwargs)

    return wrapped


def api_admin_required(view):
    """Require an administrator session for JSON API endpoints."""

    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            return jsonify({"error": "Authentication required"}), 401
        if session.get("role") != "admin":
            return jsonify({"error": "Administrator privileges required"}), 403
        return view(*args, **kwargs)

    return wrapped


# ---------------------------------------------------------------------------
# Authentication Routes
# ---------------------------------------------------------------------------


@app.route("/")
def index():
    """Redirect root to appropriate dashboard or login page."""
    if "user_id" in session:
        if session.get("role") == "admin":
            return redirect(url_for("admin_dashboard"))
        return redirect(url_for("student_dashboard"))
    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    """Common login page for Student and Administrator roles."""
    if request.method == "POST":
        validate_csrf()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not email or not password:
            flash("Please provide both email and password.", "error")
            return render_template("login.html"), 400

        conn = get_connection()
        try:
            user = conn.execute(
                "SELECT id, name, email, password_hash, role FROM Users WHERE email = ?",
                (email,),
            ).fetchone()
        finally:
            conn.close()

        if user and check_password_hash(user["password_hash"], password):
            session.clear()
            session["user_id"] = user["id"]
            session["user_name"] = user["name"]
            session["user_email"] = user["email"]
            session["role"] = user["role"]
            generate_csrf_token()
            if user["role"] == "admin":
                return redirect(url_for("admin_dashboard"))
            return redirect(url_for("student_dashboard"))

        flash("Invalid email or password.", "error")
        return render_template("login.html"), 401

    return render_template("login.html")


@app.route("/logout", methods=["POST", "GET"])
def logout():
    """Clear user session and redirect to login page."""
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("login"))


# ---------------------------------------------------------------------------
# Student Dashboard
# ---------------------------------------------------------------------------


@app.route("/student/dashboard")
@login_required
def student_dashboard():
    """Read-only student dashboard with live simulated tracking."""
    conn = get_connection()
    try:
        total_buses = conn.execute("SELECT COUNT(*) FROM Buses").fetchone()[0]
        active_buses = conn.execute(
            "SELECT COUNT(*) FROM Buses WHERE status = 'Running'"
        ).fetchone()[0]
        total_routes = conn.execute("SELECT COUNT(*) FROM Routes").fetchone()[0]

        buses = conn.execute(
            """
            SELECT b.id, b.bus_number, b.vehicle_number, b.capacity, b.status,
                   d.name AS driver_name,
                   r.id AS route_id, r.route_name, r.source, r.destination
            FROM Buses b
            LEFT JOIN Drivers d ON b.driver_id = d.id
            LEFT JOIN Routes r ON b.route_id = r.id
            ORDER BY b.bus_number ASC
            """
        ).fetchall()

        routes = conn.execute(
            "SELECT id, route_name, source, destination FROM Routes ORDER BY id ASC"
        ).fetchall()

        stops = conn.execute(
            """
            SELECT s.id, s.route_id, s.stop_name, s.latitude, s.longitude, s.stop_order,
                   r.route_name
            FROM Stops s
            JOIN Routes r ON s.route_id = r.id
            ORDER BY s.route_id ASC, s.stop_order ASC
            """
        ).fetchall()

        trips = conn.execute(
            """
            SELECT t.id, t.bus_id, t.shift, t.status, t.started_at, t.updated_at,
                   b.bus_number, r.route_name
            FROM Trips t
            JOIN Buses b ON t.bus_id = b.id
            LEFT JOIN Routes r ON b.route_id = r.id
            ORDER BY t.id DESC
            """
        ).fetchall()
    finally:
        conn.close()

    return render_template(
        "student_dashboard.html",
        total_buses=total_buses,
        active_buses=active_buses,
        total_routes=total_routes,
        buses=buses,
        routes=routes,
        stops=stops,
        trips=trips,
        google_maps_api_key=GOOGLE_MAPS_API_KEY,
    )


# ---------------------------------------------------------------------------
# Administrator Dashboard & CRUD Modules
# ---------------------------------------------------------------------------


@app.route("/admin/dashboard")
@admin_required
def admin_dashboard():
    """Administrator overview dashboard with database-driven statistics."""
    conn = get_connection()
    try:
        stats = {
            "total_buses": conn.execute("SELECT COUNT(*) FROM Buses").fetchone()[0],
            "total_drivers": conn.execute("SELECT COUNT(*) FROM Drivers").fetchone()[0],
            "total_routes": conn.execute("SELECT COUNT(*) FROM Routes").fetchone()[0],
            "active_trips": conn.execute(
                "SELECT COUNT(*) FROM Trips WHERE status = 'Running'"
            ).fetchone()[0],
            "running_buses": conn.execute(
                "SELECT COUNT(*) FROM Buses WHERE status = 'Running'"
            ).fetchone()[0],
            "stopped_buses": conn.execute(
                "SELECT COUNT(*) FROM Buses WHERE status = 'Stopped'"
            ).fetchone()[0],
        }

        bus_overview = conn.execute(
            """
            SELECT b.id, b.bus_number, b.vehicle_number, b.status AS bus_status,
                   r.route_name, d.name AS driver_name,
                   (SELECT t.status FROM Trips t WHERE t.bus_id = b.id ORDER BY t.id DESC LIMIT 1) AS trip_status,
                   (SELECT t.shift FROM Trips t WHERE t.bus_id = b.id ORDER BY t.id DESC LIMIT 1) AS trip_shift
            FROM Buses b
            LEFT JOIN Routes r ON b.route_id = r.id
            LEFT JOIN Drivers d ON b.driver_id = d.id
            ORDER BY b.id ASC
            """
        ).fetchall()
    finally:
        conn.close()

    return render_template("admin_dashboard.html", stats=stats, bus_overview=bus_overview)


@app.route("/admin/buses", methods=["GET", "POST"])
@admin_required
def manage_buses():
    """Create and list buses."""
    conn = get_connection()
    try:
        if request.method == "POST":
            validate_csrf()
            bus_number = request.form.get("bus_number", "").strip().upper()
            vehicle_number = request.form.get("vehicle_number", "").strip().upper()
            capacity_raw = request.form.get("capacity", "").strip()
            driver_id = request.form.get("driver_id") or None
            route_id = request.form.get("route_id") or None
            status = request.form.get("status", "Stopped").strip()

            if not bus_number or not vehicle_number or status not in ("Running", "Stopped"):
                flash("Please provide valid bus number, vehicle number, and status.", "error")
                return redirect(url_for("manage_buses"))

            try:
                capacity = int(capacity_raw)
                if capacity <= 0:
                    raise ValueError
            except ValueError:
                flash("Seating capacity must be a positive integer.", "error")
                return redirect(url_for("manage_buses"))

            try:
                conn.execute(
                    """
                    INSERT INTO Buses (bus_number, vehicle_number, capacity, driver_id, route_id, status)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (bus_number, vehicle_number, capacity, driver_id, route_id, status),
                )
                conn.commit()
                flash("Bus added successfully.", "success")
            except sqlite3.IntegrityError:
                flash("Bus number or vehicle registration number already exists.", "error")
            return redirect(url_for("manage_buses"))

        buses = conn.execute(
            """
            SELECT b.*, d.name AS driver_name, r.route_name
            FROM Buses b
            LEFT JOIN Drivers d ON b.driver_id = d.id
            LEFT JOIN Routes r ON b.route_id = r.id
            ORDER BY b.id ASC
            """
        ).fetchall()
        drivers = conn.execute("SELECT id, name FROM Drivers ORDER BY name ASC").fetchall()
        routes = conn.execute("SELECT id, route_name FROM Routes ORDER BY id ASC").fetchall()
    finally:
        conn.close()

    return render_template("buses.html", buses=buses, drivers=drivers, routes=routes)


@app.route("/admin/buses/<int:bus_id>/edit", methods=["POST"])
@admin_required
def edit_bus(bus_id):
    """Update an existing bus record."""
    validate_csrf()
    bus_number = request.form.get("bus_number", "").strip().upper()
    vehicle_number = request.form.get("vehicle_number", "").strip().upper()
    capacity_raw = request.form.get("capacity", "").strip()
    driver_id = request.form.get("driver_id") or None
    route_id = request.form.get("route_id") or None
    status = request.form.get("status", "Stopped").strip()

    if not bus_number or not vehicle_number or status not in ("Running", "Stopped"):
        flash("Invalid bus details provided.", "error")
        return redirect(url_for("manage_buses"))

    try:
        capacity = int(capacity_raw)
        if capacity <= 0:
            raise ValueError
    except ValueError:
        flash("Seating capacity must be a positive integer.", "error")
        return redirect(url_for("manage_buses"))

    conn = get_connection()
    try:
        conn.execute(
            """
            UPDATE Buses
            SET bus_number = ?, vehicle_number = ?, capacity = ?, driver_id = ?, route_id = ?, status = ?
            WHERE id = ?
            """,
            (bus_number, vehicle_number, capacity, driver_id, route_id, status, bus_id),
        )
        conn.commit()
        flash("Bus updated successfully.", "success")
    except sqlite3.IntegrityError:
        flash("Duplicate bus number or vehicle registration number.", "error")
    finally:
        conn.close()
    return redirect(url_for("manage_buses"))


@app.route("/admin/buses/<int:bus_id>/delete", methods=["POST"])
@admin_required
def delete_bus(bus_id):
    """Delete a bus if not referenced by trips."""
    validate_csrf()
    conn = get_connection()
    try:
        conn.execute("DELETE FROM Buses WHERE id = ?", (bus_id,))
        conn.commit()
        flash("Bus deleted successfully.", "success")
    except sqlite3.IntegrityError:
        flash("Cannot delete bus because it is referenced by existing trips.", "error")
    finally:
        conn.close()
    return redirect(url_for("manage_buses"))


@app.route("/admin/drivers", methods=["GET", "POST"])
@admin_required
def manage_drivers():
    """Create and list drivers."""
    conn = get_connection()
    try:
        if request.method == "POST":
            validate_csrf()
            name = request.form.get("name", "").strip()
            phone = request.form.get("phone", "").strip()
            license_number = request.form.get("license_number", "").strip().upper()

            if not name or not phone or not license_number or len(phone) < 10:
                flash("Please enter valid driver name, phone number, and licence number.", "error")
                return redirect(url_for("manage_drivers"))

            try:
                conn.execute(
                    "INSERT INTO Drivers (name, phone, license_number) VALUES (?, ?, ?)",
                    (name, phone, license_number),
                )
                conn.commit()
                flash("Driver added successfully.", "success")
            except sqlite3.IntegrityError:
                flash("Licence number already exists.", "error")
            return redirect(url_for("manage_drivers"))

        drivers = conn.execute("SELECT * FROM Drivers ORDER BY id ASC").fetchall()
    finally:
        conn.close()

    return render_template("drivers.html", drivers=drivers)


@app.route("/admin/drivers/<int:driver_id>/edit", methods=["POST"])
@admin_required
def edit_driver(driver_id):
    """Update driver details."""
    validate_csrf()
    name = request.form.get("name", "").strip()
    phone = request.form.get("phone", "").strip()
    license_number = request.form.get("license_number", "").strip().upper()

    if not name or not phone or not license_number or len(phone) < 10:
        flash("Invalid driver details.", "error")
        return redirect(url_for("manage_drivers"))

    conn = get_connection()
    try:
        conn.execute(
            "UPDATE Drivers SET name = ?, phone = ?, license_number = ? WHERE id = ?",
            (name, phone, license_number, driver_id),
        )
        conn.commit()
        flash("Driver updated successfully.", "success")
    except sqlite3.IntegrityError:
        flash("Licence number already exists.", "error")
    finally:
        conn.close()
    return redirect(url_for("manage_drivers"))


@app.route("/admin/drivers/<int:driver_id>/delete", methods=["POST"])
@admin_required
def delete_driver(driver_id):
    """Delete a driver if not assigned to any bus."""
    validate_csrf()
    conn = get_connection()
    try:
        conn.execute("DELETE FROM Drivers WHERE id = ?", (driver_id,))
        conn.commit()
        flash("Driver deleted successfully.", "success")
    except sqlite3.IntegrityError:
        flash("Cannot delete driver because they are assigned to a bus.", "error")
    finally:
        conn.close()
    return redirect(url_for("manage_drivers"))


@app.route("/admin/routes", methods=["GET", "POST"])
@admin_required
def manage_routes():
    """Create and list bus routes."""
    conn = get_connection()
    try:
        if request.method == "POST":
            validate_csrf()
            route_name = request.form.get("route_name", "").strip()
            source = request.form.get("source", "").strip()
            destination = request.form.get("destination", "").strip()

            if not route_name or not source or not destination:
                flash("All route fields are required.", "error")
                return redirect(url_for("manage_routes"))

            try:
                conn.execute(
                    "INSERT INTO Routes (route_name, source, destination) VALUES (?, ?, ?)",
                    (route_name, source, destination),
                )
                conn.commit()
                flash("Route added successfully.", "success")
            except sqlite3.IntegrityError:
                flash("Route name already exists.", "error")
            return redirect(url_for("manage_routes"))

        routes = conn.execute("SELECT * FROM Routes ORDER BY id ASC").fetchall()
    finally:
        conn.close()

    return render_template("routes.html", routes=routes)


@app.route("/admin/routes/<int:route_id>/edit", methods=["POST"])
@admin_required
def edit_route(route_id):
    """Update a route."""
    validate_csrf()
    route_name = request.form.get("route_name", "").strip()
    source = request.form.get("source", "").strip()
    destination = request.form.get("destination", "").strip()

    if not route_name or not source or not destination:
        flash("All route fields are required.", "error")
        return redirect(url_for("manage_routes"))

    conn = get_connection()
    try:
        conn.execute(
            "UPDATE Routes SET route_name = ?, source = ?, destination = ? WHERE id = ?",
            (route_name, source, destination, route_id),
        )
        conn.commit()
        flash("Route updated successfully.", "success")
    except sqlite3.IntegrityError:
        flash("Route name already exists.", "error")
    finally:
        conn.close()
    return redirect(url_for("manage_routes"))


@app.route("/admin/routes/<int:route_id>/delete", methods=["POST"])
@admin_required
def delete_route(route_id):
    """Delete a route if not assigned to any bus."""
    validate_csrf()
    conn = get_connection()
    try:
        conn.execute("DELETE FROM Routes WHERE id = ?", (route_id,))
        conn.commit()
        flash("Route deleted successfully.", "success")
    except sqlite3.IntegrityError:
        flash("Cannot delete route because it is assigned to a bus.", "error")
    finally:
        conn.close()
    return redirect(url_for("manage_routes"))


@app.route("/admin/stops", methods=["GET", "POST"])
@admin_required
def manage_stops():
    """Create and list pickup stops."""
    conn = get_connection()
    try:
        if request.method == "POST":
            validate_csrf()
            route_id = request.form.get("route_id", "").strip()
            stop_name = request.form.get("stop_name", "").strip()
            lat_raw = request.form.get("latitude", "").strip()
            lng_raw = request.form.get("longitude", "").strip()
            order_raw = request.form.get("stop_order", "").strip()

            try:
                lat = float(lat_raw)
                lng = float(lng_raw)
                stop_order = int(order_raw)
                if not (-90 <= lat <= 90 and -180 <= lng <= 180 and stop_order > 0):
                    raise ValueError
            except ValueError:
                flash("Please enter valid latitude (-90 to 90), longitude (-180 to 180), and stop order (> 0).", "error")
                return redirect(url_for("manage_stops"))

            if not route_id or not stop_name:
                flash("Route and stop name are required.", "error")
                return redirect(url_for("manage_stops"))

            conn.execute(
                "INSERT INTO Stops (route_id, stop_name, latitude, longitude, stop_order) VALUES (?, ?, ?, ?, ?)",
                (route_id, stop_name, lat, lng, stop_order),
            )
            conn.commit()
            flash("Pickup stop added successfully.", "success")
            return redirect(url_for("manage_stops"))

        stops = conn.execute(
            """
            SELECT s.*, r.route_name
            FROM Stops s
            JOIN Routes r ON s.route_id = r.id
            ORDER BY s.route_id ASC, s.stop_order ASC
            """
        ).fetchall()
        routes = conn.execute("SELECT id, route_name FROM Routes ORDER BY id ASC").fetchall()
    finally:
        conn.close()

    return render_template("stops.html", stops=stops, routes=routes)


@app.route("/admin/stops/<int:stop_id>/edit", methods=["POST"])
@admin_required
def edit_stop(stop_id):
    """Update a pickup stop."""
    validate_csrf()
    route_id = request.form.get("route_id", "").strip()
    stop_name = request.form.get("stop_name", "").strip()
    try:
        lat = float(request.form.get("latitude", "").strip())
        lng = float(request.form.get("longitude", "").strip())
        stop_order = int(request.form.get("stop_order", "").strip())
        if not (-90 <= lat <= 90 and -180 <= lng <= 180 and stop_order > 0):
            raise ValueError
    except ValueError:
        flash("Invalid coordinates or stop order.", "error")
        return redirect(url_for("manage_stops"))

    conn = get_connection()
    try:
        conn.execute(
            "UPDATE Stops SET route_id = ?, stop_name = ?, latitude = ?, longitude = ?, stop_order = ? WHERE id = ?",
            (route_id, stop_name, lat, lng, stop_order, stop_id),
        )
        conn.commit()
        flash("Pickup stop updated successfully.", "success")
    finally:
        conn.close()
    return redirect(url_for("manage_stops"))


@app.route("/admin/stops/<int:stop_id>/delete", methods=["POST"])
@admin_required
def delete_stop(stop_id):
    """Delete a pickup stop."""
    validate_csrf()
    conn = get_connection()
    try:
        conn.execute("DELETE FROM Stops WHERE id = ?", (stop_id,))
        conn.commit()
        flash("Pickup stop deleted successfully.", "success")
    finally:
        conn.close()
    return redirect(url_for("manage_stops"))


@app.route("/admin/trips", methods=["GET", "POST"])
@admin_required
def manage_trips():
    """Create and manage bus trips."""
    conn = get_connection()
    try:
        if request.method == "POST":
            validate_csrf()
            bus_id = request.form.get("bus_id", "").strip()
            shift = request.form.get("shift", "").strip()

            if not bus_id or shift not in ("Morning", "Evening"):
                flash("Please select a valid bus and shift (Morning or Evening).", "error")
                return redirect(url_for("manage_trips"))

            now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
            conn.execute(
                """
                INSERT INTO Trips (bus_id, shift, status, started_at, latitude, longitude, updated_at)
                VALUES (?, ?, 'Scheduled', NULL, NULL, NULL, ?)
                """,
                (bus_id, shift, now_iso),
            )
            conn.commit()
            flash("Trip scheduled successfully.", "success")
            return redirect(url_for("manage_trips"))

        trips = conn.execute(
            """
            SELECT t.*, b.bus_number, r.route_name
            FROM Trips t
            JOIN Buses b ON t.bus_id = b.id
            LEFT JOIN Routes r ON b.route_id = r.id
            ORDER BY t.id DESC
            """
        ).fetchall()
        buses = conn.execute("SELECT id, bus_number FROM Buses ORDER BY bus_number ASC").fetchall()
    finally:
        conn.close()

    return render_template("trips.html", trips=trips, buses=buses)


@app.route("/admin/tracking")
@admin_required
def admin_tracking():
    """Administrator live bus tracking view."""
    conn = get_connection()
    try:
        buses = conn.execute(
            """
            SELECT b.id, b.bus_number, b.vehicle_number, b.status,
                   d.name AS driver_name, r.id AS route_id, r.route_name, r.source, r.destination
            FROM Buses b
            LEFT JOIN Drivers d ON b.driver_id = d.id
            LEFT JOIN Routes r ON b.route_id = r.id
            ORDER BY b.bus_number ASC
            """
        ).fetchall()
    finally:
        conn.close()

    return render_template(
        "tracking.html",
        buses=buses,
        google_maps_api_key=GOOGLE_MAPS_API_KEY,
    )


# ---------------------------------------------------------------------------
# JSON API Endpoints
# ---------------------------------------------------------------------------


@app.route("/api/buses", methods=["GET"])
@api_login_required
def api_buses():
    """Return all buses with route and driver name (no private driver details)."""
    conn = get_connection()
    try:
        rows = conn.execute(
            """
            SELECT b.id, b.bus_number, b.vehicle_number, b.capacity, b.status,
                   b.route_id, d.name AS driver_name,
                   r.route_name, r.source, r.destination
            FROM Buses b
            LEFT JOIN Drivers d ON b.driver_id = d.id
            LEFT JOIN Routes r ON b.route_id = r.id
            ORDER BY b.bus_number ASC
            """
        ).fetchall()
        return jsonify([dict(r) for r in rows])
    finally:
        conn.close()


@app.route("/api/routes", methods=["GET"])
@api_login_required
def api_routes():
    """Return all routes."""
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT id, route_name, source, destination FROM Routes ORDER BY id ASC"
        ).fetchall()
        return jsonify([dict(r) for r in rows])
    finally:
        conn.close()


@app.route("/api/routes/<int:route_id>/stops", methods=["GET"])
@api_login_required
def api_route_stops(route_id):
    """Return ordered pickup stops for a route."""
    conn = get_connection()
    try:
        route = conn.execute("SELECT id FROM Routes WHERE id = ?", (route_id,)).fetchone()
        if not route:
            return jsonify({"error": "Route not found"}), 404
        rows = conn.execute(
            "SELECT id, route_id, stop_name, latitude, longitude, stop_order "
            "FROM Stops WHERE route_id = ? ORDER BY stop_order ASC",
            (route_id,),
        ).fetchall()
        return jsonify([dict(r) for r in rows])
    finally:
        conn.close()


@app.route("/api/buses/<int:bus_id>/location", methods=["GET"])
@api_login_required
def api_bus_location(bus_id):
    """Return the latest simulated location for a bus."""
    conn = get_connection()
    try:
        bus = conn.execute(
            """
            SELECT b.id, b.bus_number, b.vehicle_number, b.status, b.route_id,
                   d.name AS driver_name, r.route_name, r.source, r.destination
            FROM Buses b
            LEFT JOIN Drivers d ON b.driver_id = d.id
            LEFT JOIN Routes r ON b.route_id = r.id
            WHERE b.id = ?
            """,
            (bus_id,),
        ).fetchone()
        if not bus:
            return jsonify({"error": "Bus not found"}), 404

        trip = conn.execute(
            "SELECT * FROM Trips WHERE bus_id = ? ORDER BY id DESC LIMIT 1",
            (bus_id,),
        ).fetchone()

        lat = trip["latitude"] if trip else None
        lng = trip["longitude"] if trip else None
        updated_at = trip["updated_at"] if trip else None
        trip_status = trip["status"] if trip else "No Trip"
        shift = trip["shift"] if trip else "-"

        if trip and trip["status"] == "Running":
            lat, lng, updated_at = update_running_trip_location(conn, trip)

        return jsonify(
            {
                "bus_id": bus["id"],
                "bus_number": bus["bus_number"],
                "vehicle_number": bus["vehicle_number"],
                "bus_status": bus["status"],
                "driver_name": bus["driver_name"],
                "route_id": bus["route_id"],
                "route_name": bus["route_name"],
                "source": bus["source"],
                "destination": bus["destination"],
                "trip_status": trip_status,
                "shift": shift,
                "latitude": lat,
                "longitude": lng,
                "updated_at": updated_at,
                "eta": "Not Available – Planned for Final Phase",
                "simulated": True,
            }
        )
    finally:
        conn.close()


@app.route("/api/buses/<int:bus_id>/trip", methods=["GET"])
@api_login_required
def api_bus_trip(bus_id):
    """Return the latest trip record for a bus."""
    conn = get_connection()
    try:
        trip = conn.execute(
            "SELECT id, bus_id, shift, status, started_at, latitude, longitude, updated_at "
            "FROM Trips WHERE bus_id = ? ORDER BY id DESC LIMIT 1",
            (bus_id,),
        ).fetchone()
        if not trip:
            return jsonify({"error": "No trip found for this bus"}), 404
        return jsonify(dict(trip))
    finally:
        conn.close()


@app.route("/api/trips/<int:trip_id>/start", methods=["POST"])
@api_admin_required
def api_start_trip(trip_id):
    """Start a scheduled trip and begin simulated movement."""
    validate_csrf()
    conn = get_connection()
    try:
        trip = conn.execute("SELECT * FROM Trips WHERE id = ?", (trip_id,)).fetchone()
        if not trip:
            return jsonify({"error": "Trip not found"}), 404

        if trip["status"] == "Running":
            return jsonify({"error": "Trip is already running"}), 400

        # Prevent more than one active trip for the same bus
        active = conn.execute(
            "SELECT id FROM Trips WHERE bus_id = ? AND status = 'Running' AND id != ?",
            (trip["bus_id"], trip_id),
        ).fetchone()
        if active:
            return jsonify({"error": "This bus already has an active running trip."}), 409

        bus = conn.execute("SELECT route_id FROM Buses WHERE id = ?", (trip["bus_id"],)).fetchone()
        first_stop = None
        if bus and bus["route_id"]:
            first_stop = conn.execute(
                "SELECT latitude, longitude FROM Stops WHERE route_id = ? ORDER BY stop_order ASC LIMIT 1",
                (bus["route_id"],),
            ).fetchone()

        lat = first_stop["latitude"] if first_stop else 17.4849
        lng = first_stop["longitude"] if first_stop else 78.4138
        now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")

        conn.execute(
            """
            UPDATE Trips
            SET status = 'Running', started_at = ?, latitude = ?, longitude = ?, updated_at = ?
            WHERE id = ?
            """,
            (now_iso, lat, lng, now_iso, trip_id),
        )
        conn.execute("UPDATE Buses SET status = 'Running' WHERE id = ?", (trip["bus_id"],))
        conn.commit()

        if request.headers.get("Accept", "").startswith("application/json") or request.is_json:
            return jsonify({"message": "Trip started", "trip_id": trip_id, "status": "Running"})
        flash("Trip started. Simulated GPS tracking is now active.", "success")
        return redirect(url_for("manage_trips"))
    finally:
        conn.close()


@app.route("/api/trips/<int:trip_id>/complete", methods=["POST"])
@api_admin_required
def api_complete_trip(trip_id):
    """Complete a running trip and stop simulated movement."""
    validate_csrf()
    conn = get_connection()
    try:
        trip = conn.execute("SELECT * FROM Trips WHERE id = ?", (trip_id,)).fetchone()
        if not trip:
            return jsonify({"error": "Trip not found"}), 404

        now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        conn.execute(
            "UPDATE Trips SET status = 'Completed', updated_at = ? WHERE id = ?",
            (now_iso, trip_id),
        )
        conn.execute("UPDATE Buses SET status = 'Stopped' WHERE id = ?", (trip["bus_id"],))
        conn.commit()

        if request.headers.get("Accept", "").startswith("application/json") or request.is_json:
            return jsonify({"message": "Trip completed", "trip_id": trip_id, "status": "Completed"})
        flash("Trip completed. Simulated GPS tracking stopped.", "success")
        return redirect(url_for("manage_trips"))
    finally:
        conn.close()


if __name__ == "__main__":
    app.run(debug=True, host="127.0.0.1", port=5000)

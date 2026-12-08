# College Bus Live Tracking Dashboard (Mid-Term Prototype)

**Student Name:** Botuku Ushasree  
**BITS ID:** 2022wa86110  
**Course Number:** CSIWZG628T  
**Degree:** M.Tech Computing Systems and Infrastructure – Wipro (WIMS)  
**Organization:** Wipro, VDC  
**Supervisor:** Jagadish Gambale  
**Research Area:** Web Development  

---

## 1. Project Introduction
The **College Bus Live Tracking Dashboard** is a centralized web application designed to help college students monitor bus locations, view assigned routes and pickup stops, and enable transport administrators to manage buses, drivers, routes, stops, and trips.

This repository represents the **approximately 50% mid-term milestone**. It uses **simulated GPS coordinates** on the backend rather than live smartphone GPS hardware.

## 2. Project Objectives
- Provide a role-based login system for Students and Administrators.
- Display a read-only Student Dashboard with live (simulated) bus tracking that refreshes every 5 seconds without reloading the page.
- Provide an Administrator Dashboard with full CRUD management for buses, drivers, routes, pickup stops, and trips.
- Support Google Maps JavaScript API visualization with an automatic HTML/CSS/SVG schematic fallback when no API key is configured.

## 3. Technology Stack
- **Frontend:** HTML5, CSS3, Vanilla JavaScript (Fetch API)
- **Backend:** Python 3, Flask, Werkzeug (password hashing & sessions)
- **Database:** SQLite (`college_bus_tracking.db`, auto-created at runtime)
- **Maps:** Google Maps JavaScript API (with SVG schematic fallback)

## 4. System Architecture
- `app.py`: Flask routes, session authentication, role-based access control, CSRF protection, and JSON API endpoints.
- `database.py`: SQLite schema creation (6 tables with foreign key enforcement) and idempotent demo seed data.
- `simulation.py`: Backend route interpolation and elapsed-time-based simulated GPS coordinate calculation.
- `templates/` & `static/`: Responsive navy/white/light-grey UI and 5-second Fetch API polling (`static/js/tracking.js`).

## 5. Implemented Modules
1. **Login & Authentication Module** (`/login`, `/logout`) with Werkzeug password hashing, Flask sessions, CSRF protection, and server-side RBAC.
2. **Student Dashboard** (`/student/dashboard`) with summary cards, bus selector, route/stop/trip tables, and 5-second simulated tracking.
3. **Administrator Dashboard** (`/admin/dashboard`) with database-computed statistics and bus overview.
4. **Bus Management** (`/admin/buses`) – Create, View, Edit, Delete with duplicate vehicle registration prevention.
5. **Driver Management** (`/admin/drivers`) – Create, View, Edit, Delete (phone & licence hidden from students).
6. **Route Management** (`/admin/routes`) – 3 sample Hyderabad routes (Route A, Route B, Route C).
7. **Pickup Stop Management** (`/admin/stops`) – 12+ ordered stops with latitude/longitude validation.
8. **Trip Management** (`/admin/trips`) – Schedule Morning/Evening trips, Start/Complete trips, prevent concurrent active trips per bus.

## 6. Database Structure
Six SQLite tables with foreign key enforcement (`PRAGMA foreign_keys = ON`):
- `Users` (`id`, `name`, `email`, `password_hash`, `role`)
- `Drivers` (`id`, `name`, `phone`, `license_number`)
- `Routes` (`id`, `route_name`, `source`, `destination`)
- `Buses` (`id`, `bus_number`, `vehicle_number`, `capacity`, `driver_id`, `route_id`, `status`)
- `Stops` (`id`, `route_id`, `stop_name`, `latitude`, `longitude`, `stop_order`)
- `Trips` (`id`, `bus_id`, `shift`, `status`, `started_at`, `latitude`, `longitude`, `updated_at`)

## 7. Installation & Execution Instructions
```bash
cd college_bus_tracking
pip install -r requirements.txt
# Optional: copy .env.example to .env and add GOOGLE_MAPS_API_KEY and SECRET_KEY
python app.py
```
Open `http://127.0.0.1:5000` in your browser.

## 8. Demo Login Credentials (Local Demonstration Only)
- **Student:** `student@college.edu` / `Student@123`
- **Administrator:** `admin@college.edu` / `Admin@123`

## 9. Simulated GPS Tracking Explanation
When an administrator starts a trip, `simulation.py` interpolates intermediate coordinates between the route's ordered pickup stops. Every 5 seconds, `tracking.js` calls `GET /api/buses/<bus_id>/location`, which computes the bus's position from elapsed trip time, persists it in SQLite, and updates the marker on the map (or SVG schematic fallback). Once the bus reaches the final stop, it remains at the destination until the trip is completed.

## 10. Functional Testing & Actual Results
Run the automated test suite:
```bash
python -m pytest -v
```
**Observed Results (`tests/test_app.py`):**
- `7 passed in 3.78s` covering student/admin login, invalid password rejection, unauthorized admin access prevention, bus CRUD, driver/route/stop/trip lifecycle, simulated location API, and idempotent database seeding.

## 11. Current Limitations & Pending Final-Phase Features
- Uses simulated GPS coordinates instead of live driver smartphone GPS or Browser Geolocation API.
- Estimated Arrival Time (ETA) displays `"Not Available – Planned for Final Phase"`.
- Pending for Final Phase: Google Cloud Firestore sync, live ETA/countdown, 1 km proximity notifications, 60-second GPS offline detection, advanced token security, and real-world road testing.

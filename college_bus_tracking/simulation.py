"""Backend simulated GPS tracking logic for the mid-term prototype."""

from datetime import datetime, timezone

# Number of interpolated points between each pair of consecutive stops
SEGMENTS_PER_LEG = 10
# Seconds per simulated step (matches the 5-second frontend refresh interval)
SECONDS_PER_STEP = 5


def build_route_path(stops, segments_per_leg=SEGMENTS_PER_LEG):
    """Generate a list of (latitude, longitude) points along ordered stops."""
    if not stops:
        return []
    if len(stops) == 1:
        return [(float(stops[0]["latitude"]), float(stops[0]["longitude"]))]

    path = []
    for i in range(len(stops) - 1):
        lat1 = float(stops[i]["latitude"])
        lng1 = float(stops[i]["longitude"])
        lat2 = float(stops[i + 1]["latitude"])
        lng2 = float(stops[i + 1]["longitude"])

        for step in range(segments_per_leg):
            fraction = step / segments_per_leg
            lat = lat1 + (lat2 - lat1) * fraction
            lng = lng1 + (lng2 - lng1) * fraction
            path.append((round(lat, 6), round(lng, 6)))

    # Append the final destination stop
    last = stops[-1]
    path.append((round(float(last["latitude"]), 6), round(float(last["longitude"]), 6)))
    return path


def calculate_simulated_position(started_at_str, stops, now=None):
    """Calculate simulated (latitude, longitude) based on elapsed trip time.

    Keeps the bus at the destination once it reaches the final stop.
    """
    path = build_route_path(stops)
    if not path:
        return None, None

    if now is None:
        now = datetime.now(timezone.utc)

    if not started_at_str:
        return path[0]

    try:
        started_at = datetime.strptime(started_at_str, "%Y-%m-%d %H:%M:%S").replace(
            tzinfo=timezone.utc
        )
    except ValueError:
        return path[0]

    elapsed_seconds = max(0.0, (now - started_at).total_seconds())
    index = int(elapsed_seconds // SECONDS_PER_STEP)

    if index >= len(path):
        return path[-1]
    return path[index]


def update_running_trip_location(conn, trip_row):
    """Compute and persist the latest simulated coordinates for a Running trip."""
    bus = conn.execute(
        "SELECT route_id FROM Buses WHERE id = ?", (trip_row["bus_id"],)
    ).fetchone()
    if not bus or not bus["route_id"]:
        return trip_row["latitude"], trip_row["longitude"], trip_row["updated_at"]

    stops = conn.execute(
        "SELECT stop_name, latitude, longitude, stop_order FROM Stops "
        "WHERE route_id = ? ORDER BY stop_order ASC",
        (bus["route_id"],),
    ).fetchall()

    if not stops:
        return trip_row["latitude"], trip_row["longitude"], trip_row["updated_at"]

    lat, lng = calculate_simulated_position(trip_row["started_at"], stops)
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")

    conn.execute(
        "UPDATE Trips SET latitude = ?, longitude = ?, updated_at = ? WHERE id = ?",
        (lat, lng, now_iso, trip_row["id"]),
    )
    conn.commit()
    return lat, lng, now_iso

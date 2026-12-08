/* Live (Simulated) Bus Tracking using Fetch API + Google Maps or SVG Fallback */

let googleMap = null;
let busMarker = null;
let stopMarkers = [];
let routePolyline = null;
let currentStops = [];
let refreshTimer = null;

function initGoogleMap() {
    const mapContainer = document.getElementById("map-container");
    if (!mapContainer || typeof google === "undefined" || !google.maps) {
        return;
    }
    googleMap = new google.maps.Map(mapContainer, {
        center: { lat: 17.4849, lng: 78.4138 },
        zoom: 12,
    });
    loadSelectedBus();
}

function getSelectedBusInfo() {
    const select = document.getElementById("busSelect");
    if (!select || select.options.length === 0) return null;
    const option = select.options[select.selectedIndex];
    return {
        busId: select.value,
        routeId: option.getAttribute("data-route-id"),
    };
}

async function fetchStops(routeId) {
    if (!routeId) return [];
    try {
        const res = await fetch(`/api/routes/${routeId}/stops`);
        if (!res.ok) return [];
        return await res.json();
    } catch (err) {
        console.error("Failed to fetch stops:", err);
        return [];
    }
}

async function fetchBusLocation(busId) {
    try {
        const res = await fetch(`/api/buses/${busId}/location`);
        if (!res.ok) return null;
        return await res.json();
    } catch (err) {
        console.error("Failed to fetch bus location:", err);
        return null;
    }
}

function updateDetailsPanel(data, stops) {
    if (!data) return;
    document.getElementById("detail-bus-number").textContent = data.bus_number || "-";
    document.getElementById("detail-vehicle-number").textContent = data.vehicle_number || "-";
    document.getElementById("detail-driver-name").textContent = data.driver_name || "Unassigned";
    document.getElementById("detail-route-name").textContent = data.route_name || "Unassigned";
    document.getElementById("detail-source").textContent = data.source || "-";
    document.getElementById("detail-destination").textContent = data.destination || "-";
    document.getElementById("detail-shift").textContent = data.shift || "-";

    const statusEl = document.getElementById("detail-status");
    const statusText = data.bus_status || "Stopped";
    statusEl.innerHTML = `<span class="status-pill status-${statusText.toLowerCase()}">${statusText}</span>`;

    document.getElementById("detail-updated-at").textContent = data.updated_at || "Not available";
    document.getElementById("detail-eta").textContent =
        data.eta || "Not Available – Planned for Final Phase";

    const stopsList = document.getElementById("detail-stops-list");
    if (stopsList) {
        stopsList.innerHTML = "";
        stops.forEach((s) => {
            const li = document.createElement("li");
            li.textContent = `${s.stop_name} (${Number(s.latitude).toFixed(4)}, ${Number(s.longitude).toFixed(4)})`;
            stopsList.appendChild(li);
        });
    }
}

function renderGoogleMap(data, stops) {
    if (!googleMap) return;

    // Clear old markers & polyline
    stopMarkers.forEach((m) => m.setMap(null));
    stopMarkers = [];
    if (routePolyline) {
        routePolyline.setMap(null);
    }

    const pathCoords = stops.map((s) => ({
        lat: Number(s.latitude),
        lng: Number(s.longitude),
    }));

    stops.forEach((s) => {
        const marker = new google.maps.Marker({
            position: { lat: Number(s.latitude), lng: Number(s.longitude) },
            map: googleMap,
            title: `${s.stop_order}. ${s.stop_name}`,
            label: String(s.stop_order),
        });
        stopMarkers.push(marker);
    });

    if (pathCoords.length > 1) {
        routePolyline = new google.maps.Polyline({
            path: pathCoords,
            geodesic: true,
            strokeColor: "#1e3a5f",
            strokeOpacity: 0.9,
            strokeWeight: 4,
            map: googleMap,
        });
    }

    if (data && data.latitude && data.longitude) {
        const pos = { lat: Number(data.latitude), lng: Number(data.longitude) };
        if (!busMarker) {
            busMarker = new google.maps.Marker({
                position: pos,
                map: googleMap,
                title: data.bus_number,
                icon: {
                    path: google.maps.SymbolPath.CIRCLE,
                    scale: 10,
                    fillColor: data.bus_status === "Running" ? "#16a34a" : "#6b7280",
                    fillOpacity: 1,
                    strokeColor: "#ffffff",
                    strokeWeight: 2,
                },
            });
        } else {
            busMarker.setPosition(pos);
        }
        googleMap.panTo(pos);
    }
}

function renderSchematicFallback(data, stops) {
    const container = document.getElementById("map-container");
    const banner = document.getElementById("map-mode-banner");
    if (banner) {
        banner.textContent =
            "Schematic Route Demonstration (Google Maps API Key Not Configured) – Simulated GPS Tracking";
    }
    if (!container) return;

    const width = 640;
    const height = 380;
    const padX = 60;
    const padY = 60;

    if (!stops || stops.length === 0) {
        container.innerHTML =
            '<div style="padding:24px;color:#6b7280;">No pickup stops configured for this route.</div>';
        return;
    }

    const lats = stops.map((s) => Number(s.latitude));
    const lngs = stops.map((s) => Number(s.longitude));
    const minLat = Math.min(...lats);
    const maxLat = Math.max(...lats);
    const minLng = Math.min(...lngs);
    const maxLng = Math.max(...lngs);

    const project = (lat, lng) => {
        const xRatio = maxLng === minLng ? 0.5 : (lng - minLng) / (maxLng - minLng);
        const yRatio = maxLat === minLat ? 0.5 : (maxLat - lat) / (maxLat - minLat);
        return {
            x: padX + xRatio * (width - 2 * padX),
            y: padY + yRatio * (height - 2 * padY),
        };
    };

    const points = stops.map((s) => ({
        ...s,
        ...project(Number(s.latitude), Number(s.longitude)),
    }));

    const polylinePoints = points.map((p) => `${p.x},${p.y}`).join(" ");

    let busSvg = "";
    if (data && data.latitude != null && data.longitude != null) {
        const busPt = project(Number(data.latitude), Number(data.longitude));
        const busColor = data.bus_status === "Running" ? "#16a34a" : "#6b7280";
        busSvg = `
            <g transform="translate(${busPt.x}, ${busPt.y})">
                <circle r="14" fill="${busColor}" stroke="#ffffff" stroke-width="3"></circle>
                <text y="4" text-anchor="middle" fill="#ffffff" font-size="11" font-weight="bold">BUS</text>
            </g>
        `;
    }

    const stopsSvg = points
        .map(
            (p) => `
        <g>
            <circle cx="${p.x}" cy="${p.y}" r="7" fill="#1e3a5f" stroke="#ffffff" stroke-width="2"></circle>
            <text x="${p.x}" y="${p.y - 12}" text-anchor="middle" fill="#1f2937" font-size="12" font-weight="600">
                ${p.stop_order}. ${p.stop_name}
            </text>
        </g>
    `
        )
        .join("");

    container.innerHTML = `
        <svg viewBox="0 0 ${width} ${height}" class="schematic-svg" role="img" aria-label="Schematic Route Visualization">
            <rect width="${width}" height="${height}" fill="#f8fafc"></rect>
            <polyline points="${polylinePoints}" fill="none" stroke="#94a3b8" stroke-width="4" stroke-dasharray="6,4"></polyline>
            ${stopsSvg}
            ${busSvg}
        </svg>
    `;
}

async function refreshBusLocation() {
    const info = getSelectedBusInfo();
    if (!info) return;

    const data = await fetchBusLocation(info.busId);
    if (!data) return;

    updateDetailsPanel(data, currentStops);

    if (window.GOOGLE_MAPS_API_KEY && googleMap) {
        renderGoogleMap(data, currentStops);
    } else {
        renderSchematicFallback(data, currentStops);
    }
}

async function loadSelectedBus() {
    const info = getSelectedBusInfo();
    if (!info) return;
    currentStops = await fetchStops(info.routeId);
    await refreshBusLocation();
}

document.addEventListener("DOMContentLoaded", () => {
    const busSelect = document.getElementById("busSelect");
    if (!busSelect) return;

    busSelect.addEventListener("change", () => {
        busMarker = null;
        loadSelectedBus();
    });

    // Initial load (for schematic fallback when Google Maps key is absent)
    if (!window.GOOGLE_MAPS_API_KEY) {
        loadSelectedBus();
    }

    // Refresh simulated bus location every 5 seconds without reloading page
    refreshTimer = setInterval(refreshBusLocation, 5000);
});

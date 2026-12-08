/* General UI helpers for College Bus Live Tracking Dashboard */

function confirmDelete(message) {
    return window.confirm(message || "Are you sure you want to delete this record?");
}

function toggleEditRow(rowId) {
    const row = document.getElementById(rowId);
    if (row) {
        row.classList.toggle("hidden");
    }
}

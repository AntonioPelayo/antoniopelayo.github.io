// Renders the activity grid on the homepage from activity-data.json, which
// dev/scripts/build_activity_data.py generates and bin/update-activity-grid.sh
// uploads to Supabase Storage. Falls back to the local (gitignored) copy.

const DATA_URLS = [
    "https://hiuucmyoscyiihufckwi.supabase.co/storage/v1/object/public/site-data/activity-data.json",
    "data/activity-data.json",
];

const CATEGORIES = {
    hiking: "Hike",
    trail_run: "Trail run",
    road_run: "Road run",
    backpacking: "Backpacking",
    camping: "Camping",
    roadtrip: "Road trip",
    vacation: "Vacation",
};
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const WEEKDAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];

const gridEl = document.getElementById("activity-grid");
const monthsEl = document.getElementById("activity-months");
const rangeSelect = document.getElementById("activity-range");
const totalsEl = document.getElementById("activity-totals");
const legendEl = document.getElementById("activity-legend");
const tooltip = document.getElementById("activity-tooltip");

function dateKey(d) {
    // Local fields, not toISOString(), which shifts to UTC.
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

function addDays(d, n) {
    return new Date(d.getFullYear(), d.getMonth(), d.getDate() + n);
}

function describe(entry) {
    let text = CATEGORIES[entry.category];
    if (entry.mi) text += ` · ${entry.mi} mi`;
    if (entry.gain_ft) text += ` · +${entry.gain_ft} ft`;
    // if (entry.km) text += ` · ${entry.km} km`;
    // if (entry.gain_m) text += ` · +${entry.gain_m} m`;
    if (entry.location) text += ` · ${entry.location}`;
    return text;
}

function render(data, range) {
    const today = new Date();
    let start, end;
    if (range === "past") {
        end = new Date(today.getFullYear(), today.getMonth(), today.getDate());
        start = addDays(end, -364);
    } else {
        start = new Date(Number(range), 0, 1);
        end = new Date(Number(range), 11, 31);
    }
    // Columns are Sun-Sat weeks, so pad back to the Sunday on/before start.
    const gridStart = addDays(start, -start.getDay());
    const weeks = Math.ceil((Math.round((end - gridStart) / 86400000) + 1) / 7);

    gridEl.style.setProperty("--weeks", weeks);
    monthsEl.style.setProperty("--weeks", weeks);
    gridEl.innerHTML = "";
    monthsEl.innerHTML = "";

    const totals = { days: 0, run_mi: 0, hikes: 0, nights: 0 };
    // const totals = { days: 0, run_km: 0, hikes: 0, nights: 0 };
    let lastMonth = -1;

    for (let i = 0; i < weeks * 7; i++) {
        const d = addDays(gridStart, i);
        const cell = document.createElement("div");
        cell.className = "day-cell";

        if (d < start || d > end) {
            cell.classList.add("outside");
        } else {
            const key = dateKey(d);
            const entries = (data[key] || []).filter((e) => e.category in CATEGORIES);
            cell.dataset.date = key;
            if (entries.length) {
                totals.days++;
                // On a trip day the hike is part of the trip, so the trip
                // color takes the whole cell (the tooltip still lists it).
                const overnight = entries.some((e) => e.category === "backpacking" || e.category === "camping");
                const shown = overnight ? entries.filter((e) => e.category !== "hiking") : entries;
                const n = Math.min(shown.length, 3);
                cell.dataset.count = n;
                shown.slice(0, n).forEach((e, j) => cell.style.setProperty(`--c${j + 1}`, `var(--act-${e.category})`));
                for (const e of entries) {
                    if (e.category === "trail_run" || e.category === "road_run") totals.run_mi += e.mi || 0;
                    // if (e.category === "trail_run" || e.category === "road_run") totals.run_km += e.km || 0;
                    if (e.category === "hiking") totals.hikes++;
                    if (e.category === "backpacking" || e.category === "camping") totals.nights++;
                }
            }

            if (d.getMonth() !== lastMonth && d.getDate() <= 7) {
                lastMonth = d.getMonth();
                const label = document.createElement("span");
                label.textContent = MONTHS[lastMonth];
                label.style.gridColumn = Math.floor(i / 7) + 1;
                monthsEl.appendChild(label);
            }
        }
        gridEl.appendChild(cell);
    }

    totalsEl.textContent = totals.days
        ? `${totals.days} active days · ${Math.round(totals.run_mi)} mi run · ${totals.hikes} hikes · ${totals.nights} nights out`
        // ? `${totals.days} active days · ${Math.round(totals.run_km)} km run · ${totals.hikes} hikes · ${totals.nights} nights out`
        : "No activity recorded";
}

function showTooltip(e) {
    const cell = e.target.closest(".day-cell[data-date]");
    if (!cell) return hideTooltip();
    const key = cell.dataset.date;
    const [y, m, d] = key.split("-").map(Number);
    const date = new Date(y, m - 1, d);
    const lines = [`${WEEKDAYS[date.getDay()]} ${MONTHS[m - 1]} ${d}, ${y}`];
    for (const entry of window.activityData[key] || []) {
        if (entry.category in CATEGORIES) lines.push(describe(entry));
    }
    tooltip.textContent = lines.join("\n");
    tooltip.hidden = false;
    // Keep the tooltip inside the viewport on narrow screens.
    const half = tooltip.offsetWidth / 2;
    const x = Math.min(Math.max(e.clientX, half + 8), window.innerWidth - half - 8);
    tooltip.style.left = `${x}px`;
    tooltip.style.top = `${e.clientY - 12}px`;
}

function hideTooltip() {
    tooltip.hidden = true;
}

async function init() {
    let data = {};
    for (const url of DATA_URLS) {
        try {
            const res = await fetch(url, { cache: "no-cache" });
            if (res.ok) {
                data = await res.json();
                break;
            }
        } catch {
            // Network error, or opened over file:// -- try the next source.
        }
    }
    window.activityData = data;

    // Legend lists only categories present in the data, so hiding one in
    // the build script also drops it here.
    const present = new Set(Object.values(data).flat().map((e) => e.category));
    legendEl.innerHTML = Object.entries(CATEGORIES)
        .filter(([category]) => present.has(category))
        .map(([category, label]) => `<span style="--swatch: var(--act-${category})">${label}</span>`)
        .join("");

    const years = [...new Set(Object.keys(data).map((k) => k.slice(0, 4)))].sort().reverse();
    rangeSelect.innerHTML =
        `<option value="past">Past year</option>` + years.map((y) => `<option value="${y}">${y}</option>`).join("");
    rangeSelect.addEventListener("change", () => render(data, rangeSelect.value));

    gridEl.addEventListener("pointermove", showTooltip);
    gridEl.addEventListener("pointerleave", hideTooltip);
    render(data, "past");
}

init();

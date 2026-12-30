const savedKey = "nature-gallery-saved-links";
const columnsKey = "nature-gallery-columns";
const originKey = "nature-gallery-origin-filter";
const themeKey = "nature-gallery-theme";
const recentKey = "nature-gallery-recent-searches";
const verdictKey = "nature-gallery-origin-verdicts";
const PAGE_SIZE = 12;

function readStorage(key, fallback) {
    try {
        const value = localStorage.getItem(key);
        return value === null ? fallback : value;
    } catch {
        return fallback;
    }
}

function writeStorage(key, value) {
    try {
        localStorage.setItem(key, value);
    } catch {
        // Storage may be unavailable; settings still apply for this page.
    }
}

function isSafeLink(value) {
    try {
        const url = new URL(value);
        return url.protocol === "http:" || url.protocol === "https:";
    } catch {
        return false;
    }
}

// --- Saved links ---
const savedContainer = document.getElementById("saved-links");

function getSaved() {
    try {
        const value = JSON.parse(readStorage(savedKey, "[]"));
        return Array.isArray(value) ? value.filter(isSafeLink) : [];
    } catch {
        return [];
    }
}

function setSaved(links) {
    writeStorage(savedKey, JSON.stringify(links));
    renderSaved();
}

function renderSaved() {
    if (!savedContainer) return;
    const links = getSaved();
    savedContainer.replaceChildren();

    if (!links.length) {
        savedContainer.textContent = "No saved links.";
        return;
    }

    links.forEach((link) => {
        const row = document.createElement("div");
        const anchor = document.createElement("a");
        const remove = document.createElement("button");

        row.className = "saved-row";

        anchor.href = link;
        anchor.target = "_blank";
        anchor.rel = "noopener noreferrer";
        anchor.textContent = link;

        remove.type = "button";
        remove.textContent = "Remove";

        remove.addEventListener("click", () => {
            setSaved(getSaved().filter((savedLink) => savedLink !== link));
        });

        row.append(anchor, " ", remove);
        savedContainer.append(row);
    });
}

document.querySelectorAll(".save-link").forEach((button) => {
    button.addEventListener("click", () => {
        const link = button.dataset.link;
        const links = getSaved();
        if (isSafeLink(link) && !links.includes(link)) {
            setSaved([...links, link]);
        }
    });
});

// --- Column count ---
const columnsSelect = document.getElementById("columns");

function applyColumns(value) {
    const allowed = ["2", "3", "4", "auto"];
    const choice = allowed.includes(value) ? value : "2";
    document.querySelectorAll(".grid").forEach((grid) => {
        grid.classList.remove("cols-2", "cols-3", "cols-4", "cols-auto");
        grid.classList.add("cols-" + choice);
    });
    if (columnsSelect) columnsSelect.value = choice;
    writeStorage(columnsKey, choice);
}

applyColumns(readStorage(columnsKey, "2"));
if (columnsSelect) {
    columnsSelect.addEventListener("change", () => applyColumns(columnsSelect.value));
}

// --- Theme ---
const themeToggle = document.getElementById("theme-toggle");

function applyTheme(value) {
    const choice = value === "light" ? "light" : "dark";
    document.body.dataset.theme = choice;
    if (themeToggle) themeToggle.textContent = choice === "light" ? "Dark mode" : "Light mode";
    writeStorage(themeKey, choice);
}

applyTheme(readStorage(themeKey, "dark"));
if (themeToggle) {
    themeToggle.addEventListener("click", () => {
        applyTheme(document.body.dataset.theme === "light" ? "dark" : "light");
    });
}

// --- Origin verdicts (user's own overrides) ---
function getVerdicts() {
    try {
        const value = JSON.parse(readStorage(verdictKey, "{}"));
        return value && typeof value === "object" && !Array.isArray(value) ? value : {};
    } catch {
        return {};
    }
}

function setVerdicts(verdicts) {
    writeStorage(verdictKey, JSON.stringify(verdicts));
}

function refreshVerdictUI() {
    const verdicts = getVerdicts();
    document.querySelectorAll(".card[data-origin-key]").forEach((card) => {
        const verdict = verdicts[card.dataset.originKey];
        const label = card.querySelector(".origin-verdict");
        if (label) label.textContent = verdict ? `Marked: ${verdict}` : "";
        card.querySelectorAll(".mark-origin").forEach((button) => {
            button.classList.toggle("active", button.dataset.verdict === verdict);
        });
    });
}

document.querySelectorAll(".mark-origin").forEach((button) => {
    button.addEventListener("click", () => {
        const card = button.closest(".card[data-origin-key]");
        if (!card) return;
        const verdicts = getVerdicts();
        const key = card.dataset.originKey;
        if (button.dataset.verdict === "clear") {
            delete verdicts[key];
        } else {
            verdicts[key] = button.dataset.verdict;
        }
        setVerdicts(verdicts);
        refreshVerdictUI();
        applyOriginFilter(readStorage(originKey, "all"));
    });
});

// --- Origin filter ---
const originSelect = document.getElementById("origin-filter");

function applyOriginFilter(value) {
    const allowed = [
        "all", "likely-ai", "no-ai-signal", "confirmed-ai", "confirmed-original",
    ];
    const choice = allowed.includes(value) ? value : "all";
    const verdicts = getVerdicts();

    document.querySelectorAll(".card[data-ai]").forEach((card) => {
        const key = card.dataset.originKey;
        const verdict = verdicts[key];
        const likelyAi = card.dataset.ai === "likely";
        let show = true;

        if (choice === "likely-ai") show = likelyAi || verdict === "ai";
        else if (choice === "no-ai-signal") show = !likelyAi && verdict !== "ai";
        else if (choice === "confirmed-ai") show = verdict === "ai";
        else if (choice === "confirmed-original") show = verdict === "original";

        card.classList.toggle("hidden-by-filter", !show);
    });

    if (originSelect) originSelect.value = choice;
    writeStorage(originKey, choice);
    updateLoadMore();
}

// --- Pagination ("Show more") ---
const resultCards = [...document.querySelectorAll("#results-grid .card")];
const loadMore = document.getElementById("load-more");
const resultsCount = document.getElementById("results-count");
let visibleCount = PAGE_SIZE;

refreshVerdictUI();
applyOriginFilter(readStorage(originKey, "all"));
if (originSelect) {
    originSelect.addEventListener("change", () => applyOriginFilter(originSelect.value));
}

// --- Lazy YouTube iframes (only create when clicked, avoids 50 iframes at once) ---
document.querySelectorAll(".player-slot").forEach((slot) => {
    slot.addEventListener("click", () => {
        const iframe = document.createElement("iframe");
        iframe.className = "player";
        const base = slot.dataset.src || "";
        iframe.src = base + (base.includes("?") ? "&" : "?") + "autoplay=1&rel=0";
        iframe.title = slot.dataset.title || "YouTube video";
        iframe.loading = "lazy";
        iframe.allow = "accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share";
        iframe.allowFullscreen = true;
        slot.replaceChildren(iframe);
    });
});

function updateLoadMore() {
    const visibleCards = resultCards.filter((card) => !card.classList.contains("hidden-by-filter"));
    resultCards.forEach((card) => {
        const order = visibleCards.indexOf(card);
        card.classList.toggle("hidden-by-pagination", order >= visibleCount);
    });

    if (resultsCount) {
        resultsCount.textContent = `(${visibleCards.length} shown of ${resultCards.length})`;
    }
    if (loadMore) {
        const remaining = visibleCards.length - visibleCount;
        loadMore.classList.toggle("hidden", remaining <= 0);
        loadMore.textContent = `Show more videos (${remaining} remaining)`;
    }
}

if (loadMore) {
    loadMore.addEventListener("click", () => {
        visibleCount += PAGE_SIZE;
        updateLoadMore();
    });
    updateLoadMore();
}

// --- Sort ---
const sortSelect = document.getElementById("sort-select");
const sortHidden = document.getElementById("sort-hidden");
const searchForm = document.getElementById("search-form");

if (sortSelect && searchForm) {
    sortSelect.addEventListener("change", () => {
        if (sortHidden) sortHidden.value = sortSelect.value;
        const url = new URL(window.location.href);
        url.searchParams.set("sort", sortSelect.value);
        window.location.href = url.toString();
    });
}

// --- Recent searches ---
function getRecent() {
    try {
        const value = JSON.parse(readStorage(recentKey, "[]"));
        return Array.isArray(value) ? value.filter((x) => typeof x === "string").slice(0, 6) : [];
    } catch {
        return [];
    }
}

function renderRecent() {
    const container = document.getElementById("recent-searches");
    if (!container) return;
    const recent = getRecent();
    container.replaceChildren();
    recent.forEach((query) => {
        const link = document.createElement("a");
        link.href = "/?q=" + encodeURIComponent(query);
        link.textContent = query;
        container.append(link);
    });
}

const searchInput = document.getElementById("search-input");
if (searchForm && searchInput) {
    searchForm.addEventListener("submit", () => {
        const query = searchInput.value.trim();
        if (!query) return;
        const recent = getRecent().filter((item) => item !== query);
        writeStorage(recentKey, JSON.stringify([query, ...recent].slice(0, 6)));
    });
}
renderRecent();

// --- Download forms submit in the background; poll the job until done ---
document.querySelectorAll(".download-form").forEach((form) => {
    form.addEventListener("submit", () => {
        const button = form.querySelector("button[type=submit]");
        if (button) {
            button.disabled = true;
            button.textContent = "Starting...";
        }
    });
});

const status = document.getElementById("download-status");
if (status && status.dataset.job && status.textContent.includes("background")) {
    const jobId = status.dataset.job;
    let ticks = 0;
    const timer = setInterval(async () => {
        ticks += 1;
        if (ticks > 180) {
            clearInterval(timer);
            status.textContent = "Download is still running; check Local videos shortly.";
            return;
        }
        try {
            const response = await fetch(`/jobs/${encodeURIComponent(jobId)}`);
            if (!response.ok) return;
            const job = await response.json();
            if (job.state === "done") {
                clearInterval(timer);
                status.textContent = "The video was downloaded and is ready in Local videos.";
                window.location.reload();
            } else if (job.state === "error") {
                clearInterval(timer);
                status.textContent = "The video could not be downloaded (" + (job.error || "failed") + ").";
                status.className = "error";
            } else if (job.elapsed !== undefined) {
                status.textContent = `Downloading in the background (${job.elapsed}s)...`;
            }
        } catch {
            // Ignore transient network errors and try again.
        }
    }, 2000);
}

document.querySelectorAll(".delete-download").forEach((button) => {
    button.addEventListener("click", async () => {
        const id = button.dataset.videoId;
        if (!id || !confirm("Delete this downloaded video?")) return;
        try {
            const response = await fetch(`/downloads/${encodeURIComponent(id)}`, {
                method: "DELETE",
            });
            if (response.ok) {
                const card = button.closest(".card");
                if (card) card.remove();
            } else {
                alert("Could not delete the video.");
            }
        } catch {
            alert("Could not delete the video.");
        }
    });
});

// --- Keyboard shortcuts ---
document.addEventListener("keydown", (event) => {
    const tag = document.activeElement && document.activeElement.tagName;
    const typing = tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT";

    if (event.key === "/" && !typing && searchInput) {
        event.preventDefault();
        searchInput.focus();
        searchInput.select();
    } else if (event.key === "Escape" && document.activeElement === searchInput) {
        searchInput.value = "";
        searchInput.blur();
    }
});

renderSaved();

// --- Refresh without losing scroll position ---
const refreshMs = Number(document.body.dataset.refreshMs || 0);
const refreshBanner = document.getElementById("refresh-banner");
if (refreshMs > 0) {
    setInterval(() => {
        const mediaIsPlaying = [...document.querySelectorAll("video")]
            .some((video) => !video.paused && !video.ended);
        const iframeIsFocused = document.activeElement &&
            document.activeElement.tagName === "IFRAME";

        if (mediaIsPlaying || iframeIsFocused) return;

        const scrollY = window.scrollY;
        sessionStorage.setItem("nature-gallery-scroll", String(scrollY));
        if (refreshBanner) {
            refreshBanner.classList.remove("hidden");
        } else {
            window.location.reload();
        }
    }, refreshMs);

    const savedScroll = Number(sessionStorage.getItem("nature-gallery-scroll") || 0);
    if (savedScroll > 0) {
        sessionStorage.removeItem("nature-gallery-scroll");
        window.scrollTo(0, savedScroll);
    }
}

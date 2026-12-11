// Product cards for New Drops and Hot. - Obi Achebe 12/11/26
// The grid's data-sort ("newest" or "popular") picks the /api/listings order, and
// data-badge ("new" or "rank") picks the badge on each card. Search and the Previous/Next
// buttons work like the storefront page. Every value from the API is set with textContent
// or a checked URL, never innerHTML.
(function () {
  const grid = document.getElementById("listingGrid");
  if (!grid) return;

  const PER_PAGE = 8;
  const NEW_FOR_DAYS = 7;
  const sort = grid.dataset.sort === "popular" ? "popular" : "newest";
  const badgeMode = grid.dataset.badge || "";

  const prevBtn = document.getElementById("prevPageBtn");
  const nextBtn = document.getElementById("nextPageBtn");
  const indicator = document.getElementById("pageIndicator");
  const searchInput = document.getElementById("searchInput");

  const urlParams = new URLSearchParams(window.location.search);
  let page = Math.max(1, parseInt(urlParams.get("page"), 10) || 1);
  let query = "";
  let debounceTimer = null;
  let requestId = 0;

  // Only http(s) URLs, including site-relative ones like /static/uploads/...
  function safeUrl(value) {
    if (!value) return "";
    try {
      const url = new URL(String(value), window.location.origin);
      return (url.protocol === "https:" || url.protocol === "http:") ? url.href : "";
    } catch (_error) {
      return "";
    }
  }

  function showMessage(text) {
    const message = document.createElement("p");
    message.className = "grid-message";
    message.textContent = text;
    grid.replaceChildren(message);
  }

  function isNew(createdAt) {
    const created = new Date(createdAt);
    if (Number.isNaN(created.getTime())) return false;
    return (Date.now() - created.getTime()) < NEW_FOR_DAYS * 24 * 60 * 60 * 1000;
  }

  function createTile(item, rank) {
    const tile = document.createElement("a");
    tile.className = "listing-tile";
    const storeId = Number(item.storefront_id);
    tile.href = Number.isInteger(storeId) && storeId > 0 ? `/storefronts/${storeId}` : "#";

    const media = document.createElement("div");
    media.className = "listing-tile-media";

    const imageUrl = safeUrl(item.image_url);
    if (imageUrl) {
      const img = document.createElement("img");
      img.src = imageUrl;
      img.alt = item.name || "Listing photo";
      img.loading = "lazy";
      media.appendChild(img);
    } else {
      const placeholder = document.createElement("div");
      placeholder.className = "listing-tile-placeholder";
      placeholder.textContent = "Showtime";
      media.appendChild(placeholder);
    }

    let badgeText = "";
    if (badgeMode === "rank") badgeText = `#${rank}`;
    if (badgeMode === "new" && isNew(item.created_at)) badgeText = "New";
    if (badgeText) {
      const badge = document.createElement("span");
      badge.className = "listing-badge";
      badge.textContent = badgeText;
      media.appendChild(badge);
    }

    const body = document.createElement("div");
    body.className = "listing-tile-body";

    const store = document.createElement("p");
    store.className = "listing-tile-store";
    store.textContent = item.storefront_name || "Student brand";

    const name = document.createElement("h3");
    name.className = "listing-tile-name";
    name.textContent = item.name || "Untitled item";

    const price = document.createElement("p");
    price.className = "listing-tile-price";
    price.textContent = item.price === null || item.price === undefined
      ? "See listing"
      : Number(item.price).toLocaleString("en-US", { style: "currency", currency: "USD" });

    body.append(store, name, price);
    tile.append(media, body);
    return tile;
  }

  function syncUrl() {
    const params = new URLSearchParams(window.location.search);
    if (page > 1) params.set("page", String(page)); else params.delete("page");
    const qs = params.toString();
    history.replaceState(null, "", window.location.pathname + (qs ? "?" + qs : ""));
  }

  function updatePager(totalPages) {
    if (indicator) indicator.textContent = `Page ${page} of ${totalPages}`;
    if (prevBtn) prevBtn.disabled = page <= 1;
    if (nextBtn) nextBtn.disabled = page >= totalPages;
  }

  async function load() {
    const thisRequest = ++requestId;
    const params = new URLSearchParams({ sort, page: String(page), limit: String(PER_PAGE) });
    if (query) params.set("q", query);

    try {
      const response = await fetch(`/api/listings?${params.toString()}`);
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const data = await response.json();
      if (thisRequest !== requestId) return; // a newer search already started

      const items = Array.isArray(data.items) ? data.items : [];
      const total = Number(data.total) || 0;
      const totalPages = Math.max(1, Math.ceil(total / PER_PAGE));

      // A saved ?page= past the end (the API returns no rows and no total there): start over.
      if (!items.length && page > 1) {
        page = 1;
        load();
        return;
      }

      if (!items.length) {
        showMessage(query
          ? `Nothing matches "${query}" yet.`
          : "New listings will appear here as student brands add products.");
      } else {
        const start = (page - 1) * PER_PAGE;
        grid.replaceChildren(...items.map((item, i) => createTile(item, start + i + 1)));
      }

      updatePager(totalPages);
      syncUrl();
    } catch (_error) {
      if (thisRequest !== requestId) return;
      showMessage("Could not load listings right now. Please try again.");
      updatePager(1);
    }
  }

  function goToPage(next) {
    page = next;
    load();
    grid.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  if (prevBtn) prevBtn.addEventListener("click", () => goToPage(page - 1));
  if (nextBtn) nextBtn.addEventListener("click", () => goToPage(page + 1));

  if (searchInput) {
    searchInput.addEventListener("input", () => {
      clearTimeout(debounceTimer);
      debounceTimer = setTimeout(() => {
        query = searchInput.value.trim();
        page = 1;
        load();
      }, 300);
    });
  }

  load();
})();

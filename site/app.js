const STORAGE_KEY = "material-index-price-observations-v1";
const markets = [
  { key: "ready", label: "READY STOCK", query: "new stock supplier" },
  { key: "scrap", label: "SCRAP", query: "scrap price per kg" },
];

const state = {
  materials: [],
  prices: [],
  filter: "all",
  weight: 100,
};

const byId = (id) => document.getElementById(id);
const results = byId("results");
const dialog = byId("price-dialog");

function safePrices(value) {
  if (!Array.isArray(value)) return [];
  return value.filter((price) =>
    price &&
    typeof price.id === "string" &&
    typeof price.materialCode === "string" &&
    ["ready", "scrap"].includes(price.market) &&
    Number.isFinite(Number(price.pricePerKg)) &&
    Number(price.pricePerKg) > 0 &&
    validDate(price.observedOn) &&
    typeof price.title === "string" &&
    price.title.trim().length > 0 &&
    validHttpUrl(price.url)
  ).map((price) => ({ ...price, pricePerKg: Number(price.pricePerKg) }));
}

function validHttpUrl(value) {
  try {
    const url = new URL(value);
    return url.protocol === "https:" || url.protocol === "http:";
  } catch {
    return false;
  }
}

function validDate(value) {
  if (typeof value !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
  const parsed = new Date(`${value}T00:00:00Z`);
  return Number.isFinite(parsed.getTime()) && parsed.toISOString().slice(0, 10) === value;
}

function loadPrices() {
  try {
    state.prices = safePrices(JSON.parse(localStorage.getItem(STORAGE_KEY) || "[]"));
  } catch {
    state.prices = [];
  }
}

function savePrices() {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(state.prices));
  } catch {
    window.alert("Could not save prices in this browser. Export them to keep a copy.");
  }
}

function makeElement(tag, className, text) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text !== undefined) element.textContent = text;
  return element;
}

function money(value) {
  return new Intl.NumberFormat("pt-BR", {
    style: "currency",
    currency: "BRL",
    maximumFractionDigits: 2,
  }).format(value);
}

function sourceSearchUrl(material, market) {
  const segment = markets.find((item) => item.key === market);
  const query = `${material.name} ${material.grade} ${material.form} ${segment.query} Brazil BRL`;
  return `https://www.google.com/search?q=${encodeURIComponent(query)}`;
}

function quoteElement(material, market) {
  const row = makeElement("div", `market-row market-${market.key}`);
  const label = makeElement("span", `market-label ${market.key}`, market.label);
  row.append(label);
  const quote = makeElement("div", "quote");
  const quoteTotal = makeElement("div", "quote-total", "TOTAL");
  const prices = state.prices
    .filter((entry) => entry.materialCode === material.code && entry.market === market.key)
    .sort((a, b) => b.observedOn.localeCompare(a.observedOn));

  if (prices.length === 0) {
    quote.append(makeElement("span", "no-quote", "No saved source prices"));
    quoteTotal.textContent = "";
  } else {
    prices.forEach(({ id, pricePerKg, condition, observedOn, title, url }) => {
      const entry = makeElement("div", "quote-entry");
      const priceLine = makeElement("div", "quote-price");
      priceLine.append(makeElement("strong", "", `${money(pricePerKg)} / kg`));
      const remove = makeElement("button", "remove-price", "remove");
      remove.type = "button";
      remove.setAttribute("aria-label", `Remove ${title} price`);
      remove.addEventListener("click", () => {
        state.prices = state.prices.filter((price) => price.id !== id);
        savePrices();
        render();
      });
      priceLine.append(remove);
      entry.append(priceLine);
      const sourceLine = makeElement("div", "quote-sub");
      if (condition) sourceLine.append(makeElement("span", "", `${condition} · `));
      sourceLine.append(makeElement("span", "", `${title} · ${observedOn} · `));
      const source = makeElement("a", "", "source");
      source.href = url;
      source.target = "_blank";
      source.rel = "noopener noreferrer";
      sourceLine.append(source);
      entry.append(sourceLine);
      quote.append(entry);
      quoteTotal.append(makeElement("strong", "", money(pricePerKg * state.weight)));
    });
  }

  row.append(quote, quoteTotal);
  return row;
}

function materialCard(material) {
  const card = makeElement("article", "material-card");
  const heading = makeElement("div", "card-heading");
  const details = makeElement("div");
  details.append(makeElement("span", "grade-tag", material.grade));
  details.append(makeElement("h2", "", material.name));
  details.append(makeElement("p", "", `${material.form} · ${material.category}`));
  heading.append(details, makeElement("span", "code-tag", material.code));
  card.append(heading);

  const availableMarkets = material.category === "Aluminum scrap"
    ? markets.filter((market) => market.key === "scrap")
    : markets;
  const visibleMarkets = availableMarkets.filter((market) =>
    state.filter === "all" || state.filter === market.key
  );
  visibleMarkets.forEach((market) => card.append(quoteElement(material, market)));

  const actions = makeElement("div", "card-actions");
  const search = makeElement("a", "text-button", "Find offers ↗");
  const defaultMarket = material.category === "Aluminum scrap" || state.filter === "scrap"
    ? "scrap"
    : "ready";
  search.href = sourceSearchUrl(material, defaultMarket);
  search.target = "_blank";
  search.rel = "noopener noreferrer";
  actions.append(search);
  const add = makeElement("button", "text-button add-link", "+ Add sourced price");
  add.type = "button";
  add.addEventListener("click", () => openPriceForm(material));
  actions.append(add);
  card.append(actions);
  return card;
}

function render() {
  const tokens = byId("search").value.trim().toLocaleLowerCase().split(/\s+/).filter(Boolean);
  const matched = state.materials.filter((material) => {
    const text = [
      material.name, material.category, material.grade, material.form, material.code,
    ].join(" ").toLocaleLowerCase();
    return tokens.every((token) => text.includes(token));
  });
  results.replaceChildren(...matched.map(materialCard));
  byId("result-count").textContent = `${matched.length} MATERIAL${matched.length === 1 ? "" : "S"}`;
  byId("empty").hidden = matched.length !== 0;
  results.hidden = matched.length === 0;
}

function openPriceForm(material) {
  byId("price-form").reset();
  byId("form-code").value = material.code;
  byId("dialog-material").textContent = `${material.name} · ${material.grade}`;
  byId("form-market").value =
    material.category === "Aluminum scrap" || state.filter === "scrap" ? "scrap" : "ready";
  byId("form-date").value = new Date().toISOString().slice(0, 10);
  byId("form-error").textContent = "";
  dialog.showModal();
}

byId("price-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const price = Number(byId("form-price").value);
  const url = byId("form-url").value.trim();
  const date = byId("form-date").value;
  if (
    !Number.isFinite(price) ||
    price <= 0 ||
    !validDate(date) ||
    !byId("form-title").value.trim() ||
    !validHttpUrl(url)
  ) {
    byId("form-error").textContent = "Enter a positive BRL/kg price, date, and valid http(s) source URL.";
    return;
  }
  state.prices.push({
    id: crypto.randomUUID(),
    materialCode: byId("form-code").value,
    market: byId("form-market").value,
    pricePerKg: price,
    condition: byId("form-condition").value.trim(),
    observedOn: date,
    title: byId("form-title").value.trim(),
    url,
  });
  savePrices();
  dialog.close();
  render();
});

byId("search").addEventListener("input", render);
byId("weight").addEventListener("input", (event) => {
  const weight = Number(event.target.value);
  state.weight = Number.isFinite(weight) && weight > 0 ? weight : 0;
  render();
});
byId("clear").addEventListener("click", () => {
  byId("search").value = "";
  render();
  byId("search").focus();
});
document.querySelectorAll(".tab").forEach((tab) => {
  tab.addEventListener("click", () => {
    state.filter = tab.dataset.filter;
    document.querySelectorAll(".tab").forEach((button) => {
      button.classList.toggle("active", button === tab);
    });
    render();
  });
});

byId("export").addEventListener("click", () => {
  const file = new Blob([`${JSON.stringify(state.prices, null, 2)}\n`], {
    type: "application/json",
  });
  const link = document.createElement("a");
  link.href = URL.createObjectURL(file);
  link.download = "material-price-observations.json";
  link.click();
  URL.revokeObjectURL(link.href);
});

byId("import").addEventListener("change", async (event) => {
  const [file] = event.target.files;
  if (!file) return;
  try {
    const data = JSON.parse(await file.text());
    if (!Array.isArray(data)) {
      throw new Error("The file must contain a JSON array.");
    }
    const imported = safePrices(data);
    if (imported.length !== data.length) {
      throw new Error("One or more entries have invalid price or source details.");
    }
    const materialCodes = new Set(state.materials.map((material) => material.code));
    if (imported.some((price) => !materialCodes.has(price.materialCode))) {
      throw new Error("The file contains a material code not in this catalog.");
    }
    const ids = new Set(state.prices.map((price) => price.id));
    imported.forEach((price) => {
      if (!ids.has(price.id)) state.prices.push(price);
    });
    savePrices();
    render();
  } catch (error) {
    window.alert(`Could not import prices: ${error.message}`);
  } finally {
    event.target.value = "";
  }
});

async function start() {
  loadPrices();
  try {
    const response = await fetch("./data/materials.json");
    if (!response.ok) throw new Error(`Catalog request failed (${response.status}).`);
    state.materials = await response.json();
    render();
  } catch (error) {
    byId("result-count").textContent = "CATALOG UNAVAILABLE";
    results.textContent = `Could not load the material catalog: ${error.message}`;
  }
}

start();

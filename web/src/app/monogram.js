import { h } from "./dom.js";

/**
 * A company's letters. `id` is the listing, so E15-3 can ask Medici's own server for the logo at
 * `/api/listings/{id}/logo`. The browser never asks any other site.
 */
export function companyMonogram(company, { size = "sm", id: _id = null } = {}) {
  const text = (company ?? "?").trim();
  const parts = text.split(/\s+/).filter(Boolean);
  const mono =
    parts.length >= 2
      ? `${parts[0][0] ?? ""}${parts[1][0] ?? ""}`.toUpperCase()
      : text.slice(0, 2).toUpperCase();
  return h(
    "span",
    { class: `company-logo company-logo-${size}`, "aria-hidden": "true" },
    h("span", { class: "company-logo-monogram" }, mono),
  );
}
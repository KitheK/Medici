import { h } from "./dom.js";

/** Local rounded monogram badges — never fetch third-party logos. */
export function companyMonogram(company, { size = "sm" } = {}) {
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
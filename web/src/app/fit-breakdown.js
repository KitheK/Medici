import { breakdownRows } from "./fit.js";
import { h } from "./dom.js";

export function fitBreakdown(listing) {
  const rows = breakdownRows(listing);
  return h(
    "div",
    { class: "fit-breakdown" },
    h("p", { class: "fit-breakdown-title" }, "Fit breakdown"),
    ...rows.map((row) =>
      h(
        "div",
        { class: "fit-breakdown-row" },
        h("span", {}, row.label),
        (() => {
          const track = h("span", { class: "fit-breakdown-track" });
          const fill = h("span", { class: `fit-breakdown-fill fit-${row.level}` });
          fill.style.width = `${row.value}%`;
          track.append(fill);
          return track;
        })(),
        h("strong", {}, `${Math.round(row.value)}%`),
      ),
    ),
  );
}
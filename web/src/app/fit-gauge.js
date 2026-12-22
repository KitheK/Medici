import { fitAdvice } from "./fit.js";
import { h } from "./dom.js";

export function fitGauge(score, { size = "md", testId } = {}) {
  const advice = fitAdvice(score);
  const radius = size === "sm" ? 15 : 22;
  const stroke = size === "sm" ? 3 : 4;
  const view = (radius + stroke) * 2;
  const circumference = 2 * Math.PI * radius;
  const clamped = Math.max(0, Math.min(100, score));
  const offset = circumference - (clamped / 100) * circumference;
  const mid = view / 2;

  const ring = h(
    "svg",
    { width: String(view), height: String(view), viewBox: `0 0 ${view} ${view}`, "aria-hidden": "true" },
    h("circle", {
      class: "fit-ring-track",
      cx: String(mid),
      cy: String(mid),
      r: String(radius),
      fill: "none",
      "stroke-width": String(stroke),
    }),
    h("circle", {
      class: "fit-ring-value",
      cx: String(mid),
      cy: String(mid),
      r: String(radius),
      fill: "none",
      "stroke-width": String(stroke),
      "stroke-dasharray": String(circumference),
      "stroke-dashoffset": String(offset),
      "stroke-linecap": "round",
      transform: `rotate(-90 ${mid} ${mid})`,
    }),
  );

  const root = h(
    "div",
    {
      class: `fit-gauge fit-${advice.level} fit-${size}`,
      ...(testId ? { "data-testid": testId } : {}),
      title: advice.hint,
    },
    ring,
    h("div", { class: "fit-copy" }, h("strong", {}, `${score}%`), h("span", {}, advice.label)),
  );
  return root;
}
import { h } from "./dom.js";

export function mediciLogo({ size = 42 } = {}) {
  const scale = size <= 28 ? "medici-logo-sm" : "medici-logo-md";
  return h(
    "span",
    { class: `medici-logo ${scale}` },
    h("img", {
      src: "/assets/medici-giraffe-logo.png",
      alt: "",
      width: String(size),
      height: String(size),
    }),
  );
}

export function brandLockup() {
  return h(
    "div",
    { class: "brand" },
    mediciLogo({ size: 42 }),
    h(
      "div",
      {},
      h("h1", {}, "Medici"),
      h("p", {}, "A calmer way to tailor outreach and apply"),
    ),
  );
}
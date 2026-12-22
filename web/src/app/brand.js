import { h } from "./dom.js";

/** The giraffe and the name. The image is decoration; the name is the link's text. */
export function brand() {
  return h(
    "a",
    { class: "brand", href: "#/" },
    h("img", { src: "/assets/logo-96.png", alt: "", width: "40", height: "42" }),
    h("span", { class: "wordmark" }, "Medici"),
  );
}

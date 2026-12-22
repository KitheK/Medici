// A small stand-in for the browser's page. It has no innerHTML on purpose: server text may only
// arrive through textContent.

class Node {
  constructor(document) {
    this.ownerDocument = document;
    this.parentNode = null;
    this.childNodes = [];
  }

  get isConnected() {
    let node = this;
    while (node.parentNode) node = node.parentNode;
    return node === this.ownerDocument.documentElement;
  }

  get textContent() {
    return this.childNodes.map((child) => child.textContent).join("");
  }

  set textContent(value) {
    this.replaceChildren(...(value === "" ? [] : [String(value)]));
  }

  append(...items) {
    for (const item of items) {
      const node = item instanceof Node ? item : new Text(this.ownerDocument, String(item));
      node.remove();
      node.parentNode = this;
      this.childNodes.push(node);
    }
  }

  replaceChildren(...items) {
    for (const child of [...this.childNodes]) child.remove();
    this.append(...items);
  }

  remove() {
    if (!this.parentNode) return;
    const siblings = this.parentNode.childNodes;
    siblings.splice(siblings.indexOf(this), 1);
    this.parentNode = null;
  }
}

class Text extends Node {
  constructor(document, data) {
    super(document);
    this.data = data;
  }

  get textContent() {
    return this.data;
  }
}

function classTokens(el) {
  return (el.getAttribute("class") ?? "").split(/\s+/).filter(Boolean);
}

function setClassTokens(el, tokens) {
  if (tokens.length === 0) el.removeAttribute("class");
  else el.setAttribute("class", tokens.join(" "));
}

class ClassList {
  constructor(el) {
    this.el = el;
  }

  toggle(name, force) {
    const tokens = classTokens(this.el);
    const has = tokens.includes(name);
    const on = force === undefined ? !has : Boolean(force);
    const next = on ? (has ? tokens : [...tokens, name]) : tokens.filter((part) => part !== name);
    setClassTokens(this.el, next);
    return on;
  }

  add(name) {
    this.toggle(name, true);
  }

  remove(name) {
    this.toggle(name, false);
  }
}

class Element extends Node {
  constructor(document, tag) {
    super(document);
    this.tagName = tag.toUpperCase();
    this.attributes = new Map();
    this.listeners = new Map();
    this.style = {};
    this.value = "";
    this.checked = false;
    this.disabled = false;
    this.hidden = false;
    this.classList = new ClassList(this);
  }

  get className() {
    return this.getAttribute("class") ?? "";
  }

  set className(value) {
    setClassTokens(this, String(value).split(/\s+/).filter(Boolean));
  }

  setAttribute(name, value) {
    this.attributes.set(name, String(value));
  }

  getAttribute(name) {
    return this.attributes.get(name) ?? null;
  }

  removeAttribute(name) {
    this.attributes.delete(name);
  }

  addEventListener(type, listener) {
    this.listeners.set(type, [...(this.listeners.get(type) ?? []), listener]);
  }

  focus() {
    this.ownerDocument.activeElement = this;
  }

  scrollIntoView() {}

  get offsetWidth() {
    return 1;
  }
}

export function installDom() {
  const document = {
    title: "",
    createElement: (tag) => new Element(document, tag),
    createElementNS: (namespace, tag) => Object.assign(new Element(document, tag), { namespace }),
    createTextNode: (data) => new Text(document, data),
  };
  document.documentElement = new Element(document, "html");
  document.body = new Element(document, "body");
  document.documentElement.append(document.body);
  document.activeElement = document.body;
  globalThis.document = document;
  return document;
}

export function all(root, match) {
  const test = typeof match === "string" ? (el) => el.tagName === match.toUpperCase() : match;
  const found = [];
  const visit = (node) => {
    if (!(node instanceof Element) || node.hidden) return;
    if (test(node)) found.push(node);
    node.childNodes.forEach(visit);
  };
  visit(root);
  return found;
}

export const text = (root) => {
  if (root instanceof Text) return root.textContent;
  if (root.tagName === "WBR") return "\u200b";
  if (root.hidden) return "";
  const joined = root.childNodes.map(text).join(" ");
  return joined.replace(/ ?\u200b ?/g, "").replace(/\s+/g, " ").trim();
};

const nameOf = (el) => el.getAttribute("aria-label") ?? text(el);

export function button(root, name) {
  const found = all(root, (el) => ["BUTTON", "A"].includes(el.tagName) && nameOf(el) === name);
  if (found.length !== 1) throw new Error(`${found.length} buttons or links named "${name}"`);
  return found[0];
}

export function field(root, label) {
  const labels = all(root, (el) => el.tagName === "LABEL" && text(el).startsWith(label));
  if (labels.length !== 1) throw new Error(`${labels.length} fields labelled "${label}"`);
  const id = labels[0].getAttribute("for");
  return all(root, (el) => (id ? el.getAttribute("id") === id : el.parentNode === labels[0]
    && ["INPUT", "SELECT", "TEXTAREA"].includes(el.tagName)))[0];
}

export async function fire(el, type, extra = {}) {
  if (type === "click" && el.disabled) throw new Error("clicked a disabled button");
  const event = { type, target: el, currentTarget: el, preventDefault() {}, ...extra };
  for (const listener of el.listeners.get(type) ?? []) listener(event);
  await settle();
}

export const click = (root, name) => fire(button(root, name), "click");

export async function type(el, value) {
  el.value = value;
  await fire(el, "input");
}

export async function settle() {
  for (let i = 0; i < 20; i += 1) await Promise.resolve();
  await new Promise((resolve) => setImmediate(resolve));
}

// Küçük DOM yardımcıları. Metinler her zaman metin olarak eklenir, HTML sayılmaz.

export function h(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(props)) {
    if (value === undefined || value === null || value === false) continue;
    if (name.startsWith("on")) node.addEventListener(name.slice(2), value);
    else if (name === "class") node.className = value;
    else if (name in node && name !== "list") node[name] = value;
    else node.setAttribute(name, value === true ? "" : value);
  }
  node.append(...present(children));
  return node;
}

export function show(node, ...children) {
  node.replaceChildren(...present(children));
}

// Koşula bağlı parça yoksa (null, false, boş metin) atlanır.
const present = (children) => children.flat(Infinity).filter((child) => child || child === 0);

export function notice(text, kind = "warning") {
  return h("p", { class: kind, role: kind === "problem" ? "alert" : "note" }, text);
}

export function heading(title, ...rest) {
  return h("header", { class: "title" }, h("h1", {}, title), ...rest);
}

// Kayıtlarda r01, r02 diye duran tekrarların ekrandaki adı.
export const round = (repeat) => `${repeat}. tur`;

export function clock(seconds) {
  const minutes = Math.floor(seconds / 60);
  return minutes ? `${minutes} dk ${seconds % 60} sn` : `${seconds} sn`;
}

// Klasör yolu ve kopyalama düğmesi.
export function path(value) {
  const copy = h("button", { type: "button", class: "quiet", onclick: async () => {
    await navigator.clipboard.writeText(value);
    copy.textContent = "Kopyalandı";
    setTimeout(() => { copy.textContent = "Yolu kopyala"; }, 1500);
  } }, "Yolu kopyala");
  return h("p", { class: "path" }, h("code", {}, value), copy);
}

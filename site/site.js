// Vitrinin üç küçük canlandırması. Betik kapalıyken sayfa son haliyle okunur.
const calm = matchMedia("(prefers-reduced-motion: reduce)");
const wait = (ms) => new Promise((done) => setTimeout(done, ms));

// Komut kopyalama
for (const button of document.querySelectorAll(".copy")) {
  button.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(button.dataset.copy);
      button.textContent = "Kopyalandı";
    } catch {
      button.textContent = "Elle seç"; // tarayıcı panoya izin vermedi
    }
    setTimeout(() => { button.textContent = "Kopyala"; }, 1500);
  });
}

// Yarış: iki ayar aynı görevi yapar, kontrol edilir, kör kıyaslanır. Son hali HTML içinde durur.
{
  const race = document.getElementById("yaris");
  const states = [...race.querySelectorAll(".state")].map((node) => ({ node, text: node.lastElementChild }));
  const lanes = [states.slice(0, 2), states.slice(2)];
  const ending = [race.querySelector(".blindly"), race.querySelector(".winner")];
  const replay = race.querySelector(".replay");
  const mark = ({ node, text }, kind, label) => {
    node.className = `state ${kind}`;
    text.textContent = label;
  };

  async function play() {
    replay.disabled = true;
    states.forEach((state) => mark(state, "idle", "Sırada"));
    ending.forEach((node) => node.classList.add("later"));
    for (const turn of [0, 1]) {
      const pair = lanes.map((lane) => lane[turn]);
      await wait(350);
      pair.forEach((state) => mark(state, "busy", "Yapıyor"));
      await wait(900);
      pair.forEach((state) => mark(state, "busy", "Kontrol"));
      await wait(700);
      pair.forEach((state) => mark(state, "passed", "Doğru"));
    }
    for (const node of ending) {
      await wait(600);
      node.classList.remove("later");
    }
    replay.disabled = false;
  }

  replay.addEventListener("click", play);
  if (!calm.matches) {
    replay.hidden = false;
    play();
  }
}

// Kör A/B: hangi seçeneğin önce geleceği rastgeledir, seçimden sonra açılır.
{
  const blind = document.getElementById("blind");
  const sides = [...blind.querySelectorAll(".side")];
  const verdict = blind.querySelector(".verdict");
  const buttons = [...blind.querySelectorAll("[data-pick]")];
  if (Math.random() < 0.5) {
    sides[0].before(sides[1]);
    sides.reverse();
    sides.forEach((side, index) => { side.querySelector("h3").textContent = `${index + 1}. sonuç`; });
  }
  for (const button of buttons) {
    button.setAttribute("aria-pressed", "false");
    button.addEventListener("click", () => {
      buttons.forEach((other) => other.setAttribute("aria-pressed", String(other === button)));
      const names = sides.map((side, index) => {
        const who = side.querySelector(".who");
        side.classList.toggle("picked", String(index + 1) === button.dataset.pick);
        who.textContent = `Yapan: ${who.dataset.arm}`;
        who.classList.add("open");
        return who.dataset.arm;
      });
      const mine = button.dataset.pick ? `Sen ${names[button.dataset.pick - 1]} dedin.` : "Sen berabere dedin.";
      verdict.textContent = `${mine} Bu örnekte hakem Seçenek B dedi, çünkü arama boş çıkınca yakın sonucu gösteriyor. İki sonuç da kontrolü geçti.`;
    });
  }
}

// Pareto: seçilen noktanın neden önde veya geride olduğunu yazar, daha iyi noktalara çizgi çeker.
{
  const card = document.getElementById("pareto");
  const dots = [...card.querySelectorAll(".dot")];
  const links = card.querySelector(".links");
  const centre = (dot) => ["cx", "cy"].map((side) => Number(dot.querySelector("circle").getAttribute(side)));
  const link = (from, to) => {
    const [[x1, y1], [x2, y2]] = [centre(from), centre(to)];
    const line = document.createElementNS(links.namespaceURI, "line");
    for (const [name, value] of Object.entries({ x1, y1, x2, y2 })) line.setAttribute(name, value);
    return line;
  };
  const show = (dot) => {
    dots.forEach((other) => other.setAttribute("aria-pressed", String(other === dot)));
    for (const field of card.querySelectorAll("[data-field]")) field.textContent = dot.dataset[field.dataset.field];
    const better = dot.dataset.better.split(" ").filter(Boolean);
    links.replaceChildren(...better.map((id) => link(dot, document.getElementById(id))));
  };
  for (const dot of dots) {
    for (const event of ["pointerenter", "focus", "click"]) dot.addEventListener(event, () => show(dot));
    dot.addEventListener("keydown", (event) => {
      if (event.key !== "Enter" && event.key !== " ") return;
      event.preventDefault();
      show(dot);
    });
  }
}

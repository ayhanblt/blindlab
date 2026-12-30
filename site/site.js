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

// Terminal: aynı anda iki koşu, sonra hakem. Satırların son hali HTML içinde durur.
{
  const terminal = document.getElementById("terminal");
  const rows = [...terminal.querySelectorAll("li")].map((node) => {
    const [tone, , time] = node.children;
    return { node, tone, time, label: tone.textContent, kind: tone.className, spent: time.textContent };
  });
  const runs = rows.filter(({ node }) => !node.classList.contains("judge"));
  const bar = terminal.querySelector("progress");
  const count = terminal.querySelector("[data-count]");
  const replay = terminal.querySelector(".replay");

  const begin = ({ node, tone, time }) => {
    node.classList.remove("later");
    tone.className = "tone busy";
    tone.textContent = "çalışıyor";
    time.textContent = "";
  };
  const finish = ({ node, tone, time, label, kind, spent }) => {
    node.classList.remove("later");
    tone.className = kind;
    tone.textContent = label;
    time.textContent = spent;
  };
  const report = (done) => {
    bar.value = done;
    count.textContent = `${done}/${runs.length} koşu`;
  };

  async function play() {
    replay.disabled = true;
    rows.forEach(({ node }) => node.classList.add("later"));
    report(0);
    await wait(500);
    begin(runs[0]);
    begin(runs[1]);
    for (let done = 0; done < runs.length; done += 1) {
      await wait(750);
      finish(runs[done]);
      report(done + 1);
      if (runs[done + 2]) begin(runs[done + 2]);
    }
    for (const row of rows.slice(runs.length)) {
      await wait(600);
      finish(row);
    }
    replay.disabled = false;
  }

  replay.addEventListener("click", play);
  if (!calm.matches) {
    replay.hidden = false;
    play();
  }
}

// Kör A/B: hangi kolun A olacağı rastgeledir, seçimden sonra açılır.
{
  const blind = document.getElementById("blind");
  const sides = [...blind.querySelectorAll(".side")];
  const verdict = blind.querySelector(".verdict");
  const buttons = [...blind.querySelectorAll("[data-pick]")];
  if (Math.random() < 0.5) {
    sides[0].before(sides[1]);
    sides.reverse();
    sides.forEach((side, index) => { side.querySelector("h4").textContent = "AB"[index]; });
  }
  for (const button of buttons) {
    button.setAttribute("aria-pressed", "false");
    button.addEventListener("click", () => {
      buttons.forEach((other) => other.setAttribute("aria-pressed", String(other === button)));
      const names = sides.map((side) => {
        const who = side.querySelector(".who");
        side.classList.toggle("picked", side.querySelector("h4").textContent === button.dataset.pick);
        who.textContent = `Kol: ${who.dataset.arm}`;
        who.classList.add("open");
        return who.dataset.arm;
      });
      const mine = button.dataset.pick ? `Sen ${names["AB".indexOf(button.dataset.pick)]} dedin.` : "Sen berabere dedin.";
      verdict.textContent = `${mine} Örnekteki sahte hakem uzun olanı seçer: iki sırada da kuralli dedi. İki teslim de gizli testi geçti.`;
    });
  }
}

// Pareto: noktanın üstüne gelince, odaklanınca veya seçince sayıları yazar.
{
  const card = document.getElementById("pareto");
  const dots = [...card.querySelectorAll(".dot")];
  const show = (dot) => {
    dots.forEach((other) => other.setAttribute("aria-pressed", String(other === dot)));
    const { behind, ...values } = dot.dataset;
    const shown = { ...values, behind: behind ? `geride, önünde: ${behind}` : "önde" };
    for (const field of card.querySelectorAll("[data-field]")) field.textContent = shown[field.dataset.field];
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

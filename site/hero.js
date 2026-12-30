// Açılıştaki dört adım kendiliğinden sırayla gelir. Kullanıcı bir adıma dokununca orada durur.
// Betik kapalıyken veya hareket azaltma açıkken Pilot sahnesi son haliyle durur.
{
  const hero = document.querySelector(".hero");
  const bar = hero.querySelector(".steps");
  const steps = [...bar.querySelectorAll("input")];
  const calm = matchMedia("(prefers-reduced-motion: reduce)");

  function stop() { hero.classList.remove("auto"); }

  if (!calm.matches) {
    steps[0].checked = true;
    hero.classList.add("auto", "playing");
    // Süreyi çubuğun dolması belirler, sekme arkadayken veya sayfa aşağıdayken ilerlemez.
    bar.addEventListener("animationend", () => {
      if (!hero.classList.contains("auto")) return;
      const now = steps.findIndex((step) => step.checked);
      steps[(now + 1) % steps.length].checked = true;
    });
  }
  new IntersectionObserver(([seen]) => hero.classList.toggle("away", !seen.isIntersecting)).observe(hero);
  bar.addEventListener("click", stop);
  bar.addEventListener("input", stop); // klavye okları
}

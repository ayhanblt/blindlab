// Seçimi stil uygular (report/theme/tokens.css), burada yalnızca hatırlanır.
// Sayfa çizilmeden çalışması için modül değildir.
{
  const box = document.getElementById("theme");
  try {
    box.checked = localStorage.getItem("theme") === "dark";
    box.addEventListener("change", () => localStorage.setItem("theme", box.checked ? "dark" : "light"));
  } catch {
    // Tarayıcı depolamayı kapatmışsa seçim yalnızca bu sayfada geçerlidir.
  }
}

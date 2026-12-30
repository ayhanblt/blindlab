// Üst çubuktaki Docker göstergesi. Ayrıntısı Deneyler sayfasındaki Ortam kartındadır.
import { get } from "./api.js";

const chip = document.getElementById("health");

export async function showHealth() {
  try {
    const { problem } = await get("environment");
    chip.textContent = problem ? "Docker çalışmıyor" : "Docker hazır";
    chip.title = problem ?? "";
    chip.classList.toggle("down", Boolean(problem));
    chip.hidden = false;
  } catch {
    chip.hidden = true; // Studio'ya ulaşılamıyorsa bunu açık ekranın kendisi söyler
  }
}

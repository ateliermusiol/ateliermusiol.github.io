// Foto-Seiten: Antippen des Fotos zeigt es bildschirmfüllend auf Schwarz.
// Erneutes Tippen, das ✕ oder die Esc-Taste schließt es wieder.
// Wo der Browser es erlaubt (PC, Android), verschwinden dabei auch Adressleiste und Ränder.
(() => {
  const bild = document.querySelector("#foto img");
  if (!bild) return;

  const fenster = document.createElement("dialog");
  fenster.className = "vollbild";
  fenster.setAttribute("aria-label", "Vollbild");
  const gross = document.createElement("img");
  gross.alt = bild.alt;
  const zu = document.createElement("button");
  zu.type = "button";
  zu.className = "zu";
  zu.setAttribute("aria-label", "Schließen");
  zu.textContent = "×";
  fenster.append(gross, zu);
  document.body.append(fenster);

  bild.tabIndex = 0;
  bild.setAttribute("role", "button");
  bild.setAttribute("aria-label", `${bild.alt} – im Vollbild zeigen`);

  function oeffnen() {
    // Sofort die schon geladene Fassung zeigen, dann gegen die große tauschen.
    const scharf = bild.getAttribute("src");
    gross.src = bild.currentSrc || scharf;
    if (gross.src !== new URL(scharf, location.href).href) {
      const laden = new Image();
      laden.onload = () => { gross.src = scharf; };
      laden.src = scharf;
    }
    fenster.showModal();
    document.documentElement.style.overflow = "hidden";
    if (fenster.requestFullscreen) fenster.requestFullscreen().catch(() => {});
  }
  const schliessen = () => { if (fenster.open) fenster.close(); };

  bild.addEventListener("click", oeffnen);
  bild.addEventListener("keydown", (e) => {
    if (e.key === "Enter" || e.key === " ") { e.preventDefault(); oeffnen(); }
  });
  fenster.addEventListener("click", schliessen);
  fenster.addEventListener("close", () => {
    document.documentElement.style.overflow = "";
    if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
    bild.focus({ preventScroll: true });
  });
  // Esc beendet zuerst das echte Vollbild – dann auch die Ansicht schließen.
  document.addEventListener("fullscreenchange", () => {
    if (!document.fullscreenElement) schliessen();
  });
})();

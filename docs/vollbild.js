// Foto-Seiten: Antippen des Fotos zeigt es bildschirmfüllend auf Schwarz.
// Erneutes Tippen, das ✕ oder die Esc-Taste schließt es wieder.
// Wo der Browser es erlaubt (PC, Android), verschwinden dabei auch Adressleiste und Ränder.
// Außerdem: Blättern zum nächsten/vorherigen Foto mit den Pfeiltasten und per Wischen.
(() => {
  const bild = document.querySelector("#foto img");
  if (!bild) return;

  // Foto so groß machen, dass vom Namen oben bis „Foto: Atelier Musiol“ alles
  // ohne Scrollen auf den Bildschirm passt.
  const seite = document.querySelector(".einzeln");
  const foto = document.getElementById("foto");
  const angaben = document.querySelector(".angaben");
  let breiteVorher = 0, hoeheVorher = 0;
  function einpassen() {
    const hoehe = window.innerHeight, breite = window.innerWidth;
    // Auf dem Handy ändert sich die Höhe beim Scrollen (Adressleiste) – das ignorieren.
    if (breite === breiteVorher && Math.abs(hoehe - hoeheVorher) < 140) return;
    breiteVorher = breite; hoeheVorher = hoehe;
    const oben = foto.getBoundingClientRect().top + window.scrollY;
    const abstand = parseFloat(getComputedStyle(angaben).marginTop) || 0;
    const unten = angaben.offsetHeight + abstand + 18;
    seite.style.setProperty("--platz", `${Math.max(220, hoehe - oben - unten)}px`);
  }
  einpassen();
  window.addEventListener("resize", einpassen);
  document.fonts?.ready.then(() => { breiteVorher = 0; einpassen(); });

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
    // Die große Fassung im Format, das der Browser schon für das Foto nimmt (AVIF oder WebP).
    const scharf = (bild.currentSrc.endsWith(".avif") && bild.dataset.vollbild) || bild.getAttribute("src");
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

  // Zurück zur Galerie: in derselben Kategorie wie vorher, und die Galerie
  // zeigt das Foto, das man zuletzt angesehen hat, mittig (galerie.js).
  for (const link of document.querySelectorAll("[data-zur-galerie]")) {
    link.addEventListener("click", (e) => {
      if (e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
      let kategorie = "";
      try {
        sessionStorage.setItem("zuletzt", "foto/" + location.pathname.split("/").pop());
        kategorie = sessionStorage.getItem("kategorie") || "";
      } catch { /* ohne Speicher einfach zur Galerie */ }
      e.preventDefault();
      location.href = "../" + kategorie;
    });
  }

  // Das nächste (danach das vorherige) Foto schon im Hintergrund laden,
  // sobald dieses fertig ist: dann ist es beim Blättern sofort scharf da.
  const vorladen = () => {
    const avif = bild.currentSrc.endsWith(".avif");
    for (const pfeil of document.querySelectorAll(".pfeil.weiter, .pfeil.zurueck")) {
      const satz = (avif && pfeil.dataset.avif) || pfeil.dataset.webp;
      if (!satz) continue;
      const voraus = new Image();
      voraus.sizes = pfeil.dataset.sizes || bild.sizes;
      voraus.srcset = satz;
    }
  };
  const spaeter = () => (window.requestIdleCallback || setTimeout)(vorladen);
  if (bild.complete) spaeter(); else bild.addEventListener("load", spaeter, { once: true });

  // Blättern: Pfeiltasten am PC, Wischen auf dem Handy (nicht im Vollbild, nicht beim Zoomen).
  const gehe = (richtung) => {
    const pfeil = document.querySelector(`.pfeil.${richtung}`);
    if (pfeil) location.href = pfeil.href;
  };
  document.addEventListener("keydown", (e) => {
    if (fenster.open || e.altKey || e.ctrlKey || e.metaKey) return;
    if (e.key === "ArrowLeft") gehe("zurueck");
    if (e.key === "ArrowRight") gehe("weiter");
  });
  let start = null;
  document.addEventListener("touchstart", (e) => {
    start = !fenster.open && e.touches.length === 1 ? e.touches[0] : null;
  }, { passive: true });
  document.addEventListener("touchend", (e) => {
    if (!start || (window.visualViewport && visualViewport.scale > 1.05)) return;
    const dx = e.changedTouches[0].clientX - start.clientX;
    const dy = e.changedTouches[0].clientY - start.clientY;
    start = null;
    if (Math.abs(dx) > 60 && Math.abs(dx) > 1.5 * Math.abs(dy)) gehe(dx < 0 ? "weiter" : "zurueck");
  });
})();

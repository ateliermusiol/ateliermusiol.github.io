const fotos = window.FOTOS || [];
const kategorien = window.KATEGORIEN || [];
const $ = (id) => document.getElementById(id);
const galerie = $("galerie");
const ansicht = $("ansicht");
const gross = $("gross");

let sichtbar = [];  // Nummern der Fotos, die gerade gezeigt werden
let aktuell = 0;    // Position in "sichtbar"
let knoepfe = [];

const beschreibung = (i) => [fotos[i].titel || `Foto ${i + 1}`, (fotos[i].themen || [])[0] || fotos[i].ort]
  .filter(Boolean).join(" – ");
const istHoch = (i) => fotos[i].b / fotos[i].h < 1;
const kurz = (name) => name.toLowerCase()
  .replace(/ä/g, "ae").replace(/ö/g, "oe").replace(/ü/g, "ue").replace(/ß/g, "ss")
  .replace(/[^a-z0-9]+/g, "-");

// Menü: "Alle" und die Kategorien, die mindestens ein Foto haben.
const menue = $("kategorien");
const links = new Map();
const alle = document.createElement("a");
alle.href = "#alle";
alle.textContent = "Alle";
links.set("alle", alle);
menue.append(alle);
for (const name of kategorien) {
  if (!fotos.some((f) => (f.kategorien || []).includes(name))) continue;
  const link = document.createElement("a");
  link.href = `#${kurz(name)}`;
  link.textContent = name;
  links.set(kurz(name), link);
  menue.append(link);
}

function baueWerk(pos, breite) {
  const i = sichtbar[pos];
  const foto = fotos[i];
  const werk = document.createElement("figure");
  werk.className = "werk";
  werk.style.setProperty("--r", foto.b / foto.h);
  werk.style.setProperty("--w", `${breite}%`);
  if (istHoch(i)) werk.classList.add("hoch");
  if (pos % 2) werk.classList.add("versetzt");

  // Ein Link zur eigenen Seite des Fotos (für Google und zum Teilen);
  // ein normaler Klick öffnet aber wie gewohnt die Großansicht.
  const knopf = document.createElement("a");
  knopf.href = foto.seite;
  knopf.className = "foto";

  const bild = document.createElement("img");
  bild.loading = pos < 3 ? "eager" : "lazy";
  bild.decoding = "async";
  bild.alt = beschreibung(i);
  bild.src = foto.klein;
  // Auf großen oder hochauflösenden Bildschirmen die scharfe Version nehmen.
  bild.srcset = `${foto.klein} ${Math.round(Math.min(foto.b, 1000 * Math.min(1, foto.b / foto.h)))}w, ${foto.gross} ${foto.b}w`;
  bild.sizes = `(max-width: 640px) 90vw, ${breite}vw`;

  knopf.append(bild);
  lichtAnbringen(knopf, bild, foto);
  knopf.addEventListener("click", (e) => {
    if (e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    e.preventDefault();
    zeige(pos);
    ansicht.showModal();
    document.documentElement.style.overflow = "hidden";
  });
  knoepfe[pos] = knopf;
  werk.append(knopf);

  if (foto.titel || foto.ort) {
    const zeile = document.createElement("figcaption");
    const titel = document.createElement("b");
    titel.textContent = foto.titel;
    const ort = document.createElement("span");
    ort.className = "ort";
    ort.textContent = foto.ort;
    zeile.append(titel, ort);
    werk.append(zeile);
  }
  return werk;
}

// Galerie für die gewählte Kategorie aufbauen (ohne Auswahl: alle Fotos).
// Reihen: ein Hochformat bekommt das nächste Foto als Nachbarn,
// ein Querformat nur ein Hochformat, sonst steht es allein.
function zeigeGalerie() {
  const wahl = decodeURIComponent(location.hash.slice(1));
  const name = kategorien.find((k) => kurz(k) === wahl);
  sichtbar = fotos.map((_, i) => i)
    .filter((i) => !name || (fotos[i].kategorien || []).includes(name));
  const aktiv = name ? wahl : "alle";
  for (const [schluessel, link] of links) {
    if (schluessel === aktiv) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
  document.title = name ? `${name} – Atelier Musiol` : "Atelier Musiol – Fotografie in Steinfurt & Münsterland";

  knoepfe = [];
  galerie.replaceChildren();
  for (let pos = 0, nr = 0; pos < sichtbar.length; nr++) {
    const hier = istHoch(sichtbar[pos]);
    const paar = pos + 1 < sichtbar.length && (hier || istHoch(sichtbar[pos + 1]));
    let breiten = [hier ? 40 : 70];
    if (paar) {
      if (hier && istHoch(sichtbar[pos + 1])) breiten = nr % 2 ? [34, 42] : [42, 34];
      else breiten = hier ? [30, 56] : [56, 30];
    }
    const reihe = document.createElement("div");
    reihe.className = `reihe${paar ? "" : " solo"}${nr % 2 ? " rechts" : ""}`;
    breiten.forEach((breite, n) => reihe.append(baueWerk(pos + n, breite)));
    galerie.append(reihe);
    pos += breiten.length;
  }
}

zeigeGalerie();
window.addEventListener("hashchange", () => {
  if (ansicht.open) ansicht.close();
  zeigeGalerie();
  window.scrollTo(0, 0);
});

function zeige(pos) {
  aktuell = (pos + sichtbar.length) % sichtbar.length;
  const foto = fotos[sichtbar[aktuell]];
  gross.style.setProperty("--r", foto.b / foto.h);
  gross.style.setProperty("--b", foto.b);
  gross.alt = beschreibung(sichtbar[aktuell]);

  // Erst die Vorschau zeigen, dann gegen das große Bild tauschen.
  gross.src = foto.klein;
  const laden = new Image();
  laden.onload = () => { if (fotos[sichtbar[aktuell]] === foto) gross.src = foto.gross; };
  laden.src = foto.gross;

  $("titel").textContent = foto.titel;
  $("ort").textContent = foto.ort;
  $("text").textContent = foto.text;
  ansicht.scrollTop = 0;

  // Das nächste Bild schon im Hintergrund laden.
  new Image().src = fotos[sichtbar[(aktuell + 1) % sichtbar.length]].gross;
}

ansicht.querySelector(".zu").addEventListener("click", () => ansicht.close());
ansicht.querySelector(".zurueck").addEventListener("click", () => zeige(aktuell - 1));
ansicht.querySelector(".weiter").addEventListener("click", () => zeige(aktuell + 1));
ansicht.addEventListener("click", (e) => { if (e.target === ansicht) ansicht.close(); });
ansicht.addEventListener("close", () => {
  document.documentElement.style.overflow = "";
  const knopf = knoepfe[aktuell];
  if (!knopf) return;
  knopf.focus({ preventScroll: true });
  knopf.scrollIntoView({ block: "nearest" });
});
ansicht.addEventListener("keydown", (e) => {
  if (e.key === "ArrowLeft") zeige(aktuell - 1);
  if (e.key === "ArrowRight") zeige(aktuell + 1);
});

// Wischen auf dem Handy; Zoomen mit zwei Fingern bleibt unberührt.
let start = null;
ansicht.addEventListener("touchstart", (e) => {
  start = e.touches.length === 1 ? e.touches[0] : null;
}, { passive: true });
ansicht.addEventListener("touchend", (e) => {
  if (!start || (window.visualViewport && visualViewport.scale > 1.05)) return;
  const dx = e.changedTouches[0].clientX - start.clientX;
  const dy = e.changedTouches[0].clientY - start.clientY;
  if (Math.abs(dx) > 50 && Math.abs(dx) > 1.5 * Math.abs(dy)) {
    zeige(aktuell + (dx < 0 ? 1 : -1));
  }
  start = null;
});

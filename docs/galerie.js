const fotos = window.FOTOS || [];
const kategorien = window.KATEGORIEN || [];
const $ = (id) => document.getElementById(id);
const galerie = $("galerie");

let sichtbar = [];  // Nummern der Fotos, die gerade gezeigt werden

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

// Fotos schon laden, wenn sie noch drei Bildschirmhöhen entfernt sind,
// damit beim schnellen Scrollen keine Lücken entstehen.
const vorausLaden = new IntersectionObserver((eintraege) => {
  for (const eintrag of eintraege) {
    if (!eintrag.isIntersecting) continue;
    eintrag.target.loading = "eager";
    vorausLaden.unobserve(eintrag.target);
  }
}, { rootMargin: "300% 0px" });

function baueWerk(pos, breite) {
  const i = sichtbar[pos];
  const foto = fotos[i];
  const werk = document.createElement("figure");
  werk.className = "werk";
  werk.style.setProperty("--r", foto.b / foto.h);
  werk.style.setProperty("--w", `${breite}%`);
  if (istHoch(i)) werk.classList.add("hoch");
  if (pos % 2) werk.classList.add("versetzt");

  // Ein Klick führt zur eigenen Seite des Fotos (mit Licht und Unterschrift).
  const knopf = document.createElement("a");
  knopf.href = foto.seite;
  knopf.className = "foto";

  const bild = document.createElement("img");
  bild.loading = pos < 3 ? "eager" : "lazy";
  bild.decoding = "async";
  bild.alt = beschreibung(i);
  bild.width = foto.b;
  bild.height = foto.h;
  // Bis das Foto da ist, steht eine unscharfe Mini-Fassung an seiner Stelle.
  if (foto.platzhalter) bild.style.backgroundImage = `url("${foto.platzhalter}")`;
  // Auf großen oder hochauflösenden Bildschirmen die scharfe Version nehmen.
  const sizes = `(max-width: 640px) 90vw, ${breite}vw`;
  const satz = (stufen) => stufen.map(([breite, datei]) => `${datei} ${breite}w`).join(", ");
  const rahmen = document.createElement("picture");
  if (foto.stufen.avif.length) {   // AVIF: gleiche Qualität, weniger Daten; sonst WebP
    const quelle = document.createElement("source");
    quelle.type = "image/avif";
    quelle.srcset = satz(foto.stufen.avif);
    quelle.sizes = sizes;
    rahmen.append(quelle);
  }
  bild.sizes = sizes;
  bild.srcset = satz(foto.stufen.webp);
  bild.src = foto.klein;
  rahmen.append(bild);
  vorausLaden.observe(bild);

  knopf.append(rahmen);
  lichtAnbringen(knopf, bild, foto);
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
  document.title = name ? `${name} – Atelier Musiol` : "Atelier Musiol – Hobby-Fotograf aus Steinfurt";

  vorausLaden.disconnect();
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

// Zurück von einer Foto-Seite: das zuletzt angesehene Foto mittig zeigen.
// Liegt es nicht in der gewählten Kategorie (weitergeblättert), dann unter "Alle".
let zuletzt = null;
try {
  zuletzt = sessionStorage.getItem("zuletzt");
  sessionStorage.removeItem("zuletzt");
} catch { /* ohne Speicher nichts tun */ }
if (zuletzt) {
  const finde = () => galerie.querySelector(`a.foto[href="${CSS.escape(zuletzt)}"]`);
  if (!finde() && location.hash && location.hash !== "#alle") {
    history.replaceState(null, "", "#alle");
    zeigeGalerie();
  }
  if ("scrollRestoration" in history) history.scrollRestoration = "manual";
  // Nur so lange nachjustieren, bis man selbst scrollt.
  let selbst = false;
  for (const art of ["wheel", "touchstart", "keydown"]) {
    window.addEventListener(art, () => { selbst = true; }, { once: true, passive: true });
  }
  const mittig = () => { if (!selbst) finde()?.scrollIntoView({ block: "center" }); };
  mittig();
  document.fonts?.ready.then(mittig);
  window.addEventListener("load", mittig, { once: true });
}
// Merken, aus welcher Kategorie man ein Foto geöffnet hat.
galerie.addEventListener("click", (e) => {
  if (!e.target.closest("a.foto")) return;
  try { sessionStorage.setItem("kategorie", location.hash); } catch { /* egal */ }
});

window.addEventListener("hashchange", () => {
  zeigeGalerie();
  window.scrollTo(0, 0);
});

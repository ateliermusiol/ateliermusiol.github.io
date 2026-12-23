// Wird von der Galerie (galerie.js) und den Einzelseiten der Fotos benutzt.
// ---------------------------------------------------------------------------
// Licht hinter den Fotos: wie eine Lampe, die von hinten durch das Foto scheint.
// Für jedes Foto wird das Licht hier Pixel für Pixel berechnet, statt es dem
// Browser zu überlassen (dessen Weichzeichner rechnet nur mit 256 Stufen und
// erzeugt im Dunkeln sichtbare Treppen):
//  - zweifach gaußförmig streuen: ein heller Kern nah am Foto, ein weiter, weicher Hof
//  - erst ganz am Ende in Bildschirmwerte umrechnen, mit feinem Zufallsrauschen
//    (Dithering), sodass keine Stufen entstehen – auch nicht, wo sich Lichter treffen.
//  - das Foto wirft einen weichen Schatten auf dieses Licht, etwas nach unten versetzt:
//    dadurch schwebt es sichtbar vor der Wand
//  - dunkle Fotos leuchten stärker, helle schwächer, damit alle ähnlich wirken
// Das Licht reicht 60 % der Fotobreite über jeden Rand hinaus und ist dort exakt 0.
// Alle Maße sind Anteile der Fotobreite.
const LICHT = { breite: 120, rand: 0.6, kern: 0.075, hof: 0.14, anteilKern: 0.45,
                staerke: 3.1, saettigung: 1.35, tiefer: 0.035 };
const SCHATTEN = { staerke: 0.98, tiefer: 0.045, weich: 0.022, groesser: 0.008 };
const lichtSpeicher = new Map();

function streuen(feld, b, h, sigma) {
  // Gauß-Unschärfe als dreifache Kastenunschärfe (sehr genaue Näherung), in Fließkomma.
  const n = 3, ideal = Math.sqrt((12 * sigma * sigma) / n + 1);
  let wl = Math.floor(ideal); if (wl % 2 === 0) wl--;
  const m = Math.round((12 * sigma * sigma - n * wl * wl - 4 * n * wl - 3 * n) / (-4 * wl - 4));
  const radien = [0, 1, 2].map((k) => ((k < m ? wl : wl + 2) - 1) / 2);
  let a = feld, z = new Float32Array(feld.length);
  const kasten = (von, nach, rad, laenge, anzahl, schritt, zeile) => {
    const f = 1 / (2 * rad + 1);
    for (let j = 0; j < anzahl; j++) {
      const s0 = j * zeile;
      let summe = 0;
      for (let k = 0; k < rad && k < laenge; k++) summe += von[s0 + k * schritt];
      for (let k = 0; k < laenge; k++) {
        if (k + rad < laenge) summe += von[s0 + (k + rad) * schritt];
        nach[s0 + k * schritt] = summe * f;
        if (k - rad >= 0) summe -= von[s0 + (k - rad) * schritt];
      }
    }
  };
  for (const rad of radien) {
    kasten(a, z, rad, b, h, 1, b); [a, z] = [z, a];   // waagerecht
    kasten(a, z, rad, h, b, b, 1); [a, z] = [z, a];   // senkrecht
  }
  return a;
}

function lichtBerechnen(bild, verhaeltnis) {
  const pb = LICHT.breite, ph = Math.max(1, Math.round(pb / verhaeltnis));
  const rand = Math.round(pb * LICHT.rand);
  const b = pb + 2 * rand, h = ph + 2 * rand;
  const klein = document.createElement("canvas");
  klein.width = pb; klein.height = ph;
  const kc = klein.getContext("2d", { willReadFrequently: true });
  kc.imageSmoothingQuality = "high";
  kc.drawImage(bild, 0, 0, pb, ph);
  const quelle = kc.getImageData(0, 0, pb, ph).data;

  const lin = (v) => v / 255;   // gestreut wird in Bildschirmhelligkeit: Licht fällt sichtbar ab
  const kanal = [new Float32Array(b * h), new Float32Array(b * h), new Float32Array(b * h)];
  const tiefer = Math.round(pb * LICHT.tiefer);
  let summeHell = 0;
  for (let y = 0; y < ph; y++) {
    for (let x = 0; x < pb; x++) {
      const q = (y * pb + x) * 4;
      let rr = lin(quelle[q]), gg = lin(quelle[q + 1]), bb = lin(quelle[q + 2]);
      const hell = 0.2126 * rr + 0.7152 * gg + 0.0722 * bb;
      summeHell += hell;
      rr = Math.max(0, hell + (rr - hell) * LICHT.saettigung);
      gg = Math.max(0, hell + (gg - hell) * LICHT.saettigung);
      bb = Math.max(0, hell + (bb - hell) * LICHT.saettigung);
      const z = (y + rand + tiefer) * b + (x + rand);
      kanal[0][z] = rr; kanal[1][z] = gg; kanal[2][z] = bb;
    }
  }
  const mittel = Math.max(0.02, summeHell / (pb * ph));
  const staerke = LICHT.staerke * Math.min(2.2, Math.max(0.7, (0.34 / mittel) ** 0.7));

  const maske = new Float32Array(b * h);
  const mehr = Math.round(pb * SCHATTEN.groesser), runter = Math.round(pb * SCHATTEN.tiefer);
  for (let y = rand - mehr + runter; y < rand + ph + mehr + runter; y++)
    maske.fill(1, y * b + rand - mehr, y * b + rand + pb + mehr);
  const schatten = streuen(maske, b, h, pb * SCHATTEN.weich);

  const licht = kanal.map((k) => {
    const nah = streuen(k, b, h, pb * LICHT.kern);
    const weit = streuen(k, b, h, pb * LICHT.hof);
    const summe = new Float32Array(b * h);
    for (let i = 0; i < summe.length; i++)
      summe[i] = (LICHT.anteilKern * nah[i] + (1 - LICHT.anteilKern) * weit[i]) * staerke;
    return summe;
  });

  const ziel = new ImageData(b, h);
  const d = ziel.data;
  // Sehr helles Licht weich begrenzen, damit nichts ausbrennt.
  const begrenzen = (v) => (v < 0.5 ? v : 0.5 + 0.42 * (1 - Math.exp((0.5 - v) / 0.42)));
  // Zum Rand der Leinwand hin weich auf 0.
  const auslauf = (abstand) => { const t = Math.min(1, abstand / 26); return t * t * (3 - 2 * t); };
  const rauschen = () => Math.random() - Math.random();   // dreieckig, ±1 Stufe
  for (let i = 0; i < b * h; i++) {
    const x = i % b, y = (i - x) / b;
    const f = auslauf(Math.min(x, b - 1 - x)) * auslauf(Math.min(y, h - 1 - y))
            * (1 - SCHATTEN.staerke * Math.min(1, schatten[i]));
    const r0 = begrenzen(licht[0][i] * f), g0 = begrenzen(licht[1][i] * f), b0 = begrenzen(licht[2][i] * f);
    const deckung = Math.max(r0, g0, b0);           // Licht über Schwarz = genau die Farbe
    const a = Math.round(Math.min(255, Math.max(0, deckung * 255 + rauschen())));
    if (a === 0) continue;
    const k = 255 / deckung;
    d[i * 4] = Math.min(255, Math.round(r0 * k + rauschen()));
    d[i * 4 + 1] = Math.min(255, Math.round(g0 * k + rauschen()));
    d[i * 4 + 2] = Math.min(255, Math.round(b0 * k + rauschen()));
    d[i * 4 + 3] = a;
  }
  return ziel;
}

function lichtAnbringen(knopf, bild, foto) {
  const flaeche = document.createElement("canvas");
  flaeche.className = "licht";
  flaeche.setAttribute("aria-hidden", "true");
  knopf.prepend(flaeche);
  const malen = () => {
    try {
      let daten = lichtSpeicher.get(foto.klein);
      if (!daten) { daten = lichtBerechnen(bild, foto.b / foto.h); lichtSpeicher.set(foto.klein, daten); }
      flaeche.width = daten.width; flaeche.height = daten.height;
      flaeche.getContext("2d").putImageData(daten, 0, 0);
      flaeche.classList.add("an");
    } catch (e) { flaeche.remove(); }   // z. B. lokal ohne Server geöffnet: dann ohne Licht
  };
  if (lichtSpeicher.has(foto.klein) || (bild.complete && bild.naturalWidth)) malen();
  else bild.addEventListener("load", malen, { once: true });
}

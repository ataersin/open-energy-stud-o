// Menü simgeleri: 24 x 24 çizgi çizimler.
import { s } from "./grafik.js";

const YOL = {
  enerji: "M13 3L5 14h6l-1 7 8-11h-6z",
  gol: "M4 5v13a2 2 0 002 2h12a2 2 0 002-2V5M4 11c2-2 4-2 6 0s4 2 6 0 3-1.500 4 0M7 15h10",
  damla: "M12 3c4 5 6 8 6 11a6 6 0 01-12 0c0-3 2-6 6-11z",
  genel: "M4 11L12 4l8 7M6 10v10h12V10M10 20v-6h4v6",
  harita: "M3 6l6-2 6 2 6-2v14l-6 2-6-2-6 2zM9 4v14M15 6v14",
  hidroloji: "M7 15a4 4 0 01.5-8A5.500 5.500 0 0118 8.500 3.300 3.300 0 0117.500 15M8 18l-1 3M12.500 17l-1 3M17 18l-1 3",
  baraj: "M3 8h8M3 12h8M3 16h8M11 5h3l6 15H11z",
  taskin: "M12 3c3 4 5 6 5 9a5 5 0 01-10 0c0-3 2-5 5-9zM3 20c2-2 4-2 6 0s4 2 6 0 4-2 6 0",
  finans: "M3 7h18v11H3zM12 12.500m-2.500 0a2.500 2.500 0 105 0 2.500 2.500 0 10-5 0M6 10h.01M18 15h.01",
  suozellik: "M9 3h6M10 3v6l-5 9a2 2 0 002 3h10a2 2 0 002-3l-5-9V3M8 15h8",
  gunici: "M12 12m-8 0a8 8 0 1016 0 8 8 0 10-16 0M12 7v5l4 2",
  suyolu: "M3 5h4l9 11h5M3 9h2l9 11h7M16 16v4",
  turbin: "M12 12m-8 0a8 8 0 1016 0 8 8 0 10-16 0M12 12m-2 0a2 2 0 104 0 2 2 0 10-4 0M12 10c0-3 2-4 4-4M14 12c3 0 4 2 4 4M12 14c0 3-2 4-4 4M10 12c-3 0-4-2-4-4",
  sebeke: "M8 21L12 3l4 18M9.500 14h5M5 8h14M6.500 11h11M10.500 10l4 11M13.500 10l-4 11",
  izin: "M6 3h9l4 4v14H6zM14 3v5h5M9 13l2 2 4-4M9 18h6",
  ptf: "M3 20h18M4 15l5-6 4 4 7-9M20 9V4h-5",
  piyasa: "M4 20V9M9 20V5M14 20v-8M19 20V7M3 20h18M3 4l5-1 6 5 6-5",
  fizibilite: "M12 3v18M5 7h14M5 7l-3 7a3 3 0 006 0zM19 7l-3 7a3 3 0 006 0zM8 21h8",
  tasarim: "M4 20L15 9M13 7l4 4M15 4l5 5-2 2-5-5zM4 4h6v6H4z",
  ekonomi: "M4 20V10M10 20V4M16 20v-8M3 20h18M20 20v-5",
  takvim: "M4 6h16v14H4zM4 10h16M8 3v5M16 3v5M8 14h2M14 14h2M8 17h2",
  veri: "M4 5h16v14H4zM4 10h16M4 14.500h16M10 5v14",
  sonuc: "M4 4v16h16M7 15l4-5 3 3 5-7",
  ayarlar: "M4 7h9M17 7h3M4 17h3M11 17h9M15 7m-2 0a2 2 0 104 0 2 2 0 10-4 0M9 17m-2 0a2 2 0 104 0 2 2 0 10-4 0",
  kiyas: "M8 4v16M16 4v16M4 8l4-4 4 4M12 16l4 4 4-4",
};
export const ikon = (ad) => s("svg", { class: "ikon", viewBox: "0 0 24 24", "aria-hidden": "true" }, s("path", { d: YOL[ad] }));

const veri = JSON.parse(document.getElementById("veri").textContent);
const okuma = document.getElementById("okuma");
const cizimler = [...document.querySelectorAll("svg")];
for (const svg of cizimler) svg.addEventListener("pointermove", (olay) => {
  const kutu = svg.getBoundingClientRect(), n = +svg.dataset.n, adim = (760 - 58 - 10) / n;
  const x = (olay.clientX - kutu.left) / kutu.width * 760;
  const i = Math.min(n - 1, Math.max(0, Math.floor((x - 58) / adim)));
  okuma.textContent = veri.saat[i] + "  ·  " + veri.adlar.map((ad, k) => ad + " " + veri.seri[k][i]).join("  ·  ");
  for (const s of cizimler) for (const u of ["x1", "x2"]) s.querySelector(".imlec").setAttribute(u, 58 + (i + 0.5) * adim);
});
addEventListener("beforeprint", () => { for (const d of document.querySelectorAll("details.formul")) d.open = true; });

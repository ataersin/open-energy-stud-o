// Barajın yandan kesiti. Düşey ölçek gerçektir; yatay uzaklıklar şematiktir.
import { h, s, sayi } from "./grafik.js";
import { birimli } from "./olcu.js";

let kimlik = 0;
// d: {tip, yukseklik_m, ek_dusu_m, en_az_m, seviye_m, dusu_m, boru_boyu_m, boru_capi_m, mw, kv, km, debi (0-1), savak (bool), unite, yazi}
export function kesit(ilk) {
  const no = ++kimlik, svg = s("svg", { class: "kesit", viewBox: "0 0 960 380", role: "img", "aria-label": "Baraj, cebri boru ve santralin yandan kesiti" });
  const ciz = (d) => {
    const H = Math.max(1, d.yukseklik_m), ek = Math.max(0, d.ek_dusu_m ?? 0), pay = Math.max(1, 0.05 * H);
    // Kot: 0 dere yatağı, H en çok seviye, -ek kuyruk suyu
    const enUst = 74, enAlt = 312, y = (z) => enUst + (H + pay - z) / (H + pay + ek + 0.04 * H) * (enAlt - enUst);
    const tepe = y(H + pay), dere = y(0), kuyruk = y(-ek), su = y(Math.min(H, Math.max(0, d.seviye_m))), beton = d.tip === "beton", bas = 372;
    const boy = dere - tepe, sag = beton ? bas + 16 + Math.min(120, 0.8 * boy) : bas + 26 + Math.min(170, 1.5 * boy), sol = beton ? bas : bas - Math.min(150, 1.1 * boy);
    const sx = Math.max(sag + (ek > 1 ? 150 : 34), 640), by = Math.min(kuyruk - 8, 304), zemin = kuyruk + 10, kiyi = kuyruk - 12;
    const yamac = ek > 1 ? `L${sag + 20} ${dere} C${sag + 70} ${dere} ${sx - 70} ${zemin - 14} ${sx - 26} ${zemin - 4}` : `L${sag + 10} ${zemin - 4} L${sx - 26} ${zemin - 4}`;
    const calisiyor = d.debi > 0, hiz = calisiyor ? Math.max(0.4, 1.4 - d.debi) : 0;
    const boruY = Math.max(y(Math.max(0.12 * H, (d.en_az_m ?? 0) - 0.12 * H)), su + 6), boruYol = `M${bas - 4} ${boruY} L${sag + 6} ${Math.min(dere + 6, boruY + (dere - boruY) * 0.6 + 6)} L${sx - 4} ${by - 8}`;
    const kalin = Math.min(13, 6 + (d.boru_capi_m ?? 1.5));
    const agac = (x, z, b = 1) => s("g", { transform: `translate(${x} ${z}) scale(${b})` }, s("path", { d: "M0 0V-6", stroke: "#6b5537", "stroke-width": 2 }), s("path", { d: "M-7 -5L0 -23L7 -5Z", fill: "#4d7a4b" }), s("path", { d: "M0 -23L7 -5H0Z", fill: "#3f6840" }));
    const etiket = (x, z, metin, hiza = "start") => s("text", { x, y: z, "text-anchor": hiza }, metin);
    const direk = (x, z, b) => s("g", { stroke: "#4b5a61", "stroke-width": 1.6, fill: "none" }, s("path", { d: `M${x - 9} ${z}L${x} ${z - b}L${x + 9} ${z}M${x - 6} ${z - b * 0.35}L${x + 5} ${z - b * 0.6}M${x + 6} ${z - b * 0.35}L${x - 5} ${z - b * 0.6}M${x - 15} ${z - b * 0.82}H${x + 15}M${x - 11} ${z - b * 0.66}H${x + 11}` }));
    const g = (ad, a, b) => s("linearGradient", { id: `${ad}-${no}`, x1: 0, y1: 0, x2: 0, y2: 1 }, s("stop", { offset: 0, "stop-color": a }), s("stop", { offset: 1, "stop-color": b }));
    const dol = (ad) => `url(#${ad}-${no})`;
    svg.replaceChildren(...[
      s("defs", {}, g("gok", "#d3e8f1", "#f4f8f6"), g("su", "#4fa9cb", "#125a7d"), g("kaya", "#a39a83", "#6f6856"), g("govde", beton ? "#e3e6e5" : "#c3ab7e", beton ? "#a9b1b1" : "#977f56"),
        s("pattern", { id: `tas-${no}`, width: 26, height: 18, patternUnits: "userSpaceOnUse" }, s("path", { d: "M3 5l4-2 3 3-3 2zM15 12l5-1 2 3-5 1z", fill: "#00000012" }))),
      s("rect", { width: 960, height: 380, fill: dol("gok") }),
      s("path", { d: `M0 ${tepe - 6} Q120 ${tepe - 62} 240 ${tepe - 22} T520 ${tepe - 4} T760 ${Math.min(210, tepe + 34)} T960 ${Math.min(200, tepe + 24)} V380 H0Z`, fill: "#b9cdb9" }),
      s("path", { d: `M0 ${tepe + 12} Q150 ${tepe - 22} 300 ${tepe + 20} T620 ${Math.min(240, tepe + 50)} T960 ${Math.min(250, tepe + 62)} V380 H0Z`, fill: "#9dbb9b" }),
      // Göl
      s("path", { d: `M0 ${su} H${bas + 2} V${dere + 2} H200 Q90 ${dere - boy * 0.12} 0 ${dere - boy * 0.24}Z`, fill: dol("su") }),
      [0.25, 0.5].map((k) => s("path", { d: `M0 ${su + (dere - su) * k} H${bas}`, stroke: "#ffffff30", "stroke-width": 1 })),
      s("path", { d: `M0 ${su} H${bas}`, stroke: "#e8f6fb", "stroke-width": 2.2 }),
      // Zemin
      s("path", { id: `z-${no}`, d: `M0 ${dere - boy * 0.24} Q90 ${dere - boy * 0.12} 200 ${dere} H${sag} ${yamac} L960 ${zemin} V380 H0Z`, fill: dol("kaya") }),
      s("path", { d: `M0 ${dere - boy * 0.24} Q90 ${dere - boy * 0.12} 200 ${dere} H${sag} ${yamac} L960 ${zemin} V380 H0Z`, fill: `url(#tas-${no})` }),
      s("path", { d: `M${sag} ${dere} ${yamac.replace(/^L/, "L")}`, stroke: "#6f9a5f", "stroke-width": 4, fill: "none" }),
      ek > 1 && [agac(sag + 44, dere + 3, 0.9), agac(sag + 66, dere + 8, 0.75)],
      // Kuyruk suyu
      s("path", { d: `M${sx + 74} ${kuyruk} H960 V${zemin + 10} H${sx + 60}Z`, fill: dol("su") }),
      calisiyor && s("path", { d: `M${sx + 80} ${kuyruk + 5} H950`, class: "akis", style: `animation-duration:${hiz}s`, stroke: "#d8f0f8", "stroke-width": 2 }),
      // Gövde
      s("path", { d: `M${sol} ${dere + 8} L${beton ? bas : bas - 6} ${tepe} H${bas + (beton ? 16 : 20)} L${beton ? bas + 16 : bas + 20} ${tepe + (beton ? boy * 0.12 : 0)} L${sag} ${dere + 8}Z`, fill: dol("govde"), stroke: "#7b7a6d", "stroke-width": 1.4 }),
      !beton && s("path", { d: `M${bas - 14} ${dere + 14} L${bas + 3} ${tepe + 5} H${bas + 11} L${bas + 30} ${dere + 14}Z`, fill: "#8a5f3c" }),
      beton && [0.3, 0.55, 0.8].map((k) => s("path", { d: `M${bas} ${tepe + boy * k} H${bas + 16 + (sag - bas - 16) * Math.max(0, (k - 0.12) / 0.88)}`, stroke: "#8d979755", "stroke-width": 1 })),
      s("path", { d: `M${bas - 6} ${tepe - 5} H${bas + 20}`, stroke: "#59666b", "stroke-width": 2 }),
      d.savak && s("path", { d: `M${bas + 12} ${su - 1} Q${bas + 34} ${su} ${(bas + sag) / 2 + 26} ${(tepe + dere) / 2 + 4} T${sag + 26} ${dere + 1}`, class: "akis", stroke: "#eaf8fd", "stroke-width": 6, fill: "none", style: "animation-duration:.5s" }),
      // Su alma yapısı ve boru
      s("rect", { x: bas - 16, y: tepe - 16, width: 12, height: Math.max(10, boruY + 8 - tepe + 16), fill: "#cfd6d6", stroke: "#7f8b8f" }),
      s("path", { d: boruYol, stroke: "#5d4a26", "stroke-width": kalin + 3, fill: "none", "stroke-linejoin": "round" }), s("path", { d: boruYol, stroke: "#e2a52c", "stroke-width": kalin, fill: "none", "stroke-linejoin": "round" }),
      calisiyor && s("path", { d: boruYol, class: "akis", style: `animation-duration:${hiz}s`, stroke: "#1a78a0", "stroke-width": 3, fill: "none" }),
      // Santral
      s("rect", { x: sx - 12, y: by - 42, width: 88, height: zemin - by + 46, fill: "#f3f5f4", stroke: "#6d7b80" }), s("path", { d: `M${sx - 18} ${by - 42} L${sx + 32} ${by - 60} L${sx + 82} ${by - 42}Z`, fill: "#0b4a5e" }),
      [0, 1, 2].map((k) => s("rect", { x: sx - 2 + 25 * k, y: by - 35, width: 15, height: 10, fill: "#a9cfdd" })),
      s("rect", { x: sx + 20, y: by - 20, width: 24, height: 11, rx: 2, fill: "#c2510c" }), s("path", { d: `M${sx + 32} ${by - 9} V${by + 2}`, stroke: "#4b5a61", "stroke-width": 3 }),
      s("g", { transform: `translate(${sx + 32} ${by + 6})` }, s("g", { class: calisiyor ? "cark" : "", style: `animation-duration:${hiz * 1.6}s` }, s("circle", { r: 11, fill: "#1a78a0", stroke: "#0b4a5e", "stroke-width": 1.5 }), [0, 60, 120].map((a) => s("path", { d: "M0 -10V10", stroke: "#fff", "stroke-width": 2, transform: `rotate(${a})` })))),
      // Şalt ve hat, akarsuyun arkasındaki kıyıda
      s("path", { d: `M${sx + 76} ${kuyruk} L${sx + 92} ${kiyi} H960 V${kuyruk}Z`, fill: "#86a77f" }),
      s("rect", { x: sx + 92, y: kiyi - 20, width: 22, height: 20, fill: "#8b999e", stroke: "#4b5a61" }), s("path", { d: `M${sx + 98} ${kiyi - 20}v-8M${sx + 108} ${kiyi - 20}v-8`, stroke: "#4b5a61", "stroke-width": 2.5 }),
      direk(sx + 164, kiyi, 70), direk(sx + 262, kiyi, 70),
      [-15, 15].map((k) => s("path", { d: `M${sx + 103 + k / 3} ${kiyi - 28} Q${sx + 130} ${kiyi - 44} ${sx + 164 + k} ${kiyi - 57} Q${sx + 214 + k} ${kiyi - 46} ${sx + 262 + k} ${kiyi - 57} L960 ${kiyi - 53}`, stroke: "#4b5a61", fill: "none" })),
      // Ölçüler
      s("g", { class: "olcu" },
        s("path", { d: `M12 ${y(H)}H150`, "stroke-dasharray": "5 4" }), etiket(14, y(H) - 6, `En çok seviye ${sayi(H, H < 10 ? 1 : 0)} m`),
        d.en_az_m != null && [s("path", { d: `M12 ${y(d.en_az_m)}H${bas - 22}`, "stroke-dasharray": "5 4", style: "stroke:#fff" }), s("text", { x: 14, y: y(d.en_az_m) + 15, class: "acik" }, `En az seviye ${sayi(d.en_az_m, H < 10 ? 1 : 0)} m`)],
        s("path", { d: `M${sx + 300 > 946 ? 946 : sx + 300} ${su} V${kuyruk} m-5 -7l5 7l5 -7 M${sx + 300 > 946 ? 946 : sx + 300} ${su} m-5 7l5 -7l5 7` }), s("path", { d: `M${bas + 26} ${su}H952`, "stroke-dasharray": "2 5" }),
        s("text", { x: 936, y: Math.max(su + 22, (su + kuyruk) / 2 - 30), "text-anchor": "end", class: "buyuk" }, `Düşü ${sayi(d.dusu_m, d.dusu_m < 20 ? 1 : 0)} m`),
        etiket((sol + sag) / 2, Math.min(372, dere + 28), `${beton ? "Beton" : "Dolgu"} gövde, ${sayi(H, H < 10 ? 1 : 0)} m`, "middle"),
        d.boru_boyu_m && etiket((sag + sx) / 2, Math.min(372, zemin + 32), `Boru ${sayi(d.boru_boyu_m)} m${d.boru_capi_m ? `, çap ${sayi(d.boru_capi_m, 1)} m` : ""}`, "middle"),
        s("text", { x: sx + 32, y: by - 66, "text-anchor": "middle", class: "buyuk" }, d.yazi?.[0] ?? (d.mw < 1 ? `${sayi(1000 * d.mw)} kW` : `${birimli(d.mw, "MW", d.mw < 10 ? 1 : 0)}`)),
        etiket(952, zemin + 32 > 372 ? 372 : zemin + 32, d.kv ? `${sayi(d.kv, d.kv % 1 ? 1 : 0)} kV hat, ${sayi(d.km ?? 0)} km` : "", "end"),
        d.yazi?.[1] && etiket(bas - 26, su - 8, d.yazi[1], "end")),
    ].flat(Infinity).filter(Boolean));
  };
  ciz(ilk);
  return { el: h("div", { class: "kesit-kap" }, svg), guncelle: ciz };
}

// Yükseklik karolarını arka planda çözer ve gölgelendirir; harita gezilirken ekran takılmaz.
import { kabartma } from "./arazi.js";

onmessage = async ({ data: { k, resim, zoom, x, y } }) => {
  try {
    const bmp = await createImageBitmap(resim, { colorSpaceConversion: "none", premultiplyAlpha: "none" }), g = new OffscreenCanvas(256, 256).getContext("2d", { willReadFrequently: true });
    g.drawImage(bmp, 0, 0);
    const d = g.getImageData(0, 0, 256, 256).data, z = new Float32Array(65536);
    for (let i = 0; i < 65536; i++) z[i] = d[4 * i] * 256 + d[4 * i + 1] + d[4 * i + 2] / 256 - 32768;
    const boya = await createImageBitmap(new ImageData(kabartma({ z, en: 256, boy: 256, zoom, x0: x * 256, y0: y * 256 }), 256, 256));
    postMessage({ k, z, boya }, [z.buffer, boya]);
  } catch (e) { postMessage({ k, hata: e.message }); }
};

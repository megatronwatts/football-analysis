/** Pictures are drawn on a canvas and sent as JPEG: any format the browser can open works, large photos become small, and
 *  the camera and place notes inside them stay on the phone. */
async function open(file: File): Promise<ImageBitmap | HTMLImageElement> {
  try { return await createImageBitmap(file, { imageOrientation: "from-image" }); } catch { /* older browsers: an <img> below */ }
  const url = URL.createObjectURL(file);
  try {
    const img = new Image();
    img.src = url;
    await img.decode();
    return img;
  } catch {
    throw new Error("That picture could not be opened. Try a JPG or PNG.");
  } finally { URL.revokeObjectURL(url); }
}

/** -> a data: URL. `square` cuts the middle out, for profile photos. */
export async function toJpeg(file: File, side: number, square = false, quality = 0.85): Promise<string> {
  const img = await open(file);
  const [w, h] = "naturalWidth" in img ? [img.naturalWidth, img.naturalHeight] : [img.width, img.height];
  const cut = Math.min(w, h);
  const scale = Math.min(1, side / (square ? cut : Math.max(w, h)));
  const c = document.createElement("canvas");
  c.width = Math.max(1, Math.round((square ? cut : w) * scale));
  c.height = Math.max(1, Math.round((square ? cut : h) * scale));
  const g = c.getContext("2d");
  if (!g) throw new Error("That picture could not be opened.");
  g.fillStyle = "#fff"; g.fillRect(0, 0, c.width, c.height);           // JPEG has no transparency
  g.imageSmoothingQuality = "high";
  if (square) g.drawImage(img, (w - cut) / 2, (h - cut) / 2, cut, cut, 0, 0, c.width, c.height);
  else g.drawImage(img, 0, 0, c.width, c.height);
  return c.toDataURL("image/jpeg", quality);
}

export const asDataUrl = (file: File) => new Promise<string>((ok, no) => {
  const r = new FileReader();
  r.onload = () => ok(String(r.result)); r.onerror = () => no(new Error("That file could not be read."));
  r.readAsDataURL(file);
});

/** Bytes in a base64 data: URL. */
export const sizeOf = (dataUrl: string) => Math.floor((dataUrl.length - dataUrl.indexOf(",") - 1) * 3 / 4);

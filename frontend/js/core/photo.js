// Phone photos are often 5 MB or more. Making them smaller here saves data, fits hosts with small upload limits, drops the
// location, and turns iPhone HEIC pictures into a kind the server accepts (in browsers that can open them).
const SIDE = 2048, SMALL = 1_500_000, ACCEPTED = ['image/jpeg', 'image/png', 'image/webp'];

export const fit = (w, h, side = SIDE) => { const k = Math.min(1, side / Math.max(w, h)); return [Math.max(1, Math.round(w * k)), Math.max(1, Math.round(h * k))]; };

export async function smaller(file) {
  if (file.size <= SMALL && ACCEPTED.includes(file.type)) return file;
  try {
    const full = await createImageBitmap(file, { imageOrientation: 'from-image' });
    const canvas = document.createElement('canvas');
    [canvas.width, canvas.height] = fit(full.width, full.height);
    canvas.getContext('2d').drawImage(full, 0, 0, canvas.width, canvas.height);
    full.close();
    // PNG and WebP pictures can be see-through, which JPEG cannot store.
    const type = ['image/png', 'image/webp'].includes(file.type) ? 'image/webp' : 'image/jpeg';
    const out = await new Promise(done => canvas.toBlob(done, type, .88));
    return out && (out.size < file.size || !ACCEPTED.includes(file.type)) ? new File([out], `photo.${out.type.split('/')[1]}`, { type: out.type }) : file;
  } catch { return file; } // the server says clearly when it cannot read a picture
}

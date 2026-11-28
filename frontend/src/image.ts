// Resizes and compresses a photo in the browser before upload: a phone photo
// of 3-8 MB becomes a JPEG of roughly 150-400 KB, which makes the upload and
// the AI analysis faster and cheaper.

const MAX_SIDE = 1280;
const QUALITY = 0.85;
const MAX_INPUT_BYTES = 25 * 1024 * 1024;

export class ImageError extends Error {}

async function decode(file: File): Promise<CanvasImageSource & { width: number; height: number }> {
  if ("createImageBitmap" in window) {
    try {
      return await createImageBitmap(file, { imageOrientation: "from-image" });
    } catch {
      // fall back to an <img> element below
    }
  }
  const url = URL.createObjectURL(file);
  try {
    const img = new Image();
    img.src = url;
    await img.decode();
    return img;
  } catch {
    throw new ImageError("Impossible de lire cette image. Utilisez une photo JPEG ou PNG.");
  } finally {
    URL.revokeObjectURL(url);
  }
}

export async function compressImage(file: File): Promise<Blob> {
  if (!file.type.startsWith("image/") && file.type !== "") {
    throw new ImageError("Ce fichier n'est pas une image.");
  }
  if (file.size > MAX_INPUT_BYTES) {
    throw new ImageError("Image trop volumineuse (maximum 25 Mo).");
  }
  const source = await decode(file);
  const ratio = Math.min(1, MAX_SIDE / Math.max(source.width, source.height));
  const width = Math.round(source.width * ratio);
  const height = Math.round(source.height * ratio);
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  const context = canvas.getContext("2d");
  if (!context) throw new ImageError("Votre navigateur ne peut pas traiter cette image.");
  context.drawImage(source, 0, 0, width, height);
  if ("close" in source && typeof source.close === "function") source.close(); // free the full-size bitmap
  const blob = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, "image/jpeg", QUALITY));
  if (!blob) throw new ImageError("La compression de l'image a échoué.");
  return blob;
}

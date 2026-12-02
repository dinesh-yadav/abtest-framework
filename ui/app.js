/**
 * Browser-side preview of the same weighted hashing idea used by the Python engine.
 * This is illustrative only and not wired to persistent experiment storage.
 */

async function sha256Bytes(text) {
  const data = new TextEncoder().encode(text);
  const digest = await crypto.subtle.digest("SHA-256", data);
  return new Uint8Array(digest);
}

function parseWeights(raw) {
  return raw.split(",").map((part) => {
    const [name, weight] = part.split(":").map((s) => s.trim());
    return { name, weight: Number(weight) };
  });
}

async function assignVariant(experimentId, userId, variants) {
  const bytes = await sha256Bytes(`${experimentId}:${userId}`);
  const bucket = ((bytes[0] << 24) | (bytes[1] << 16) | (bytes[2] << 8) | bytes[3]) >>> 0;
  const total = variants.reduce((sum, v) => sum + v.weight, 0);
  const point = (bucket * total) / 2 ** 32;
  let cumulative = 0;
  for (const variant of variants) {
    cumulative += variant.weight;
    if (point < cumulative) return variant.name;
  }
  return variants[variants.length - 1].name;
}

document.getElementById("assignBtn").addEventListener("click", async () => {
  const experimentId = document.getElementById("experimentId").value.trim();
  const userId = document.getElementById("userId").value.trim();
  const variants = parseWeights(document.getElementById("weights").value);
  const result = document.getElementById("result");

  try {
    const variant = await assignVariant(experimentId, userId, variants);
    result.textContent = JSON.stringify(
      { experimentId, userId, variant, note: "local preview only" },
      null,
      2
    );
  } catch (err) {
    result.textContent = String(err);
  }
});

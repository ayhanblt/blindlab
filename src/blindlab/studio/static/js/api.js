// Sunucuyla konuşan tek yer. Hata, kullanıcıya gösterilecek metinle fırlatılır.

async function request(address, options) {
  let response;
  try {
    response = await fetch(`/api/${address}`, options);
  } catch {
    throw new Error("Studio'ya ulaşılamıyor. Terminalde kapandıysa yeniden başlat: blindlab studio");
  }
  if (!response.ok) {
    const answer = await response.json().catch(() => ({}));
    throw new Error(answer.error ?? `Beklenmeyen yanıt (${response.status})`);
  }
  return response;
}

export const get = async (address) => (await request(address)).json();

export const post = async (address, body = {}) =>
  (await request(address, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  })).json();

export async function download(address, name) {
  const content = await (await request(address)).blob();
  const link = document.createElement("a");
  link.href = URL.createObjectURL(content);
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 10_000);
}

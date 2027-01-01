// Kör A/B'de hangi çıktılar yan yana gelir, karşısı boşsa neden boştur?
export const SIDES = ["A", "B"];

// Sırası, sunucunun çıktıları dizdiği sıradır.
const KINDS = { picture: "görsel", video: "video", page: "sayfa", table: "tablo", document: "belge", text: "metin" };
const LOGS = ["stdout.log", "stderr.log"];

// Aynı adlı çıktılar aynı satıra gelir, böylece karşılaştırılan şey göz hizasında kalır.
// Karşılığı olmayanlar da kendi türünün yanında durur, sayfanın sonuna düşmez.
export function rows(sides) {
  const found = new Map();
  for (const side of SIDES) {
    for (const output of sides[side].outputs) {
      const place = `${output.place}/${output.name}`;
      found.set(place, { ...found.get(place), [side]: output });
    }
  }
  const order = Object.keys(KINDS);
  const kind = (row) => order.indexOf((row.A ?? row.B).kind);
  return [...found.values()].sort((one, two) => kind(one) - kind(two));
}

// Satırda `side` tarafı boşsa yazılacak açıklama. Dosyanın hiç olmaması ile adının farklı olması ayrılır.
export function absence(side, row, sides, all) {
  const other = SIDES.find((known) => known !== side);
  const { kind, name, place } = row[other];
  const { changes } = sides[side];
  if (place === "delivery") {
    if (changes.deleted.includes(name)) return `${side} bu dosyayı sildi.`;
    if (sides[other].changes.changed.includes(name)) return `${side} bu dosyayı değiştirmedi, başlangıçtaki hali duruyor.`;
  } else if (LOGS.includes(name)) {
    return `${side} tarafında bu çıktı yok.`;
  }
  const what = place === "delivery" ? "dosya" : "kanıt dosyası";
  // Karşılığı olabilecekler: bu tarafın, kendisi de eşsiz kalan aynı türdeki çıktıları.
  const alone = all.filter((known) => known[side]?.kind === kind && !known[other]).length;
  return alone
    ? `${side} tarafında bu adla ${what} yok. Başka adlı ${alone} ${KINDS[kind]} ayrı satırda gösteriliyor.`
    : `${side} tarafında bu ${what} yok. Farklı adla kaydedilmiş bir karşılığı da görünmüyor.`;
}

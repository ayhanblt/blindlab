"""Vitrindeki örnek raporun temsili kayıtları. Hiçbir model çalıştırılmadı, değerler elle yazıldı.

Yalnızca koşular, kararlar ve videoların yeri burada durur. Oranları, maliyetleri ve Pareto'yu
motor hesaplar. Sayfayı `example_page.py` kurar.
"""

from __future__ import annotations

from itertools import combinations

from blindlab.core.clips import Clip
from blindlab.core.comparisons import TIE, Comparison, State, eligible
from blindlab.core.results import Result, Results
from blindlab.core.reviews import Review

A, B, C = ARMS = ("Seçenek A", "Seçenek B", "Seçenek C")
DESCRIPTIONS = {
    A: "Sade ayar: Ek kural yok; en hızlı ve en ucuz kurulum.",
    B: "Kurallı ayar: Kısa çalışma kuralı ve kontrol listesi eklendi.",
    C: "Uzun talimat: Çok detaylı yönerge ve ekstra denetim adımı.",
}
TIMEOUT_SECONDS = 300
JUDGE_COST = 0.018  # bir hakem çağrısı
JUDGE = {
    "agent": "temsili hakem",
    "model": None,
    "compare_failed": False,
    "family": None,
    "related_arms": [],
}

# ---- Video kanıtlı görev: kör kıyastaki gibi yalnızca 1. ve 2. çıktı görünür ----
SEARCH = "Sipariş listesine arama kutusu ekle"
SEARCH_TESTS = ("Doğru yazılan ürün bulunur", "Boş arama bütün listeyi gösterir")
FIRST, SECOND = OUTPUTS = ("1. çıktı", "2. çıktı")
MADE_BY = {FIRST: A, SECOND: B}  # kararlardan sonra açılır
SEARCH_REASON = (
    "Yazım hatasında en yakın sonucu öneriyor ve ilgili siparişleri gösteriyor,"
    " ötekinde ekran boş kalıyor."
)
SEARCH_NOTE = "Yanlış yazdığımı hemen anladım, aradığımı da buldum."

# ---- Kod görevi ----
EXPORT = "Siparişleri tabloya aktar"
EXPORT_TESTS = ("Bütün siparişler aktarılır", "Türkçe harfler bozulmaz")
REPEATS = 5
# Kol → her tekrarın süresi (sn) ve maliyeti (dolar)
RUNS = {
    A: ((29.4, 0.055), (31.0, 0.062), (33.2, 0.058), (30.1, 0.066), (34.8, 0.059)),
    B: ((36.5, 0.104), (38.0, 0.112), (41.2, 0.108), (37.1, 0.118), (39.9, 0.108)),
    C: ((58.7, 0.212), (62.0, 0.224), (66.4, 0.218), (60.3, 0.231), (64.9, 0.215)),
}
# Kalan koşular: (kol, tekrar) → kalan test ve testin söylediği
MISSED = {
    (A, 3): (EXPORT_TESTS[1], "dosyada ş ve ğ yerine soru işareti çıktı"),
    (A, 5): (EXPORT_TESTS[0], "120 siparişten 100'ü aktarıldı"),
    (B, 5): (EXPORT_TESTS[0], "iptal edilen siparişler dosyada yok"),
    (C, 2): (EXPORT_TESTS[1], "dosyada ı yerine i çıktı"),
    (C, 5): (EXPORT_TESTS[0], "son sayfadaki siparişler dosyada yok"),
}
# Hakemin iki yanıtı: kazanan kol ve gerekçesi. İkincisinde yerler değişir, tekse aynısı söylenir.
VERDICTS = {
    (1, A, B): ((B, "Tarihler okunur biçimde yazılmış, ötekinde ham sayı olarak duruyor."),),
    (1, A, C): ((C, "Aktarma bitince dosyanın adını yazıyor, ötekinde bir bilgi yok."),),
    (1, B, C): ((B, "Aynı işi daha az değişiklikle yapıyor ve var olan düzene uyuyor."),),
    (2, A, B): ((B, "Tutar sütunu toplanabilir durumda, ötekinde yazı olarak kalmış."),),
    (3, B, C): ((C, "Uzun listede ilerlemeyi gösteriyor, ötekinde ekran bir süre donuyor."),),
    (4, A, B): (
        (B, "Sütun başlıkları daha açık yazılmış."),
        (A, "Kod daha kısa ve okunması daha kolay, iki dosya da aynı."),
    ),
    (4, A, C): ((A, "İstenen kadarını yapıyor, ötekinde istenmeyen bir ayar ekranı var."),),
    (4, B, C): ((B, "Tarih ve tutar sütunları düzeltme istemeden okunuyor."),),
}


def video_results() -> Results:
    """Tek kıyas: iki çıktı, otomatik kontrol, hakem ve insan kararı."""
    runs = (_run(SEARCH, FIRST, 1, 28.6, 0.054), _run(SEARCH, SECOND, 1, 35.9, 0.101))
    decided = {"choice": "B", "note": SEARCH_NOTE}
    return Results(
        repeats=1,
        tasks=(SEARCH,),
        arms=OUTPUTS,
        runs=runs,
        judge=JUDGE,
        comparisons=(_comparison(SEARCH, 1, OUTPUTS, ((SECOND, SEARCH_REASON),)),),
        reviews=(Review(SEARCH, 1, OUTPUTS, State.DECIDED, "", OUTPUTS, decided),),
        clips=tuple(
            Clip(SEARCH, output, f"kanit/{number}-cikti.mp4", f"kanit/{number}-cikti.png")
            for number, output in enumerate(OUTPUTS, start=1)
        ),
    )


def code_results() -> Results:
    runs = {
        (arm, repeat): _run(EXPORT, arm, repeat, *RUNS[arm][repeat - 1], MISSED.get((arm, repeat)))
        for arm in ARMS
        for repeat in range(1, REPEATS + 1)
    }
    comparisons = []
    for repeat in range(1, REPEATS + 1):
        for arms in combinations(ARMS, 2):
            if skipped := eligible(*(runs[arm, repeat] for arm in arms), False):
                comparisons.append(Comparison(EXPORT, repeat, arms, skipped))
            else:
                comparisons.append(_comparison(EXPORT, repeat, arms, VERDICTS[repeat, *arms]))
    return Results(
        repeats=REPEATS,
        tasks=(EXPORT,),
        arms=ARMS,
        runs=tuple(runs.values()),
        judge=JUDGE,
        comparisons=tuple(comparisons),
        descriptions=DESCRIPTIONS,
    )


def _run(
    task: str,
    arm: str,
    repeat: int,
    seconds: float,
    cost: float,
    missed: tuple[str, str] | None = None,
) -> Result:
    tests = SEARCH_TESTS if task == SEARCH else EXPORT_TESTS
    record = {
        "failure": None,
        "agent_seconds": seconds,
        "timeout_seconds": TIMEOUT_SECONDS,
        "cost_usd": cost,
        "network": True,
    }
    verdicts = {test: {"passed": True, "detail": ""} for test in tests}
    if missed:
        verdicts[missed[0]] = {"passed": False, "detail": missed[1]}
    return Result(task, arm, repeat, record, tests, (), verdicts)


def _comparison(
    task: str, repeat: int, arms: tuple[str, str], given: tuple[tuple[str, str], ...]
) -> Comparison:
    one, two = arms
    asks = tuple(
        {
            "answer": {
                "winner": dict(zip(shown, "AB", strict=True)).get(winner, TIE),
                "reason": why,
            },
            "failure": None,
            "unseen": {"A": [], "B": []},
            "cost_usd": JUDGE_COST,
        }
        for shown, (winner, why) in (((one, two), given[0]), ((two, one), given[-1]))
    )
    return Comparison(task, repeat, arms, State.DECIDED, asks, asks)

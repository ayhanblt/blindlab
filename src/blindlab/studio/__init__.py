"""Motoru tarayıcıdan kullandıran yerel arayüz. Hesap yapmaz, Docker'ı çağırmaz.

server.py    HTTP: yalnızca bu bilgisayar, kaynak denetimi
api.py       adresler ve verdikleri yanıtlar
library.py   deney klasörlerini bulur, açar, örnekten kopyalar
drafts.py    form ↔ experiment.toml ve prompt.md (yazan: toml_edit.py)
monitor.py   canlı durum ve sonuç görünümü
review.py    kör A/B ekranı
sessions.py  motoru ayrı süreçte başlatır ve durdurur (süreç: worker.py)
static/      ekranlar. Renkler ve ortak parçalar report/theme içinden gelir
"""

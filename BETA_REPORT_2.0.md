# SacrificeFish 2.0.0-beta1 raporu (14.12.2026)

**Durum: beta. 2.0 Stable değildir.** Maç örneklemleri küçük (10'ar oyun).

## 1. Eski / yeni
| | 1.2.0 MaxSac | 2.0 MaxSac | 2.0 Balanced (yeni varsayılan) | Normal |
|---|---|---|---|---|
| Referansla aynı en iyi hamle | %67,0 | %75,8 | %78,0 | %82,3 |
| Ortalama kayıp (cp) | 27,6 | 10,6 | 9,7 | 9,9 |
| Hatalı feda (kazanılmış/eşit, 671 konum) | 19 (%2,83) | 5 (%0,75) | 3 (%0,45) | 3 (%0,45) |
| Sağlam feda yakalama (239) | %84,1 | %84,5 | %82,4 | %82,8 |
| Yanlış fedadan kaçınma (57) | %87,7 | %93,0 | %98,2 | %98,2 |
| Mat koruma (13) | 12 | 13 | 13 | 13 |

Spectacular: en iyi hamle %74,9, hatalı feda %1,19, sağlam feda %84,1.
Test bölümü (773 konum), hamle başına 100k node, hakem SF19. Sağlam feda yakalamadaki farklar güven aralığı içinde: **anlamlı artış gösterilemedi**. Normal modun feda oranı taban Stockfish'in kendisidir.

## 2. Yeni algoritmalar
- Modlar: Balanced, Spectacular, Experimental (Normal, MaximumSacrifice, Tal, Aggressive, Chaos korundu).
- 6 sınıflı feda güvenliği: sound, forced, risky_defensible, speculative, unsound, desperado.
- Sonuç sınıfı (galibiyet/beraberlik) koruması; kararsız skorlar Sound/Brilliant sayılmaz.
- MaxSac kök satırı 12 -> 4; şah çeken fedalar önce. Mat toleransı 24 -> 8 yarım hamle.
- `sacclassify` test komutu.

## 3. Düzeltilen hatalar
- MaxSac kazanılmış konumda +1,30'a kadar düşebiliyordu.
- MultiPV 12 MaxSac'ı hızlı oyunda çok zayıflatıyordu.

## 4. Değişen dosyalar
`src/{sacrifice.cpp,sacrifice.h,search.cpp,search.h,engine.cpp,misc.cpp,uci.cpp}`, `gui/{server.py,rules_test.py}`, `scripts/{sfv2_common,build_dataset_v2,eval_v2,match_v2,bench_nps}.py`, `tests/`.

## 5. Testler
- 1.2.0, orijinal paket: 311/311 (raporlanan değer doğrulandı).
- 2.0: güncel paket 311/311 bir turda, 310/311 diğer turda: `Rxd6+` testi **kararsız** (motor bazen başka bir kazanan hamle seçiyor). İki test beklentisi bilinçli değişti (varsayılan mod, sürüm adı).
- v2 testleri 75/75; Normal mod taban Stockfish ile aynı hamle ve node sayısı. GUI kural testi ve smoke testi geçti.

## 6-7. Stockfish maçları (5+0.05, 1 thread, Hash 64, renk değişimli, Syzygy/Ponder kapalı)
| A | Rakip | G-B-M | Elo [%95] |
|---|---|---|---|
| Balanced* | SF16 | 3-6-1 | +70 [-60, +226] |
| Balanced* | SF17 | 2-8-0 | +70 [-17, +168] |
| Balanced* | SF18 | 1-9-0 | +35 [-30, +102] |
| Balanced* | SF19 | 0-7-3 | -108 [-232, -6] |
| Normal* | SF19 | 1-9-0 | +35 [-30, +102] |
| MaxSac (son derleme) | SF19 | 0-5-5 | -191 [-392, -67] |
| Spectacular* | SF19 | 0-4-6 | -241 [-518, -106] |
| 1.2.0 MaxSac | SF19 | 0-2-8 | -382 [<-1000, -216] |
| MaxSac*, MultiPV 12 | SF19 | 0-0-10 | - |

\* kök aday sıralaması/MultiPV değişikliğinden önceki derleme. Spectacular son derlemeyle yeniden oynanmadı (kök satırı 10 -> 5).
Kayıtlar: `results/matches/` (PGN, NPS, derinlik, feda sayıları).

## 8-9. Feda ve Brilliant
Motorun test bölümündeki Brilliant iddiaları: 1.2.0 80, Balanced 29, MaxSac 33, Spectacular 31. 108 benzersiz iddianın 52'si SF19 ve SF18 (3M node) ile doğrulandı (feda, kayıp <=25cp, kötü değil). Bunların bir kısmı zaten kazanılmış/mat konumları. Seçilen hamleler arasında "zaten kazanmıyorken" doğrulanan: 1.2.0 36, 2.0 MaxSac 34, Balanced 33. **Daha fazla doğrulanmış aday hedefine ulaşılamadı.** Liste: `results/eval_test.json`.

## 10. NPS / RAM (boş makine, 5 konum x 3 sn, Hash 128)
| Thread | 2.0 Normal | 2.0 MaxSac | 1.2.0 Normal | 1.2.0 MaxSac | Tepe RAM |
|---|---|---|---|---|---|
| 1 | 0,76M | 0,63M | 0,65M | 0,62M | 435 MB |
| 2 | 1,04M | 0,98M | 1,09M | 1,16M | 458 MB |
| 4 | 1,52M | 1,44M | 1,59M | 1,59M | 503 MB |
| 8 | 1,77M | 1,79M | 1,82M | 1,91M | 593 MB |

Raporlanan 3,52M / 4,27M NPS **bu ölçümde doğrulanamadı**; NPS iyileşmesi yok. PGO denenmedi.

## 11. Veri seti
`datasets/DATASET_V2.md`, `datasets/v2_summary.json`.

## 12. GUI
2.0 motoru ve yeni modlar eklendi; yalnızca yerel adrese bağlanır; kural testi `gui/rules_test.py`.

## 13-14. Çalıştırma
Motor: `SacrificeFish-2.0.0-beta1.exe` (depoya alınmadı).
```powershell
.\SacrificeFish-2.0.0-beta1.exe
```
```powershell
python gui/server.py --open
```

## 15. Ulaşılamayanlar
Kanıtlanmış güç artışı (Balanced tam güç için Normal'den zayıf görünüyor: MultiPV 2), anlamlı sağlam feda artışı, daha fazla Brilliant adayı, NPS artışı; 40/100/200+ maçlık aşamalar, SPRT, evrimsel optimizasyon ve PGO süre kısıtı nedeniyle yapılmadı.

## 16. Öneriler
En yüksek güç için `SacrificeMode=Normal`. Sonraki adımlar: Balanced'i MultiPV'siz doğrulama aramasıyla değiştirmek; 100+ maç/SPRT; `Rxd6+` kararsızlığını gidermek; PGO; v2 train/dev ile parametre ayarı.

Lisans: GPLv3 (Stockfish tabanlı); `Copying.txt` korunmuştur.

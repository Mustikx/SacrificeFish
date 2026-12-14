# SacrificeFish 2.0.0-beta2 (yerel)

## MaximumSacrifice (son karar: daha çok feda)

Yeni kural: tüm feda hamleleri sığ aramayla taranır, en ucuz 4'ü derin doğrulanır, `MaxSacLossLimit`
(varsayılan 400 cp) kadar kayba mal olan sağlam olmayan fedalar da oynanır. Kazanılmış oyun en az +1,50 kalır,
mat yenen hamle oynanmaz.

40'ar maç, 5+0,05, 1 iş parçacığı, 64 MB (PGO'suz derleme):

| Sürüm / sınır | Rakip | G-B-M | Skor | Maç başına feda |
|---|---|---|---|---|
| önceki beta2 | beta1 MaxSac | 15-25-0 | %68,8 | 1,50 |
| 100 | beta1 MaxSac | 11-27-2 | %61,3 | 1,23 |
| 250 | beta1 MaxSac | 5-34-1 | %55,0 | 1,82 |
| 400 | beta1 MaxSac | 8-27-5 | %53,8 | 2,08 |
| 600 | beta1 MaxSac | 6-25-9 | %46,2 | 2,30 |
| önceki beta2 | Stockfish 19 | 2-36-2 | %50,0 | 0,93 |
| 400 | Stockfish 19 | 2-30-8 | %42,5 | 1,82 |

40 maç küçük bir örnek (yaklaşık ±10 puan). Ham kayıtlar: `results/maxsac/`.

300 konumluk geliştirme kümesi, konum başına 600 bin düğüm:

| | önceki beta2 | yeni (400) |
|---|---|---|
| Oynanan feda | 66 | 74 |
| Sağlam feda | 61 | 56 |
| Kötü feda | 1 | 11 |
| Kazanılmış/eşit konumda kötü feda | 0/250 | 7/250 (%2,8; hedef <%0,3 tutmadı) |
| Ortalama kayıp (cp) | 4,57 | 13,71 |
| Sonucu değiştiren hata | 0 | 8 |
| Rxd6+ tekrar testi | | 300/300 |

Feda sayısını asıl sınırlayan konumlar: 80 konumluk incelemede oynanmayan fedaların en ucuzu çoğunlukla 3 piyon
veya daha pahalıydı.

## Son değişiklik: Brilliant önceliği

400'lük ayar tek başına Brilliant sayısını artırmadı (300 konumda 71, önceki beta2 ile aynı). Ardından taş
fedaları piyon fedalarının önüne alındı, 6 aday doğrulanıyor, ön tarama derinleştirildi. Yalnızca hızlı kontrol
yapıldı: önceden kaçan 13 Brilliant'ta bulunan 2'den 4'e çıktı, v3 testleri 399/0. Yukarıdaki maç sonuçları bu
değişiklikten önceye aittir.

## Diğer ölçümler (MaximumSacrifice değişikliğinden önceki beta2)

- Balanced, Stockfish 19'a karşı 100 maç: 2-92-6 (%48).
- Brilliant adayı (SF16-19 doğrulaması, 300 konum): beta1 65, beta2 71 (+%9; +%20 hedefi tutmadı).
- Sağlam feda bulma artışı küçük (138 konumda yaklaşık 2); +%10 hedefi tutmadı.
- PGO: NPS yaklaşık +%3,5; 1/2/4 iş parçacığında bellek 435/458/503 MB.
- Veri seti: 8234 benzersiz konum, sızıntı yok.
- Parametre araması: 48 birleşim, ayrı doğrulama kümesi.

## Kök neden: Rxd6+ kararsızlığı

Hamle derinlik 11 ufkunda zorunlu mat (7). Sabit derinlikli kök arama bunu her seferinde çözemiyordu; adayın
odaklı ve tam derinlikte doğrulanması çözdü. Test gevşetilmedi, hamle koda gömülmedi.

## Testler

v2 77/0, v3 399/0, 1.2.0 paketi 311/0 (bir önceki çalıştırmada EvoTest[220] başarısız olmuştu), GUI analiz 21/0.
Sıkı güvenlik testleri artık `MaxSacLossLimit=45` ile çalışıyor; varsayılan için yeni kontroller eklendi.
101 ve 110 paketleri eski sürüm numarası beklediği için başarısız. GUI terfi testi iki eşit mat hamlesinden
birini zorunlu tutuyordu; konumu tek kazandıran hamleli olanla değiştirildi.

## Yapılmayanlar

200-500 maçlık 4. aşama, ayrı sabit düğüm turnuvası, yeni MaximumSacrifice için Brilliant ölçümü, tamamlanmış
1000 konumluk bağımsız test (istek üzerine durduruldu).

## Çalıştırma

`python gui/server.py` veya herhangi bir UCI arayüzünde `SacrificeFish-2.0.0-beta2.exe`,
`setoption name SacrificeMode value MaximumSacrifice`. Derleme ve GPLv3 notları README'de.

# SacrificeFish – Feda Odaklı Satranç Motoru

**SacrificeFish**, resmi [Stockfish](https://github.com/official-stockfish/Stockfish) açık kaynak deposu üzerine geliştirilmiş, **GPL-3.0** lisanslı, yüksek performanslı ve UCI uyumlu bir satranç motorudur.

Geleneksel motorların aksine SacrificeFish, kazanma ihtimalini koruyan (veya `Maximum Sacrifice` modunda sonuçtan bağımsız) hamleler arasında **en büyük, en yaratıcı ve en uzun gerçek taş feda kombinasyonunu** arar.

## 2.0.0-beta2

İndir: [Windows x86-64 AVX2](https://github.com/Mustikx/SacrificeFish/releases/tag/v2.0.0-beta2).

Ana arama değiştirilmeden yapılır; ardından seçilen feda adayları tek tek, daha derin olarak doğrulanır.
Modlar: `Normal`, `Balanced`, `MaximumSacrifice`, `Spectacular`, `Experimental` (varsayılan kapalı), `Analysis`
(oynanan hamleyi değiştirmeden adayları raporlar).

| Seçenek | Varsayılan | Açıklama |
|---------|------------|----------|
| `SacrificeStrategy` | `Forcing` | `Static`, `Dynamic`, `Forcing`, `Compensation`, `Adaptive`, `WdlRisk`, `Hybrid` |
| `VerifyCandidates` / `VerifyDepthBonus` | 3 / 5 | Doğrulanacak aday sayısı ve ek derinlik |
| `MainSearchPercent` / `VerifyNodePercent` | 60 / 80 | Ana arama ve doğrulama bütçesi |
| `SoundLossTolerance` / `RiskyLossTolerance` / `WdlTolerance` | 15 / 45 / 60 | Güvenlik eşikleri |
| `SacrificeReport` | `false` | Her aday için `info string candidate ...` satırı |
| `MaxSacLossLimit` | 400 | Yalnız `MaximumSacrifice`: bir feda için göze alınan en fazla kayıp (0–600 cp) |

`MaximumSacrifice` artık tüm feda hamlelerini tarar ve sağlam olmayan fedaları da oynar; güç kaybı pahasına
daha çok feda yapar. Daha güvenli oyun için `MaxSacLossLimit` değerini 45'e indirin.

Derleme (MSYS2 MinGW-w64, `src` klasöründe): `make -j2 build ARCH=x86-64-avx2 COMP=mingw`.
NNUE ağı `nn-6abd563d6cfa.nnue` `make net` ile resmî Stockfish sunucusundan alınır.

Arayüz: `python gui/server.py` (yalnızca yerel erişim), analiz sayfası `/analysis`.

Testler: `python tests/test_sacrificefish_v3.py SacrificeFish-2.0.0-beta2.exe`.
Sonuçlar: [BETA_REPORT_2.0.0-beta2.md](BETA_REPORT_2.0.0-beta2.md).

GPLv3: ikili dosya dağıtan, aynı sürümün kaynak kodunu ve `Copying.txt` dosyasını da vermek zorundadır.
Veri setlerindeki pozisyonlar ana oyunlardan türetilmiştir; kaynaklar kayıtların `source` alanındadır.

## Temel Özellikler

- **Sacrifice Search System**: Vezir, kale, kalite, fil, at, piyon fedaları; çifte/üçlü/ardışık fedalar; sessiz feda teklifleri; uzun vadeli konumsal fedalar; reddedilen feda alternatifleri ve mat ile sonuçlanan feda zincirleri.
- **Anti-Pruning & Ek Arama Bütçesi**: Geleneksel aramanın erken eleyebileceği feda adaylarına `SacrificeDepth` içinde budama koruması ve daha düşük LMR indirimi uygulanır.
- **Çift Sayma Korumalı Feda Değerlendiricisi**: Aynı taşın feda değeri birden fazla kez sayılmaz; normal taş değişimleri ve kaybettiren hatalar gerçek fedadan ayrılır.
- **5 Oyun Modu** (Varsayılan: `Chaos`):
  - `Normal`: Standart güçlü Stockfish oyunu.
  - `Tal`: Objektif olarak sağlam ve yaratıcı fedalar (en fazla 45 cp kayıp toleransı).
  - `Aggressive`: Küçük kayıplar karşılığında büyük fedalar (120 cp).
  - `Chaos` *(varsayılan)*: Kazanılabilir konumlarda maksimum gerçek feda (220 cp, büyük üstünlükte 300 cp'ye kadar; kazanma ihtimalini korur).
  - `Maximum Sacrifice`: Oyun sonucunu ikinci plana koyarak maksimum gerçek feda arar.
- **Standart Stockfish Performansı**: NNUE değerlendirme, AVX2 optimizasyonu, çok çekirdekli arama (SMP), transpozisyon tablosu, alpha-beta, iterative deepening, quiescence search ve düşük RAM (`Hash`) desteği.

## UCI Seçenekleri

| Seçenek | Tip | Varsayılan | Açıklama |
|---------|-----|------------|----------|
| `SacrificeMode` | combo | `Chaos` | `Normal`, `Tal`, `Aggressive`, `Chaos`, `MaximumSacrifice` (`Maximum Sacrifice` takma adı da desteklenir) |
| `SacrificeIntensity` | spin (0–100) | `100` | Feda tercih yoğunluğu |
| `SacrificeDepth` | spin (1–120) | `40` | Feda zinciri analizi için maksimum yarım hamle |
| `SacrificeSearchBudget` | spin (0–100) | `40` | Feda adaylarına ayrılan ek hesaplama bütçesi (%) |
| `QueenSacrificeWeight` | spin (0–500) | `120` | Vezir fedası ağırlığı |
| `RookSacrificeWeight` | spin (0–500) | `115` | Kale / kalite fedası ağırlığı |
| `MinorPieceSacrificeWeight` | spin (0–500) | `105` | Fil ve at fedası ağırlığı |
| `PawnSacrificeWeight` | spin (0–500) | `100` | Piyon fedası ağırlığı |
| `KingAttackWeight` | spin (0–500) | `115` | Rakip şah saldırı baskısı ağırlığı |
| `SetupScoreWeight` | spin (0–500) | `140` | Saldırı hazırlık zekâsı ağırlığı (MaxSac 4.0) |
| `RiskySacrificeWeight` | spin (0–500) | `115` | Sağlam fakat riskli feda tercih ağırlığı |
| `MultiSacrificeBonus` | spin (0–500) | `135` | Çoklu taş feda zinciri çarpanı |
| `BrilliantCandidateWeight` | spin (0–500) | `200` | Haricî Brilliant (!!) adayı öncelik ağırlığı |
| `MaximumEvaluationLoss` | spin (0–2000) | `200` | Objektif değerlendirmede izin verilen maksimum cp kaybı |
| `AllowLosingSacrifices` | check | `false` | Kaybettiren fedalara açık izin |
| `Threads`, `Hash`, `MultiPV` | spin | Stockfish varsayılanı | Standart Stockfish ayarları |

## Analiz Çıktısı

Standart UCI çıktısını bozmadan `bestmove` öncesinde isteğe bağlı `info string sacrifice ...` satırı üretilir:

```text
info string sacrifice move <uci> override <true|false> obj_score <cp X|mate Y> sac_score <N> sac_material <cp> recovered <cp> sac_chain <tip> best_defense <uci> defense_status <durum> risk <low|medium|high|extreme> [mate <N>] reason <neden>
```

## Derleme

### Windows (MSYS2 MinGW-w64)
```powershell
.\scripts\build_windows.ps1 -Arch x86-64-avx2
```

### Linux
```bash
chmod +x scripts/build_linux.sh
./scripts/build_linux.sh x86-64-avx2
```

## Testler ve Dokümantasyon

```bash
# 311 maddelik otomatik test paketi (v1.0 korunmuş + MaxSac 4.0 + regresyonlar + evo_test)
python tests/test_sacrificefish_120.py ./SacrificeFish-1.2.0.exe

# 200 pozisyonluk bağımsız veri kümesi karşılaştırması (1.2.0 vs 1.1.0 vs 1.0.1 vs SF19)
python scripts/eval_evo_test.py

# Çoklu Stockfish (16–19) Brilliant doğrulaması
python scripts/brilliant_verifier.py evolution/all_match_sacrifices_120.json evolution/brilliant_verified_120.json
```

- [CHANGELOG.md](CHANGELOG.md)
- [EVOLUTION_LOG.md](EVOLUTION_LOG.md)
- [FINAL_COMPARISON.md](FINAL_COMPARISON.md)
- [TOP_50_SACRIFICES.md](TOP_50_SACRIFICES.md)
- Rakip Raporları: [SF16](STOCKFISH_16_REPORT.md) | [SF17](STOCKFISH_17_REPORT.md) | [SF18](STOCKFISH_18_REPORT.md) | [SF19](STOCKFISH_19_REPORT.md)
- [ALGORITHM_REPORT.md](ALGORITHM_REPORT.md)
- [RISK_ANALYSIS_REPORT.md](RISK_ANALYSIS_REPORT.md)
- [SACRIFICE_ACCURACY_REPORT.md](SACRIFICE_ACCURACY_REPORT.md)
- [BENCHMARK_REPORT.md](BENCHMARK_REPORT.md)
- [TEST_REPORT.md](TEST_REPORT.md)

## Lisans

Bu proje **GNU General Public License v3.0 (GPL-3.0)** kapsamında dağıtılmaktadır. Ayrıntılar için `Copying.txt` dosyasına bakın.

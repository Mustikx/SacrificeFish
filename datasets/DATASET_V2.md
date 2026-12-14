# SacrificeFish v2 veri seti

- 4.034 benzersiz konum (train 2398 / dev 863 / test 773), oyun bazlı bölme, aynı ve ayna konum sızıntısı yok (`v2_summary.json`).
- Kaynaklar: `datasets/raw/*.pgn` (PGN Mentor tarzı usta oyun koleksiyonları; hamle dizileri), v1.x veri setleri. Ham PGN dosyaları depoya alınmadı; yeniden dağıtım koşulları yayımlamadan önce ayrıca kontrol edilmeli.
- Etiket: değiştirilmemiş Stockfish 19, 1 thread, Hash 64, 600.000 node (`scripts/build_dataset_v2.py`). Etiket önbelleği: `v2_cache/`.
- `test` bölümü parametre ayarında kullanılmadı.

# Top 50 Multi-Stockfish Verified Sacrifices (`TOP_50_SACRIFICES.md`)

Each sacrifice below (`sac_material >= 250 cp`) was independently evaluated across **all four unmodified official Stockfish versions (SF16, SF17, SF18, SF19)** in [`evolution/brilliant_verified_120.json`](evolution/brilliant_verified_120.json).
Disclaimer: *`Brilliant Cand (SF16-19)` means consensus across SF16–SF19 matching public Chess.com Article `8572705` criteria, not official Chess.com certification.*

| # | Source | Context / Game | Move (SAN) | Type | Mat (cp) | SF16 Drop | SF17 Drop | SF18 Drop | SF19 Drop | SF19 After | SF16-19 Consensus | FEN |
|---:|--------|----------------|------------|------|---------:|----------:|----------:|----------:|----------:|-----------:|-------------------|-----|
| 1 | match | s1_v120_sf16 G2 m44 | `Qf3` | `rook` | 500 | -57 | -5 | -48 | -47 | 0 | **Brilliant Cand** | `4kq2/1p4rp/pQ2N3/4p3/P1P1P2n/6P1/5P1K/8 b - - 0 44` |
| 2 | match | s1_rc1_sf17 G4 m111 | `Rb4` | `rook` | 400 | 5 | -55 | -6 | 3 | -27 | **Brilliant Cand** | `8/8/kPK5/2B5/2N5/8/8/1r6 b - - 10 111` |
| 3 | match | s1_v120_sf18 G1 m20 | `exd5` | `rook` | 400 | -14 | 27 | 27 | 4 | -29 | **Brilliant Cand** | `r3r3/q1p2pk1/1b1pbn1p/3p4/p3P3/5NNP/PP1QRPP1/R5K1 w - - 0 20` |
| 4 | match | s1_rc1_sf17 G3 m33 | `Re3` | `minor` | 330 | -1 | 3 | 2 | 31 | 2 | **Brilliant Cand** | `6k1/8/3r2p1/7p/3B4/1p1R1P1P/5P1K/8 w - - 1 33` |
| 5 | match | s1_v120_sf16 G1 m21 | `cxb7` | `minor` | 320 | 37 | -2 | 2 | -36 | 8 | **Brilliant Cand** | `5rk1/1pp3pp/2P1pn2/4q3/4p3/2PP3P/5RP1/2NQ2K1 w - - 0 21` |
| 6 | match | s1_rc1_sf16 G5 m26 | `Nd5` | `minor` | 320 | 33 | 11 | 0 | 0 | 0 | **Brilliant Cand** | `3r1k2/1R2b3/p3ppQ1/8/3q4/P1N5/2P3PP/4K3 w - - 3 26` |
| 7 | match | s1_v120_sf19 G1 m44 | `Rxa6` | `exchange` | 300 | 3 | 13 | -1 | 1 | -1 | **Brilliant Cand** | `7k/R7/p3Np1p/8/8/6KP/p4PP1/7r w - - 0 44` |
| 8 | match | s1_rc1_sf16 G1 m14 | `Bc5` | `minor` | 330 | 8 | 37 | 3 | -4 | -55 | Sound | `1rb1k1nr/2pq2pp/pbp2p2/4p3/4P3/BQP2N2/P2N1PPP/R4RK1 w k - 2 14` |
| 9 | match | s1_rc1_sf16 G3 m8 | `Qe2` | `minor` | 330 | 172 | 29 | 21 | 2 | -69 | Sound | `r1bqkb1r/2pp1ppp/p1n5/1p2p3/B2P4/5N2/PPP2nPP/RNBQR1K1 w kq - 0 8` |
| 10 | match | s1_rc1_sf17 G4 m37 | `Rh8` | `minor` | 330 | -13 | -31 | -9 | 52 | -108 | Sound | `r7/1pp1kr2/p2pbp2/5P2/1PP1RB2/8/P1KN4/8 b - - 0 37` |
| 11 | match | s1_v120_sf19 G1 m36 | `Rd2` | `minor` | 320 | 8 | 73 | 51 | 7 | -4 | Sound | `3r2k1/3P2pp/p4p2/2p5/p3N3/Nr1R3P/5PP1/6K1 w - - 3 36` |
| 12 | match | s1_rc1_sf16 G3 m12 | `c3` | `minor` | 320 | 12 | 51 | 35 | 11 | -52 | Sound | `r2qkb1r/2p2ppp/p1n1b3/1p1p4/3Pp1P1/1B3N2/PPP1Q1P1/RNB1R1K1 w kq - 0 12` |
| 13 | match | s1_v120_sf18 G4 m7 | `b5` | `minor` | 320 | 6 | -21 | -1 | 16 | -65 | Sound | `r1bqk2r/1pppbppp/p1n5/4p3/B2Pn3/5N2/PPP2PPP/RNBQR1K1 b kq - 2 7` |
| 14 | match | s1_v110_sf19 G3 m9 | `Nd2` | `minor` | 320 | 51 | 38 | 31 | 19 | -23 | Sound | `r1bq1rk1/1pppbppp/p1n5/4P3/B2Nn3/8/PPP2PPP/RNBQ1RK1 w - - 1 9` |
| 15 | match | s1_rc1_sf17 G2 m12 | `b5` | `minor` | 320 | 31 | 22 | 17 | 26 | -41 | Sound | `r4rk1/1pp1qppp/p1np1n2/3Pp1N1/2B5/3PP3/PPP3PP/R3QRK1 b - - 0 12` |
| 16 | historical_evo_test | Ivanchuk (URS Army-ch) | `Qf3` | `queen` | 1220 | 2 | -14 | 1 | -3 | 26 | **Brilliant Cand** | `r1b1k1nr/pppp1ppp/2N2q2/2b5/4P3/8/PPP2PPP/RNBQKB1R w KQkq - 1 6` |
| 17 | historical_evo_test | Fischer (New York Rosenwald) | `Be6` | `queen` | 900 | 10 | -8 | 3 | -54 | 322 | **Brilliant Cand** | `r3r1k1/pp3pbp/1qp3p1/2B5/2BP2b1/Q1n2N2/P4PPP/3R1K1R b - - 3 17` |
| 18 | historical_evo_test | Alekhine (DSB-17.Kongress) | `e5` | `queen` | 900 | -52 | -25 | -43 | -37 | 254 | **Brilliant Cand** | `3r2r1/ppk5/4pp2/7p/3PpB2/PP5P/2P2P2/1R2qB1K b - - 1 27` |
| 19 | historical_evo_test | Bronstein (URS-ch17) | `Be2` | `queen` | 900 | -2 | 57 | 4 | -20 | 65 | **Brilliant Cand** | `2r2rk1/2q1bppp/p3pn2/P3N3/2bP4/2R4Q/1P3PPP/2BR2K1 b - - 1 25` |
| 20 | historical_evo_test | Fischer (USA-op) | `Bxd6` | `queen` | 900 | -55 | -26 | 28 | -5 | 509 | **Brilliant Cand** | `r1b2rk1/2q1bppp/p2P4/8/P3Q3/7P/1PPNBPP1/R1B1n1K1 b - - 0 19` |
| 21 | historical_evo_test | PolgarJ (New York Reshevsky) | `Nd5` | `queen` | 900 | 0 | 17 | 11 | -5 | 73 | **Brilliant Cand** | `2r2rk1/1p2ppbp/p2pbnp1/q5B1/2P1P3/1PN5/P2QBPPP/3R1RK1 w - - 0 14` |
| 22 | historical_evo_test | Bronstein (World Championship 19th) | `Rxd8+` | `queen` | 900 | 24 | 4 | -9 | 0 | -11 | **Brilliant Cand** | `3r2k1/6pp/2b1n3/2p1B1q1/1pP1Pp2/1P3P2/2Q1B2P/2KR4 w - - 1 35` |
| 23 | historical_evo_test | Keres (Zandvoort) | `Qxb8` | `queen` | 900 | -14 | -5 | 15 | 0 | -13 | **Brilliant Cand** | `1r2q1k1/3r2p1/pQ2pp1p/1bR5/8/B3P2P/5PP1/2R3K1 w - - 1 30` |
| 24 | historical_evo_test | Ivanchuk (EU-ch U18) | `Nxe5` | `queen` | 900 | -22 | -5 | -9 | 6 | 36 | **Brilliant Cand** | `4rrk1/pp1b3p/1q3np1/3pn3/7Q/P2B1N2/1P2NPPP/R4RK1 w - - 0 21` |
| 25 | historical_evo_test | Keres (Buenos Aires ol f-A) | `bxc5` | `queen` | 900 | 1 | 0 | -2 | 9 | -27 | **Brilliant Cand** | `8/2q1p1kp/1pp2pp1/p1P5/P2QN3/bP2P2P/5PP1/6K1 b - - 2 28` |
| 26 | historical_evo_test | Kasparov (URS-ch47) | `Rxa5` | `queen` | 900 | 1 | 29 | 2 | 16 | -14 | **Brilliant Cand** | `r2qr1k1/1pp2p2/3p2pp/RPnN4/4P3/6PP/1bPQ1PB1/5RK1 b - - 0 17` |
| 27 | historical_evo_test | Fischer (Candidats Tournament) | `hxg6+` | `queen` | 900 | 18 | 1 | 23 | 18 | 4 | **Brilliant Cand** | `3R4/2p3rk/2P1pnpp/4p1qP/1Q2P1P1/5P1K/7N/8 w - - 2 59` |
| 28 | historical_evo_test | Tal (LAT-ch) | `hxg3` | `queen` | 900 | 3 | 10 | 23 | 26 | 92 | **Brilliant Cand** | `2r1r1k1/4qpb1/2p1bnp1/NpQ1p3/1P2P2p/P5PP/5PB1/1NRR2K1 b - - 1 26` |
| 29 | historical_evo_test | Tal (Portoroz Interzonal) | `Bd2` | `queen` | 830 | -18 | 43 | -20 | -74 | 71 | **Brilliant Cand** | `r1bq1rk1/4b1pp/p7/npp1N3/2nP1p2/1B1QB2P/PP3PP1/RN2R1K1 w - - 0 18` |
| 30 | historical_evo_test | Anderssen (London 'Immortal game') | `Nxg7+` | `queen` | 800 | -10 | 20 | -10 | -10 | 19960 | **Brilliant Cand** | `r1b1k1nr/p2p1ppp/n2B4/1p1NPN1P/6P1/3P1Q2/P1P1K3/q5b1 w kq - 2 21` |
| 31 | historical_evo_test | Shirov (SochiJ-B) | `Nxd4` | `queen` | 800 | 51 | 22 | 1 | -7 | 10 | **Brilliant Cand** | `r1bqkbnr/1pp3pp/p1p2p2/8/3pP3/5N2/PPP2PPP/RNBQ1RK1 w kq - 0 7` |
| 32 | historical_evo_test | Ivanchuk (Linares) | `Qxd5` | `queen` | 800 | 9 | -1 | 7 | 0 | -11 | **Brilliant Cand** | `6k1/rr2pp1p/3n2p1/q2P4/P1p3P1/2P2R1P/4QPK1/R1B5 b - - 0 22` |
| 33 | historical_evo_test | Ivanchuk (Candidats qf3) | `axb6` | `queen` | 800 | 3 | 9 | 6 | 1 | -5 | **Brilliant Cand** | `2rr2k1/pp3ppp/1P2b3/4q3/4P3/2P1QP2/3B2PP/R3R1K1 b - - 2 23` |
| 34 | historical_evo_test | Keres (Stockholm ol) | `Nxd5` | `queen` | 800 | 8 | 13 | 8 | 4 | 15 | **Brilliant Cand** | `r1bq1rk1/p3ppbp/2p3p1/3n4/8/2N3P1/PP2PPBP/R1BQ1RK1 w - - 0 11` |
| 35 | historical_evo_test | Keres (NLD m 3940) | `dxc6` | `queen` | 800 | -29 | 44 | -10 | 8 | 97 | **Brilliant Cand** | `r1bqr1k1/pppp1pp1/2P2n1p/8/1bP4B/2NQP3/PP3PPP/R3K1NR b KQ - 0 11` |
| 36 | historical_evo_test | Spassky (URS-ch27) | `Nxe5` | `queen` | 800 | 8 | 120 | 6 | 12 | 38 | **Brilliant Cand** | `2rr2k1/2qbbpp1/p1n1pn1p/1p2P3/8/PNN3B1/1PPQB1PP/3R1RK1 b - - 0 18` |
| 37 | historical_evo_test | PolgarJ (Vienna) | `Nxe5` | `queen` | 800 | 7 | 30 | 8 | 14 | -38 | **Brilliant Cand** | `r1bq1rk1/ppp2pbp/2np1np1/4P3/2P5/2N2NP1/PP2PPBP/R1BQ1RK1 b - - 0 8` |
| 38 | historical_evo_test | Alekhine (St Petersburg) | `Bxc3` | `queen` | 910 | 16 | 32 | -49 | -80 | 567 | Sound | `4k2r/1b3p2/1n2p2p/6p1/1bpP4/1qN3B1/1PQ1PPPP/3K1B1R b k - 4 21` |
| 39 | historical_evo_test | Morphy (New Orleans m) | `Bf5` | `queen` | 900 | 72 | -346 | -108 | -148 | 815 | Sound | `3r2k1/pp1r4/1b3QBP/8/8/8/P2p1PK1/8 w - - 2 41` |
| 40 | historical_evo_test | Anderssen (Berlin m2) | `Qe1+` | `queen` | 900 | -41 | -232 | -159 | -140 | 833 | Sound | `k2rr3/pp4p1/2n1qp2/8/3p3Q/3B2B1/P4PPP/3R2K1 b - - 11 35` |
| 41 | historical_evo_test | PolgarJ (Pamplona) | `Bxd4` | `queen` | 900 | -3 | -11 | -24 | -10 | -44 | Sound | `r1bqk2r/pp1n1ppp/4p3/2bpP3/3B1P2/2N5/PPPQ2PP/R3KB1R b KQkq - 0 10` |
| 42 | historical_evo_test | Tal (URS-ch sf) | `Bxe5` | `queen` | 900 | 6 | 3 | 1 | 0 | -54 | Sound | `4r1k1/1pq2p2/p4np1/4b3/8/1NB5/PP4PP/1K1Q3R w - - 1 28` |
| 43 | historical_evo_test | Bronstein (Moscow-ch) | `Q6d8` | `queen` | 800 | -1 | 5 | -22 | -16 | -42 | Sound | `1Q6/5ppk/pQ5p/3p4/8/1Pq4P/1p3PK1/8 w - - 1 32` |
| 44 | historical_evo_test | Spassky (URS-ch25) | `Qxf3+` | `queen` | 800 | 17 | 12 | 22 | -7 | 663 | Sound | `r4r1k/pb2Nppp/1p3n2/7q/N3p3/1B2PP2/PP3P1P/2R3QK b - - 3 24` |
| 45 | historical_evo_test | Ivanchuk (Tilburg) | `Qxd5` | `queen` | 800 | 11 | -2 | 11 | 0 | -38 | Sound | `r2q1rk1/pb2pp1p/np4p1/3P4/8/1PQ2NP1/P3PPBP/R4RK1 b - - 0 14` |
| 46 | historical_evo_test | Spassky (URS-ch25) | `b7` | `queen` | 800 | -22 | 59 | 37 | 2 | 3 | Sound | `5k2/5p1p/rPR3p1/3p4/3P4/4PP1P/1p3KP1/8 w - - 0 34` |
| 47 | historical_evo_test | Keres (Hastings3738) | `cxb3` | `queen` | 800 | 33 | -40 | -6 | 5 | -54 | Sound | `rr3nk1/3bbp2/p2p2p1/3Pp3/P1pqP1P1/1P2BPQ1/R1B3K1/1N2R3 b - - 1 34` |
| 48 | historical_evo_test | Ivanchuk (Tilburg) | `Qxc5` | `queen` | 800 | -13 | -18 | 16 | 16 | -33 | Sound | `r1b2rk1/pp1nppbp/n5p1/q1P1P3/2Q2B2/P1N2N2/1P3PPP/R3KB1R b KQ - 0 11` |
| 49 | historical_evo_test | Kasparov (URS-ch47) | `Qxh6` | `queen` | 800 | 15 | 32 | 34 | 41 | -52 | Sound | `r1b1qrk1/4b3/n1p4p/5p1Q/1p1PpP2/1P2P1NP/6B1/R1B2RK1 w - - 4 25` |
| 50 | historical_evo_test | Anderssen (London m8) | `Nxg5` | `queen` | 1120 | 5 | 59 | -73 | 113 | 273 | Mixed/Edge | `rn3rk1/p3b2p/2p2p1q/3pP1pn/3P2b1/3B1NN1/PPP4P/R1BQK1R1 w - - 1 17` |

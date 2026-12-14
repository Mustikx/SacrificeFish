# SacrificeFish 1.2.0 Full 7-Stage Resumable Stockfish 16/17/18/19 Tournament Script
# Runs 1 game at a time, Ponder=false, equal Threads & Hash, auto-resumes if interrupted.
# Usage: .\scripts\run_all_stages.ps1 [-StartStage 1] [-EndStage 7] [-Threads 4] [-HashMB 512]

param(
    [int]$StartStage = 1,
    [int]$EndStage = 7,
    [int]$Threads = 4,
    [int]$HashMB = 512,
    [string]$EngineExe = ".\SacrificeFish-1.2.0.exe",
    [string]$EngineName = "SacrificeFish 1.2.0"
)

$stages = @(
    @{ Id=1; Name="stage1_15s";   Base=15;   Inc=0.3; GamesPerSF=20 },
    @{ Id=2; Name="stage2_30s";   Base=30;   Inc=0.5; GamesPerSF=20 },
    @{ Id=3; Name="stage3_60s";   Base=60;   Inc=1.0; GamesPerSF=20 },
    @{ Id=4; Name="stage4_180s";  Base=180;  Inc=2.0; GamesPerSF=10 },
    @{ Id=5; Name="stage5_300s";  Base=300;  Inc=3.0; GamesPerSF=10 },
    @{ Id=6; Name="stage6_600s";  Base=600;  Inc=5.0; GamesPerSF=4  },
    @{ Id=7; Name="stage7_1800s"; Base=1800; Inc=10.0; GamesPerSF=2 }
)

foreach ($st in $stages) {
    if ($st.Id -lt $StartStage -or $st.Id -gt $EndStage) { continue }
    foreach ($opp in @("sf16","sf17","sf18","sf19")) {
        $stageId = "$($st.Name)_$opp"
        Write-Host "`n=== Running $stageId ($($st.GamesPerSF) games @ $($st.Base)+$($st.Inc)s, T=$Threads, H=${HashMB}MB) ==="
        python -u tests/run_evolution_tournament.py `
            --stage-id $stageId `
            --engine-name $EngineName `
            --engine-exe $EngineExe `
            --opponent $opp `
            --games $st.GamesPerSF `
            --base-sec $st.Base `
            --inc-sec $st.Inc `
            --threads $Threads `
            --hash-mb $HashMB
        if ($LASTEXITCODE -ne 0) {
            throw "Stage $stageId failed with exit code $LASTEXITCODE"
        }
    }
}

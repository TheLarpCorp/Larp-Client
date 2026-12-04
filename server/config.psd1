@{
    # ---- Paths (single NTFS volume so Lidarr imports are hardlinks) ----
    Root            = 'C:\media'

    # ---- Network ----
    # Leave empty to auto-detect the IPv4 of the adapter that has a default gateway.
    ServerIP        = ''
    Ports = @{
        Lidarr      = 8686
        Prowlarr    = 9696
        Navidrome   = 4533
        DelugeWeb   = 8112
        DelugeDaemon= 58846
        Slskd       = 5030
        SlskdListen = 50300
        Gateway     = 4600
    }

    # ---- Lidarr ----
    # 'plugins' is the branch Tubifarry targets. Its Servarr artifact can expire (404);
    # the installer then falls back to LidarrFallbackBranch, which also has plugin support (verified 2026-12-04).
    LidarrBranch         = 'plugins'
    LidarrFallbackBranch = 'develop'
    InstallTubifarry     = $true
    TubifarryRepo        = 'https://github.com/TypNull/Tubifarry'

    # ---- Navidrome ----
    NavidromeAdminUser   = 'admin'      # password is generated into secrets.json

    # ---- Soulseek (optional: leave empty to skip slskd entirely) ----
    SoulseekUsername     = ''
    SoulseekPassword     = ''

    # ---- Maintenance ----
    DailyUpdateTime      = '04:00'
    ServiceLogRotateBytes= 10485760     # 10 MB
}

$ErrorActionPreference = "Stop"
Push-Location (Join-Path $PSScriptRoot "..")
try {
    if (-not (Test-Path "compose.yaml")) {
        throw "Run this script inside the Sentinel AI repository."
    }
    New-Item -ItemType Directory -Force -Path ".\data\raw", ".\artifacts\retraining" | Out-Null
    if (Test-Path ".env") {
        Write-Host "Existing .env preserved. Local directories ready."
        return
    }
    function New-Secret {
        $bytes = New-Object byte[] 32
        $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
        try { $rng.GetBytes($bytes) } finally { $rng.Dispose() }
        return ([BitConverter]::ToString($bytes)).Replace("-", "").ToLowerInvariant()
    }
    $content = [System.IO.File]::ReadAllText((Resolve-Path ".env.example").Path)
    foreach ($name in @("DJANGO_SECRET_KEY","MYSQL_PASSWORD","MYSQL_ROOT_PASSWORD")) {
        $pattern = "(?m)^" + [regex]::Escape($name) + "=[^\r\n]*"
        if ($content -notmatch $pattern) { throw "Missing required setting: $name" }
        $content = [regex]::Replace($content, $pattern, ($name + "=" + (New-Secret)))
    }
    # No data/artifacts exist in a fresh clone. Enable training only after
    # deliberate dataset preparation; synthetic alert demo remains available.
    $content = [regex]::Replace($content,'(?m)^SENTINEL_TRAINING_ENABLED=[^\r\n]*','SENTINEL_TRAINING_ENABLED=0')
    $path = Join-Path (Get-Location).Path ".env"
    [System.IO.File]::WriteAllText($path, $content, [System.Text.UTF8Encoding]::new($false))
    Write-Host "Created .env with random local credentials. Keep it out of Git."
} finally {
    Pop-Location
}

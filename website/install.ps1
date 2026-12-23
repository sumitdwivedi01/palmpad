# Installs PalmPad on Windows 10 and 11, or updates it:
#
#   irm https://palmpad.vercel.app/install.ps1 | iex
#
# Everything goes into your user folder and needs no administrator. To remove PalmPad:
#
#   & "$env:LOCALAPPDATA\PalmPad\program\uv.exe" tool uninstall palmpad

& {
    $ErrorActionPreference = 'Stop'
    $source = 'https://github.com/sumitdwivedi01/palmpad/archive/refs/heads/main.zip'
    if ($env:PALMPAD_SOURCE) { $source = $env:PALMPAD_SOURCE }  # for testing
    $folder = Join-Path $env:LOCALAPPDATA 'PalmPad\program'
    $uv = Join-Path $folder 'uv.exe'

    Write-Host 'Installing PalmPad. This takes about a minute.'

    # uv brings its own Python, so nothing else has to be installed.
    if (-not (Test-Path $uv)) {
        $env:UV_UNMANAGED_INSTALL = $folder
        try {
            # A process of its own, because uv's installer may end the one it runs in.
            powershell -NoProfile -ExecutionPolicy Bypass -Command 'irm https://astral.sh/uv/install.ps1 | iex' | Out-Null
        } finally {
            Remove-Item Env:UV_UNMANAGED_INSTALL
        }
        if (-not (Test-Path $uv)) {
            throw 'Could not download uv, which PalmPad is installed with. Is there internet?'
        }
    }

    # Windows PowerShell turns anything a program writes to stderr into an error.
    $ErrorActionPreference = 'Continue'
    & $uv tool install --quiet --python 3.13 --reinstall-package palmpad `
        --no-build-package av --no-build-package cryptography "palmpad @ $source"
    if ($LASTEXITCODE -ne 0) {
        throw 'PalmPad could not be installed. If it is running, stop it with Ctrl+C and try again.'
    }
    & $uv tool update-shell --quiet
    $env:Path = "$(& $uv tool dir --bin);$env:Path"

    Write-Host "`nDone. Start it with:`n`n  palmpad`n"
}

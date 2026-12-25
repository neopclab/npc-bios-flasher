param([string]$Python = "$PSScriptRoot\.venv\Scripts\python.exe")
$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    & $Python -c "import sys,struct; assert sys.version_info[:2]==(3,12) and struct.calcsize('P')==8, 'Python 3.12 x64 required'"
    if ($LASTEXITCODE) { throw 'Unsupported Python' }
    & $Python -m unittest discover -s tests -v
    if ($LASTEXITCODE) { throw 'Tests failed' }
    $name = 'NeoPC-GPU-BIOS-Flasher'
    $resources = @()
    & $Python -m neopc.local_engines
    if ($LASTEXITCODE) { throw 'Local engine validation failed' }
    $files = & $Python -c "from neopc.local_engines import FILES; print('\n'.join(FILES))"
    if ($LASTEXITCODE) { throw 'Cannot enumerate engine files' }
    foreach ($file in $files) {
        $folder = $file.Split('/')[0]
        $resources += @('--add-data', ".local-engines/$file;local-engines/$folder")
    }
    & $Python build_icon.py
    if ($LASTEXITCODE) { throw 'Could not generate application icon' }
    & $Python -m PyInstaller --noconfirm --onefile --windowed --noupx --distpath build/release --version-file windows-version.txt --icon build/neopc.ico --name $name @resources main.py
    if ($LASTEXITCODE) { throw 'PyInstaller failed' }
    $artifact = Join-Path $PSScriptRoot "build/release/$name.exe"
    $result = Start-Process -FilePath $artifact -ArgumentList '--smoke-test' -Wait -PassThru -WindowStyle Hidden
    if ($result.ExitCode) { throw "EXE smoke test failed ($($result.ExitCode))" }
    & $Python -c "from pathlib import Path; import sys; dest=Path('dist')/Path(sys.argv[1]).name; dest.parent.mkdir(exist_ok=True); Path(sys.argv[1]).replace(dest)" $artifact
    if ($LASTEXITCODE) { throw "Could not publish EXE. Verified build: $artifact" }
    Get-FileHash (Join-Path $PSScriptRoot "dist/$name.exe")
} finally { Pop-Location }

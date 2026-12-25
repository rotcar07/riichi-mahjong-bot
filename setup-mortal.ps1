# Run from Windows PowerShell with WSL Git, Rust MSVC and VS C++ build tools.
$ErrorActionPreference = "Stop"
Push-Location $PSScriptRoot
try {
    $python = (Resolve-Path .venv/Scripts/python.exe).Path
    uv pip install --python $python onnxruntime==1.32.0
    if ($LASTEXITCODE) { throw "ONNX Runtime installation failed" }
    & $python mortal.py
    if ($LASTEXITCODE) { throw "Model verification failed" }
    $rev = & $python -c "import mortal; print(mortal.SOURCE)"
    if ($LASTEXITCODE) { throw "Missing Mortal revision" }
    if (-not (Test-Path .mortal/src)) {
        wsl git clone --no-checkout https://github.com/Equim-chan/Mortal.git .mortal/src
        if ($LASTEXITCODE) { throw "Git clone failed" }
        wsl git -C .mortal/src checkout --detach $rev
        if ($LASTEXITCODE) { throw "Git checkout failed" }
    }
    $head = wsl git -C .mortal/src rev-parse HEAD
    if ($head -ne $rev) { throw "Expected Mortal at $rev in .mortal/src" }
    $prior = $env:PYO3_PYTHON
    try {
        $env:PYO3_PYTHON = $python
        cargo build --manifest-path .mortal/src/Cargo.toml --release --locked -p libriichi --lib
        if ($LASTEXITCODE) { throw "libriichi build failed" }
    } finally {
        $env:PYO3_PYTHON = $prior
    }
    Copy-Item .mortal/src/target/release/riichi.dll .mortal/libriichi.pyd -Force
    & $python -c "from mortal import Mortal; print('Mortal-S42 CPU ready', Mortal(0).seat)"
    if ($LASTEXITCODE) { throw "Mortal-S42 initialization failed" }
} finally {
    Pop-Location
}

$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
if (Test-Path ".tools\cargo\bin\cargo.exe") {
    $env:RUSTUP_HOME="$PWD\.tools\rustup"
    $env:CARGO_HOME="$PWD\.tools\cargo"
    $env:Path="$env:CARGO_HOME\bin;$env:Path"
}
$env:CARGO_ENCODED_RUSTFLAGS="--remap-path-prefix=$PWD=freefall"+[char]31+"-Ctarget-feature=+crt-static"
cargo build --locked --release --manifest-path clients/Cargo.toml -p freefall-windows --bin freefall-windows
if ($LASTEXITCODE) { throw 'Rust build failed' }
New-Item -Force -ItemType Directory -Path .tools,dist/FreefallPC | Out-Null
$base="$PWD\dist\FreefallPC"
$runtime="$base\runtime"
Copy-Item clients/target/release/freefall-windows.exe $base -Force
Copy-Item LICENSE "$base\LICENSE.txt" -Force
# python.org's last Windows binary release of 3.14 is due on this date (PEP 745);
# after it, 3.14 security fixes are source only. Move to a newer minor version
# before then (PLAN.md, bundled Python). The build stops once the date passes.
$pyVersion='3.14.11'
$pyBinariesEnd=[datetime]::ParseExact('2027-10-05','yyyy-MM-dd',[Globalization.CultureInfo]::InvariantCulture)
if ([datetime]::UtcNow.Date -gt $pyBinariesEnd) {throw "Python $pyVersion stopped getting Windows builds after $($pyBinariesEnd.ToString('yyyy-MM-dd')); move the bundled Python to a supported minor version"}
$pyZip=".tools/python-$pyVersion-embed-amd64.zip"
if (!(Test-Path $pyZip)) {
    Invoke-WebRequest https://www.python.org/ftp/python/$pyVersion/python-$pyVersion-embed-amd64.zip -OutFile $pyZip
}
# The SHA-256 python.org lists for python-3.14.11-embed-amd64.zip on its release page.
if ((Get-FileHash $pyZip).Hash -ne '52B9775FE08EB7344068FB2EA161482CD78FDCCBBE921603271CD60AAAEC5964') {throw 'Python archive checksum mismatch'}
if (Test-Path $runtime) {
    if ((Resolve-Path -LiteralPath $runtime).Path -ne "$PWD\dist\FreefallPC\runtime") {throw 'Unexpected runtime path'}
    Remove-Item -Recurse -Force -LiteralPath $runtime
}
Expand-Archive $pyZip $runtime
$lib="$runtime\Lib\site-packages"
Set-Content "$runtime\python314._pth" -Encoding ascii -Value @('python314.zip','.','Lib\site-packages','import site')
$flags=@('--disable-pip-version-check','--no-deps','--require-hashes','--only-binary=:all:','--python-version','3.14','-r','scripts/brain-lock-windows.txt')
python -I -m pip download @flags --dest .tools/wheels
if ($LASTEXITCODE) {throw 'Failed to download dependencies'}
python -I -m pip install @flags --no-compile --no-index --find-links .tools/wheels --target $lib
if ($LASTEXITCODE) {throw 'Failed to install dependencies'}
foreach ($name in 'setuptools','_distutils_hack','distutils-precedence.pth','bin','pythonwin','win32com','win32comext','isapi','adodbapi','win32\Demos','win32\test','win32\scripts','win32\libs','win32\include') {
    $path=Join-Path $lib $name
    if (Test-Path -LiteralPath $path) {
        $full=(Resolve-Path -LiteralPath $path).Path
        if (!$full.StartsWith("$lib\")) {throw 'Outside stage'}
        Remove-Item -LiteralPath $full -Force -Recurse
    }
}
Get-ChildItem "$lib\win32" -File | Where-Object { $_.Extension -in '.exe','.pyd','.dll' -and $_.Name -notin 'win32api.pyd','win32job.pyd','_win32sysloader.pyd' } | Remove-Item -Force
Copy-Item src/freefall $lib -Recurse
# The worker: bridge.py and its package beside it (pc/ARCHITECTURE.md).
Copy-Item pc/bridge.py "$runtime" -Force
if (Test-Path -LiteralPath "$runtime\freefall_pc") { Remove-Item -Recurse -Force -LiteralPath "$runtime\freefall_pc" }
Copy-Item pc/freefall_pc "$runtime\freefall_pc" -Recurse -Force
Get-ChildItem "$runtime\freefall_pc" -Recurse -Directory -Filter __pycache__ | Remove-Item -Recurse -Force
& "$runtime\python.exe" -I -B -c "import sys; sys.path.append(r'$runtime'); import freefall.server, win32job, mcp.os.win32.utilities, bridge; print('Engine imports passed')"
if ($LASTEXITCODE) {throw 'Embedded runtime failed'}

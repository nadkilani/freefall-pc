# Add -Fixture to test private capture and background actions in a disposable Win32 window.
param([switch]$Fixture)
$ErrorActionPreference='Stop'
Set-Location (Join-Path $PSScriptRoot "..")
if(Test-Path .tools/cargo/bin/cargo.exe) {
    $env:RUSTUP_HOME="$PWD\.tools\rustup"; $env:CARGO_HOME="$PWD\.tools\cargo"
    $env:Path="$env:CARGO_HOME\bin;$env:Path"
}
cargo test --locked --manifest-path clients/Cargo.toml -p freefall-windows -p freefall-client-core --lib
if ($LASTEXITCODE) {throw 'Rust tests failed'}
$runtime="$PWD\dist\FreefallPC\runtime\python.exe"
& $runtime -I -B pc/tests/test_policy.py
if ($LASTEXITCODE) {throw 'Policy tests failed'}
if ($Fixture) {
    cargo build --locked --manifest-path clients/Cargo.toml -p freefall-windows --bin freefall-fixture
    if($LASTEXITCODE){throw 'Fixture build failed'}
    & $runtime -I -B -u pc/fixture_test.py
    if($LASTEXITCODE){throw 'Win32 test failed'}
}
$test="$PWD\.tools\verify-$([guid]::NewGuid().ToString('N').Substring(0,6))"
New-Item -Path $test -ItemType Directory | Out-Null
foreach ($line in (Get-Content dist/SHA256SUMS.txt)) {
    $digest,$name=$line -split "  "
    if ((Get-FileHash -LiteralPath "dist\$name").Hash -ne $digest){throw "Wrong checksum for $name"}
}
Add-Type -AssemblyName System.IO.Compression.FileSystem
[IO.Compression.ZipFile]::ExtractToDirectory("$PWD\dist\FreefallPC-Portable-x64.zip","$test\portable")
$msi="$PWD\dist\FreefallPC-Setup-x64.msi"
$pkg=New-Object -ComObject WindowsInstaller.Installer
$db=$pkg.OpenDatabase($msi,0)
$query=$db.OpenView('SELECT `Target` FROM `Shortcut` WHERE `Directory_`=''ProgramMenuFolder''')
$query.Execute()
if ($query.Fetch().StringData(1) -ne '[INSTALLDIR]FreefallPC.exe'){throw 'Missing shortcut'}
$query.Close()
# Administrative extraction, without product registration.
$p=Start-Process msiexec.exe -ArgumentList "/a ""$msi"" /qn TARGETDIR=""$test\admin"" /L*v ""$test\extract.log""" -WindowStyle Hidden -PassThru -Wait
if($p.ExitCode){throw "MSI extraction failed ($($p.ExitCode)) in $test"}
foreach ($flavor in 'admin','portable'){
    $exe=@(Get-ChildItem "$test\$flavor" -Recurse -Filter FreefallPC.exe)
    if($exe.Count -ne 1){throw "Missing $flavor executable"}
    $process=Start-Process -FilePath $exe[0].FullName -WorkingDirectory "$test\$flavor" -ArgumentList '--check' -WindowStyle Hidden -PassThru
    if(!$process.WaitForExit(30000)){$process.Kill();throw 'App test timed out'}
    if($process.ExitCode){throw "$flavor smoke test failed"}
    Write-Host "Passed $flavor desktop + demo, images in $test\$flavor"
}

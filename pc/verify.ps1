# Add -Fixture to test private capture and background actions in a disposable Win32 window.
# -Look B or -Look C only runs the portable app's --check self-test in that look
# (FREEFALL_PC_LOOK, pc/DESIGN.md section 9), for its snapshots; the default run renders look A.
# -Channel NAME checks the build packaged with package.ps1 -Channel NAME (under dist\NAME).
# -Voice also runs the synthetic speech checks (--check-voice, --check-live, --check-session):
# they need English Windows speech and a default audio output, so CI does not pass it.
param([switch]$Fixture,[switch]$Voice,[string]$Look='',[ValidatePattern("^[a-zA-Z0-9_-]+$")][string]$Channel="main")
$ErrorActionPreference='Stop'
Set-Location (Join-Path $PSScriptRoot "..")
$outDir=if($Channel -eq "main"){"$PWD\dist"}else{"$PWD\dist\$Channel"}
# Runs JumpMaster.exe --check with $dir as the working folder: snapshots and check.log land there.
function Test-App($dir,$what){
    $exe=@(Get-ChildItem $dir -Recurse -Filter JumpMaster.exe)
    if($exe.Count -ne 1){throw "Missing $what executable"}
    $process=Start-Process -FilePath $exe[0].FullName -WorkingDirectory $dir -ArgumentList '--check' -WindowStyle Hidden -PassThru
    # Five minutes: with FREEFALL_DESK_E2E the self-test also runs two scripted tasks on desks (features/Desks.cs).
    if(!$process.WaitForExit(300000)){$process.Kill();throw "$what app test timed out"}
    if($process.ExitCode){throw "$what smoke test failed"}
    Write-Host "Passed $what desktop + demo, images in $dir"
}
if($Look){
    if(@('A','B','C') -notcontains $Look){throw "Look must be A, B or C"}
    $test="$PWD\.tools\verify-$([guid]::NewGuid().ToString('N').Substring(0,6))"
    New-Item -Path $test -ItemType Directory | Out-Null
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    [IO.Compression.ZipFile]::ExtractToDirectory("$outDir\JumpMaster-Portable-x64.zip","$test\$Look")
    $env:FREEFALL_PC_LOOK=$Look
    try { Test-App "$test\$Look" "look $Look" } finally { Remove-Item Env:FREEFALL_PC_LOOK -ErrorAction SilentlyContinue }
    return
}
if(Test-Path .tools/cargo/bin/cargo.exe) {
    $env:RUSTUP_HOME="$PWD\.tools\rustup"; $env:CARGO_HOME="$PWD\.tools\cargo"
    $env:Path="$env:CARGO_HOME\bin;$env:Path"
}
cargo test --locked --manifest-path clients/Cargo.toml -p freefall-windows -p freefall-client-core --lib
if ($LASTEXITCODE) {throw 'Rust tests failed'}
$env:PC_STAGE="$outDir\JumpMaster"
$runtime="$outDir\JumpMaster\runtime\python.exe"
& $runtime -I -B pc/tests/test_policy.py
if ($LASTEXITCODE) {throw 'Policy tests failed'}
if ($Fixture) {
    cargo build --locked --manifest-path clients/Cargo.toml -p freefall-windows --bin freefall-fixture
    if($LASTEXITCODE){throw 'Fixture build failed'}
    & $runtime -I -B -u pc/fixture_test.py
    if($LASTEXITCODE){throw 'Win32 test failed'}
    & $runtime -I -B -u pc/review_test.py
    if($LASTEXITCODE){throw 'Action review test failed'}
    & $runtime -I -B -u pc/review_test.py --confirm
    if($LASTEXITCODE){throw 'Confirm review test failed'}
    & $runtime -I -B -u pc/scope_test.py
    if($LASTEXITCODE){throw 'Same-name process selection failed'}
    & $runtime -I -B -u pc/qa_test.py
    if($LASTEXITCODE){throw 'Planner safety regression'}
    # A real Live voice session against the real service, timed. It runs only
    # when LIVE_TEST_GEMINI_KEY is set (it says so when skipped) and never fails the build.
    & $runtime -I -B -u pc/live_real_test.py
    # A real model at three desks at once on real pages (the Desks window's worker, client and
    # browser), timed. It runs only when DESK_TEST_GEMINI_KEY is set, which the workflow does only
    # for a run a person starts by hand with the box ticked, and it never fails the build.
    & $runtime -I -B -u pc/desk_real_test.py
    # Live on the app's defaults (whole desktop, Drive) and on one app in Background, with a
    # scripted Live service (no key): screen list, click #N on the fixture. Never fails the build.
    & $runtime -I -B -u pc/live_desktop_test.py
    # The same on real apps (Chrome, Firefox, Edge, Start, Notepad, Explorer, Run, Settings): one
    # RESULT line per step, a job-summary table, lists in shots\lists, then the browsers and
    # Explorer again with screen lists out of view switched on. It stops itself after twelve
    # minutes and never fails the build; a failure to start is only a warning.
    try { & $runtime -I -B -u pc/live_apps_test.py } catch { Write-Host "::warning title=live apps::$($_.Exception.Message)" }
    # How long Live takes to start here, cold and on a pre-started worker, with the demo
    # Live service (no key, no network). It prints a table and never fails the build.
    & $runtime -I -B -u pc/live_start_bench.py
}
$test="$PWD\.tools\verify-$([guid]::NewGuid().ToString('N').Substring(0,6))"
New-Item -Path $test -ItemType Directory | Out-Null
if($Fixture) {
    $practiceTest=Join-Path $PSScriptRoot 'practice_test.py'
    Push-Location $test
    try {
        & $runtime -I -B -u $practiceTest
        if($LASTEXITCODE){throw 'Practice control test failed'}
        $launcher=Start-Process "$env:PC_STAGE\JumpMaster.exe" -ArgumentList '--check --practice-test' -WorkingDirectory $test -WindowStyle Hidden -PassThru
        if(!$launcher.WaitForExit(90000)){$launcher.Kill();throw 'Practice launcher timed out'}
        if($launcher.ExitCode){throw "Practice launcher failed. Check $test\check.log"}
    } finally { Pop-Location }
}
foreach ($line in (Get-Content "$outDir\SHA256SUMS.txt")) {
    $digest,$name=$line -split "  "
    if ((Get-FileHash -LiteralPath "$outDir\$name").Hash -ne $digest){throw "Wrong checksum for $name"}
}
Add-Type -AssemblyName System.IO.Compression.FileSystem
[IO.Compression.ZipFile]::ExtractToDirectory("$outDir\JumpMaster-Portable-x64.zip","$test\portable")
$msi="$outDir\JumpMaster-Setup-x64.msi"
$pkg=New-Object -ComObject WindowsInstaller.Installer
$db=$pkg.OpenDatabase($msi,0)
$version=(Get-Content pc/VERSION -Raw).Trim()
$product=$db.OpenView('SELECT `Value` FROM `Property` WHERE `Property`=''ProductVersion''')
$product.Execute()
if ($product.Fetch().StringData(1) -ne $version){throw "Expected MSI version $version"}
$product.Close()
$query=$db.OpenView('SELECT `Target` FROM `Shortcut` WHERE `Directory_`=''ProgramMenuFolder''')
$query.Execute()
if ($query.Fetch().StringData(1) -ne '[INSTALLDIR]JumpMaster.exe'){throw 'Missing shortcut'}
$query.Close()
# Administrative extraction, without product registration.
$p=Start-Process msiexec.exe -ArgumentList "/a ""$msi"" /qn TARGETDIR=""$test\admin"" /L*v ""$test\extract.log""" -WindowStyle Hidden -PassThru -Wait
if($p.ExitCode){throw "MSI extraction failed ($($p.ExitCode)) in $test"}
foreach ($flavor in 'admin','portable'){
    $exe=@(Get-ChildItem "$test\$flavor" -Recurse -Filter JumpMaster.exe)
    if($exe.Count -ne 1){throw "Missing $flavor executable"}
    & (Join-Path $exe[0].DirectoryName 'runtime\python.exe') -I -B pc/precompile.py --check
    if($LASTEXITCODE){throw "Invalid $flavor worker bytecode"}
    $info=$exe[0].VersionInfo
    if($info.ProductName -ne "Jump Master" -or $info.FileDescription -ne "Jump Master" -or
       $info.FileVersion -ne "$version.0" -or $info.ProductVersion -ne $version){
        throw "Wrong $flavor desktop metadata for version $version"
    }
    Test-App "$test\$flavor" $flavor
    if(!(Test-Path -LiteralPath (Join-Path $exe[0].DirectoryName 'JumpMasterPractice.exe'))){throw "Missing $flavor practice window"}
    if($Voice){
        foreach($case in '--check-voice','--check-live','--check-session'){
            $voiceProcess=Start-Process -FilePath $exe[0].FullName -WorkingDirectory "$test\$flavor" -ArgumentList $case -WindowStyle Hidden -PassThru
            if(!$voiceProcess.WaitForExit(65000)){$voiceProcess.Kill();throw "Timeout in $flavor $case"}
            if($voiceProcess.ExitCode){throw "$flavor $case failed. Check $test\$flavor\check.log"}
            Write-Host "Passed $flavor $case"
        }
    }
}
# Last of all, because it has left File Explorer not answering on the test machine: with screen
# lists out of view switched on, a click by name on a file that Explorer's list has not made
# yet. It reports (RESULT lines, lists in shots\lists) and never fails the build.
if($Fixture -and $runtime) {
    try { & $runtime -I -B -u pc/live_apps_test.py --item-lookup } catch { Write-Host "::warning title=item lookup::$($_.Exception.Message)" }
}

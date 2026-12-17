# Build a standalone offline workspace from the packaged Python runtime.
param([string]$SourceName="JumpMaster",[string]$BuildName="JumpMaster-Workspace")
$ErrorActionPreference="Stop"
Set-Location (Join-Path $PSScriptRoot "..")
foreach($name in @($SourceName,$BuildName)){
    if($name -notmatch '^[a-zA-Z0-9_-]+$'){throw "Use a simple build folder name"}
}
$source="$PWD\dist\$SourceName"
$out="$PWD\dist\$BuildName"
if((Test-Path $out) -or (Test-Path "$out.zip")){throw "Choose a fresh BuildName"}
if(!(Test-Path "$source\runtime\python.exe")){throw "Build the regular Windows package first"}
New-Item -ItemType Directory "$out\runtime" | Out-Null
Get-ChildItem "$source\runtime" -File | Where-Object { $_.Extension -in '.pyd','.dll','.zip','._pth' -or $_.Name -in 'python.exe','LICENSE.txt' } |
    Copy-Item -Destination "$out\runtime"
Copy-Item "$source\LICENSE.txt" -Destination $out
Copy-Item pc/WORKSPACE.md -Destination "$out\START-HERE.txt"
& "$PSScriptRoot\ui.ps1" -BuildName $BuildName -WorkspacePreview
$evidence=New-Item -ItemType Directory "$PWD\.tools\preview-$([guid]::NewGuid().ToString('N'))"
$check=Start-Process "$out\JumpMasterPreview.exe" -ArgumentList '--check' -WorkingDirectory $evidence.FullName -WindowStyle Hidden -PassThru
if(!$check.WaitForExit(60000)){$check.Kill();throw "Preview timed out. See $evidence"}
if($check.ExitCode -ne 0 -or (Get-Content "$evidence\preview.log" -Raw) -ne 'Passed'){throw "Preview failed. See $evidence"}
Write-Host "Walkthrough passed. See $evidence"
[IO.Compression.ZipFile]::CreateFromDirectory($out,"$out.zip",'Optimal',$true)
Get-FileHash "$out.zip" | Format-List

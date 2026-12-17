param([ValidatePattern("^[a-zA-Z0-9_-]+$")][string]$Channel="main")
$ErrorActionPreference="Stop"
Set-Location (Join-Path $PSScriptRoot "..")
$outDir=if($Channel -eq "main"){"$PWD\dist"}else{"$PWD\dist\$Channel"}
$version=(Get-Content pc/VERSION -Raw).Trim()
if((Get-Item "$outDir\JumpMaster\JumpMaster.exe").VersionInfo.ProductVersion -ne $version){
    throw "Rebuild the desktop with pc/ui.ps1 for version $version before packaging"
}
if(!(Test-Path .tools/wix.zip)) {
    Invoke-WebRequest https://github.com/wixtoolset/wix3/releases/download/wix3141rtm/wix314-binaries.zip -OutFile .tools/wix.zip
}
if((Get-FileHash .tools/wix.zip).Hash -ne '6AC824E1642D6F7277D0ED7EA09411A508F6116BA6FAE0AA5F2C7DAA2FF43D31'){ throw "Wrong WiX archive" }
if(!(Test-Path .tools/wix/candle.exe)){Expand-Archive .tools/wix.zip .tools/wix}
if(Test-Path pc/README.md){Copy-Item pc/README.md "$outDir\JumpMaster\START-HERE.txt" -Force}
& "$outDir\JumpMaster\runtime\python.exe" -I -B pc/precompile.py
if($LASTEXITCODE){throw 'Worker precompilation failed'}
python pc/installer.py "$outDir"
if($LASTEXITCODE){throw 'Could not generate installer'}
& .tools\wix\candle.exe -nologo -arch x64 -out .tools\pc.wixobj .tools\pc.wxs
if($LASTEXITCODE){throw 'Candle failed'}
# This package is intentionally per-user. ICE91 covers copies for other users.
& .tools\wix\light.exe -nologo -sice:ICE91 -ext WixUIExtension -spdb -out "$outDir\JumpMaster-Setup-x64.msi" .tools\pc.wixobj
if($LASTEXITCODE){throw 'Light failed'}
Add-Type -AssemblyName System.IO.Compression.FileSystem
$zip="$outDir\JumpMaster-Portable-x64.zip"
if(Test-Path -LiteralPath $zip){Remove-Item -LiteralPath $zip}
[IO.Compression.ZipFile]::CreateFromDirectory("$outDir\JumpMaster",$zip,'Optimal',$true)
Get-FileHash "$outDir\*.msi","$outDir\*.zip" | ForEach-Object {"$($_.Hash.ToLower())  $(Split-Path $_.Path -Leaf)"} | Set-Content "$outDir\SHA256SUMS.txt" -Encoding ascii
Get-Content "$outDir\SHA256SUMS.txt"

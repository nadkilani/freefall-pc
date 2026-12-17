$ErrorActionPreference="Stop"
Set-Location (Join-Path $PSScriptRoot "..")
if(!(Test-Path .tools/wix.zip)) {
    Invoke-WebRequest https://github.com/wixtoolset/wix3/releases/download/wix3141rtm/wix314-binaries.zip -OutFile .tools/wix.zip
}
if((Get-FileHash .tools/wix.zip).Hash -ne '6AC824E1642D6F7277D0ED7EA09411A508F6116BA6FAE0AA5F2C7DAA2FF43D31'){ throw "Wrong WiX archive" }
if(!(Test-Path .tools/wix/candle.exe)){Expand-Archive .tools/wix.zip .tools/wix}
if(Test-Path pc/README.md){Copy-Item pc/README.md dist/FreefallPC/START-HERE.txt -Force}
python pc/installer.py
if($LASTEXITCODE){throw 'Could not generate installer'}
& .tools\wix\candle.exe -nologo -arch x64 -out .tools\pc.wixobj .tools\pc.wxs
if($LASTEXITCODE){throw 'Candle failed'}
# This package is intentionally per-user. ICE91 covers copies for other users.
& .tools\wix\light.exe -nologo -sice:ICE91 -ext WixUIExtension -spdb -out dist\FreefallPC-Setup-x64.msi .tools\pc.wixobj
if($LASTEXITCODE){throw 'Light failed'}
Add-Type -AssemblyName System.IO.Compression.FileSystem
$zip="$PWD\dist\FreefallPC-Portable-x64.zip"
if(Test-Path -LiteralPath $zip){Remove-Item -LiteralPath $zip}
[IO.Compression.ZipFile]::CreateFromDirectory("$PWD\dist\FreefallPC",$zip,'Optimal',$true)
Get-FileHash dist/*.msi,dist/*.zip | ForEach-Object {"$($_.Hash.ToLower())  $(Split-Path $_.Path -Leaf)"} | Set-Content dist/SHA256SUMS.txt -Encoding ascii
Get-Content dist/SHA256SUMS.txt

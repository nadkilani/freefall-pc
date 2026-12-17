param([string]$BuildName="FreefallPC",[switch]$GestureTest)
$ErrorActionPreference="Stop"
Set-Location (Join-Path $PSScriptRoot "..")
$fx="C:\Windows\Microsoft.NET\Framework64\v4.0.30319"
$wpf="$fx\WPF"
$stage="$PWD\dist\$BuildName"
# The worker: bridge.py and its package beside it (pc/ARCHITECTURE.md).
Copy-Item pc/bridge.py "$stage\runtime" -Force
if (Test-Path -LiteralPath "$stage\runtime\freefall_pc") { Remove-Item -Recurse -Force -LiteralPath "$stage\runtime\freefall_pc" }
Copy-Item pc/freefall_pc "$stage\runtime\freefall_pc" -Recurse -Force
Get-ChildItem "$stage\runtime\freefall_pc" -Recurse -Directory -Filter __pycache__ | Remove-Item -Recurse -Force
python pc/bind.py pc/Main.xaml .tools/Bind.cs
if($LASTEXITCODE){throw "Could not generate bindings"}
# File properties and the MSI share the release number in pc/VERSION (refs #54).
$version=(Get-Content pc/VERSION -Raw).Trim()
if($version -notmatch '^\d+\.\d+\.\d+$'){throw 'Expected major.minor.patch in pc/VERSION'}
Set-Content .tools/Version.cs @"
[assembly: System.Reflection.AssemblyTitle("Freefall PC")]
[assembly: System.Reflection.AssemblyProduct("Freefall PC")]
[assembly: System.Reflection.AssemblyVersion("$version.0")]
[assembly: System.Reflection.AssemblyFileVersion("$version.0")]
[assembly: System.Reflection.AssemblyInformationalVersion("$version")]
"@
Add-Type -AssemblyName System.Drawing
$img=[Drawing.Bitmap]::new(64,64)
$g=[Drawing.Graphics]::FromImage($img)
$g.SmoothingMode="AntiAlias"
$g.Clear([Drawing.Color]::FromArgb(17,18,16))
$fill=[Drawing.SolidBrush]::new([Drawing.Color]::FromArgb(236,237,232))
foreach ($coords in @('7 11 57 11 49 23 15 23','18 28 46 28 38 40 26 40','27 45 37 45 32 54')){
    $a=$coords.Split(' ')
    $points=for($i=0;$i -lt $a.Count;$i+=2){ [Drawing.Point]::new([int]$a[$i],[int]$a[$i+1]) }
    $g.FillPolygon($fill,[Drawing.Point[]]$points)
}
$ico=[Drawing.Icon]::FromHandle($img.GetHicon())
$file=[IO.File]::Create("$PWD\.tools\app.ico")
$ico.Save($file);$file.Close();$ico.Dispose();$g.Dispose();$img.Dispose()
# Every .cs under pc except the compile-check project. -GestureTest builds the
# fixture-only foreground gesture opt-in (issue 10); normal builds define STANDARD.
$sources=@(Get-ChildItem pc -Recurse -Filter *.cs | Where-Object { $_.FullName -notlike "*\pc\check\*" } | ForEach-Object { $_.FullName })
$flags=if($GestureTest){"/define:GESTURE_TEST"}else{"/define:STANDARD"}
& "$fx\csc.exe" $flags /nologo /target:winexe /optimize+ /platform:x64 /codepage:65001 /win32icon:.tools\app.ico /resource:pc\Main.xaml,Main.xaml "/out:$stage\FreefallPC.exe" /r:System.Xaml.dll /r:System.Security.dll /r:System.Web.Extensions.dll /r:System.Windows.Forms.dll /r:System.Drawing.dll "/r:$wpf\PresentationCore.dll" "/r:$wpf\PresentationFramework.dll" "/r:$wpf\WindowsBase.dll" "/r:$wpf\System.Speech.dll" "/r:$wpf\UIAutomationTypes.dll" "/r:$wpf\UIAutomationProvider.dll" "/r:$wpf\UIAutomationClient.dll" @sources .tools\Bind.cs .tools\Version.cs
if($LASTEXITCODE){throw "Desktop build failed"}

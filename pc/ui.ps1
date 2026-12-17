param([string]$BuildName="JumpMaster",[switch]$GestureTest)
$ErrorActionPreference="Stop"
Set-Location (Join-Path $PSScriptRoot "..")
$fx="C:\Windows\Microsoft.NET\Framework64\v4.0.30319"
$wpf="$fx\WPF"
$stage="$PWD\dist\$BuildName"
Copy-Item pc/bridge.py "$stage\runtime" -Force
[xml]$doc=Get-Content -Raw pc/Main.xaml
$fields="";$bindings=""
foreach ($node in $doc.SelectNodes('//*[@Name]')) {
    $id=$node.GetAttribute("Name")
    $type="System.Windows.Controls."+$node.LocalName
    if($node.LocalName -eq "Ellipse") {$type="System.Windows.Shapes.Ellipse"}
    $fields+="$type $id; "
    $bindings+="$id=($type)win.FindName(""$id""); "
}
$version=(Get-Content pc/VERSION -Raw).Trim()
if($version -notmatch '^\d+\.\d+\.\d+$'){throw 'Expected major.minor.patch in pc/VERSION'}
Set-Content .tools/Bind.cs @"
[assembly: System.Reflection.AssemblyTitle("Jump Master")]
[assembly: System.Reflection.AssemblyProduct("Jump Master")]
[assembly: System.Reflection.AssemblyVersion("$version.0")]
[assembly: System.Reflection.AssemblyFileVersion("$version.0")]
[assembly: System.Reflection.AssemblyInformationalVersion("$version")]
partial class Desktop { $fields void Bind(){ $bindings } }
"@
Add-Type -AssemblyName System.Drawing
$img=[Drawing.Bitmap]::new(64,64)
$g=[Drawing.Graphics]::FromImage($img)
$g.SmoothingMode="AntiAlias"
$g.Clear([Drawing.Color]::FromArgb(18,26,34))
$fill=[Drawing.SolidBrush]::new([Drawing.Color]::FromArgb(117,235,212))
foreach ($coords in @('7 11 57 11 49 23 15 23','18 28 46 28 38 40 26 40','27 45 37 45 32 54')){
    $a=$coords.Split(' ')
    $points=for($i=0;$i -lt $a.Count;$i+=2){ [Drawing.Point]::new([int]$a[$i],[int]$a[$i+1]) }
    $g.FillPolygon($fill,[Drawing.Point[]]$points)
}
$ico=[Drawing.Icon]::FromHandle($img.GetHicon())
$file=[IO.File]::Create("$PWD\.tools\app.ico")
$ico.Save($file);$file.Close();$ico.Dispose();$g.Dispose();$img.Dispose()
& "$fx\csc.exe" /nologo /target:winexe /optimize+ /platform:x64 /codepage:65001 /win32icon:.tools\app.ico /resource:pc\Practice.xaml,Practice.xaml "/out:$stage\JumpMasterPractice.exe" /r:System.Xaml.dll "/r:$wpf\PresentationCore.dll" "/r:$wpf\PresentationFramework.dll" "/r:$wpf\WindowsBase.dll" pc\Practice.cs
if($LASTEXITCODE){throw "Practice build failed"}
$flags=if($GestureTest){"/define:GESTURE_TEST"}else{"/define:STANDARD"}
& "$fx\csc.exe" $flags /nologo /target:winexe /optimize+ /platform:x64 /codepage:65001 /win32icon:.tools\app.ico /resource:pc\Main.xaml,Main.xaml "/out:$stage\JumpMaster.exe" /r:System.Xaml.dll /r:System.Security.dll /r:System.Web.Extensions.dll /r:System.Windows.Forms.dll /r:System.Drawing.dll "/r:$wpf\PresentationCore.dll" "/r:$wpf\PresentationFramework.dll" "/r:$wpf\WindowsBase.dll" "/r:$wpf\System.Speech.dll" "/r:$wpf\UIAutomationClient.dll" "/r:$wpf\UIAutomationTypes.dll" pc\App.cs pc\Native.cs pc\Companion.cs pc\Session.cs pc\SessionTest.cs pc\HandsFree.cs pc\Playback.cs pc\Preparation.cs .tools\Bind.cs
if($LASTEXITCODE){throw "Desktop build failed"}

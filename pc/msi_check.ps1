# Installs the built MSI for this account, upgrades it with a copy that differs only in
# its version, uninstalls, and checks each step (issue 35). Runs on the CI runner after
# pc/package.ps1. It reads dist\ and writes only under .tools\msi-check: what ships is
# unchanged. Not a clean Windows 11 machine: see the manual checklist in pc/RELEASING.md.
$ErrorActionPreference='Stop'
Set-Location (Join-Path $PSScriptRoot "..")
$msi="$PWD\dist\JumpMaster-Setup-x64.msi"
$work="$PWD\.tools\msi-check"
if(Test-Path -LiteralPath $work){Remove-Item -LiteralPath $work -Recurse -Force}
New-Item -ItemType Directory -Path $work | Out-Null
$app=Join-Path $env:LOCALAPPDATA 'Jump Master'
$menu=Join-Path ([Environment]::GetFolderPath('Programs')) 'Jump Master.lnk'
$login=Join-Path ([Environment]::GetFolderPath('Startup')) 'Jump Master.lnk'
$settings=Join-Path $env:LOCALAPPDATA 'FreefallPC\settings.dat'   # kept: the settings folder keeps its old name (pc/App.cs)
$upgradeCode='{C2145F4B-62B7-4632-A697-0EDE65F0ECE5}'   # pc/installer.py
$installer=New-Object -ComObject WindowsInstaller.Installer
function Msi([string]$arguments,[string]$name){
    $p=Start-Process msiexec.exe -ArgumentList "$arguments /qn /L*v ""$work\$name.log""" -WindowStyle Hidden -Wait -PassThru
    if(@(0,3010) -notcontains $p.ExitCode){throw "msiexec $name failed ($($p.ExitCode)); see $work\$name.log"}
}
# COM properties with arguments, read the same way in Windows PowerShell and pwsh. The comma
# keeps a returned COM list whole: without it PowerShell unrolls the list on return, and the
# caller gets a bare string when one product is installed and nothing when none is.
function ComGet($object,[string]$name,[object[]]$arguments){
    return ,($object.GetType().InvokeMember($name,[Reflection.BindingFlags]::GetProperty,$null,$object,$arguments))
}
function Installed{
    $list=ComGet $installer 'RelatedProducts' @($upgradeCode)
    $count=ComGet $list 'Count' @()
    return @(for($i=0;$i -lt $count;$i++){ ComGet $list 'Item' @($i) })
}
if(Test-Path -LiteralPath $app){throw "$app exists before the install"}
$madeSettings=!(Test-Path -LiteralPath $settings)

# 1. Install
Msi "/i ""$msi""" 'install'
foreach($f in 'JumpMaster.exe','freefall-windows.exe','runtime\python.exe','runtime\bridge.py','runtime\freefall_pc\features\updates.py'){
    if(!(Test-Path -LiteralPath "$app\$f")){throw "The install did not put $f in place"}
}
if(!(Test-Path -LiteralPath $menu)){throw 'The install made no Start menu shortcut'}
if(@(Installed).Count -ne 1){throw 'The install did not register one product'}
$first=@(Installed)[0]
# What the app writes on its own: settings and the sign-in shortcut.
if($madeSettings){
    New-Item -ItemType Directory -Force -Path (Split-Path $settings) | Out-Null
    [IO.File]::WriteAllBytes($settings,[byte[]](70,70,1,2,3))
}
$settingsHash=(Get-FileHash -LiteralPath $settings).Hash
Copy-Item -LiteralPath $menu -Destination $login -Force

# 2. Upgrade: the same package with a higher version, built beside it, never shipped.
$wxs=Get-Content -LiteralPath .tools\pc.wxs -Raw
$current=[regex]::Match($wxs,'<Product [^>]*Version="(\d+)\.(\d+)\.(\d+)"')
if(!$current.Success){throw 'No product version in .tools\pc.wxs'}
$next="$($current.Groups[1].Value).$($current.Groups[2].Value).$([int]$current.Groups[3].Value+1)"
$old="$($current.Groups[1].Value).$($current.Groups[2].Value).$($current.Groups[3].Value)"
Set-Content -LiteralPath "$work\next.wxs" -Encoding utf8 -Value ([regex]::Replace($wxs,'(<Product [^>]*Version=")'+[regex]::Escape($old)+'"','${1}'+$next+'"'))
& .tools\wix\candle.exe -nologo -arch x64 -out "$work\next.wixobj" "$work\next.wxs"
if($LASTEXITCODE){throw 'Candle failed for the upgrade package'}
& .tools\wix\light.exe -nologo -sice:ICE91 -ext WixUIExtension -spdb -out "$work\next.msi" "$work\next.wixobj"
if($LASTEXITCODE){throw 'Light failed for the upgrade package'}
Msi "/i ""$work\next.msi""" 'upgrade'
$now=@(Installed)
if($now.Count -ne 1 -or $now[0] -eq $first){throw 'The upgrade did not replace the installed product'}
if((ComGet $installer 'ProductInfo' @($now[0],'VersionString')) -ne $next){throw "The upgrade did not install $next"}
if(!(Test-Path -LiteralPath "$app\JumpMaster.exe")){throw 'The upgrade removed JumpMaster.exe'}
if((Get-FileHash -LiteralPath $settings).Hash -ne $settingsHash){throw 'The upgrade changed the settings'}

# 3. Uninstall
Msi "/x ""$work\next.msi""" 'uninstall'
if(@(Installed).Count -ne 0){throw 'The uninstall left the product registered'}
if(Test-Path -LiteralPath "$app\JumpMaster.exe"){throw 'The uninstall left JumpMaster.exe'}
if(Test-Path -LiteralPath $menu){throw 'The uninstall left the Start menu shortcut'}
if(Test-Path -LiteralPath $login){throw 'The uninstall left the sign-in shortcut'}
if($madeSettings){Remove-Item -LiteralPath $settings -Force}
Write-Host "MSI install, upgrade to $next and uninstall passed"

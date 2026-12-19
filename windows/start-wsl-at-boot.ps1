# Starts a WSL distribution when Windows boots, before anyone signs in, and keeps it running. Looks again
# every 30 minutes. No window and no stored password. Run once, in PowerShell as administrator:
#     powershell -ExecutionPolicy Bypass -File start-wsl-at-boot.ps1 [-Distro Ubuntu] [-WhatIf]
# Undo: Unregister-ScheduledTask -TaskName 'Start WSL at boot (Ubuntu)'
[CmdletBinding(SupportsShouldProcess)]
param([string]$Distro = 'Ubuntu')
$ErrorActionPreference = 'Stop'

$system = "$env:SystemRoot\System32"
$action = New-ScheduledTaskAction -Execute "$system\conhost.exe" `
    -Argument "--headless $system\wsl.exe -d $Distro --exec sleep infinity"
$boot = New-ScheduledTaskTrigger -AtStartup
$boot.Delay = 'PT30S'
$again = New-ScheduledTaskTrigger -Once -At (Get-Date) -RepetitionInterval (New-TimeSpan -Minutes 30)
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit ([TimeSpan]::Zero)
# S4U: as this user, also when not signed in, without storing the password
$user = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType S4U
$task = New-ScheduledTask -Action $action -Trigger $boot, $again -Settings $settings -Principal $user `
    -Description 'Starts WSL at boot, before sign-in, and keeps it running.'

$name = "Start WSL at boot ($Distro)"
if ($PSCmdlet.ShouldProcess($name, 'Register scheduled task')) {
    Register-ScheduledTask -TaskName $name -InputObject $task -Force | Out-Null
    Write-Output "registered: $name"
}

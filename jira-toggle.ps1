param(
    [Parameter(Position = 0)][ValidateSet('on', 'off', 'status', 'attach-on', 'attach-off')][string]$Action = 'status',
    [switch]$FromNow,
    [string]$Site = ''
)
# Bat/tat day ticket len Jira cho MOI site (khoi jira = main + moi site trong jira_sites). -Site <ten>: chi doi mot site (main = site chinh).
# -FromNow: dat lai moc start = bay gio (rieng tung site duoc bat) de khong day don ticket tao luc tat.
[Console]::OutputEncoding = [Text.Encoding]::UTF8
# attach-on / attach-off: bat/tat dinh kem tep vao task (khoa attach_files)
$args2 = if ($Action -like 'attach-*') { @('attach', $Action.Substring(7)) } else { @($Action) }
if ($FromNow -and $Action -eq 'on') { $args2 += '--from-now' }
if ($Site) { $args2 += @('--site', $Site) }
wsl -d Ubuntu-24.04 -- python3 /mnt/d/zalo-logger/hermes-ticket/scripts/jira_toggle.py @args2

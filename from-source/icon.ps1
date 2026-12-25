# The icon beside the clock when the program is run from this folder: open its page, or quit.
#   icon.ps1 -Data <data folder>
# harness_window.py starts it, with no window. It goes when the background host has ended. It asks
# the host for nothing itself: both entries of its menu start what this folder already has.
param([Parameter(Mandatory)][string]$Data)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot
$product = Get-Content -LiteralPath "$root\app\product.json" -Raw -Encoding UTF8 | ConvertFrom-Json

# One icon is enough. The installed program, when it is open, has its own.
$other = $null
if ([Threading.Mutex]::TryOpenExisting("Local\$($product.id).only", [ref]$other)) { $other.Dispose(); exit 0 }
$first = $false
$only = New-Object Threading.Mutex $true, "Local\$($product.id).from-source-icon", ([ref]$first)
if (-not $first) { exit 0 }

function Test-HostWorks {
    try {
        $told = Get-Content -LiteralPath "$Data\host\host.json" -Raw -Encoding UTF8 | ConvertFrom-Json
        return (Get-Process -Id $told.pid).ProcessName -like 'python*'
    } catch { return $false }
}
function Open-Page {
    Start-Process "$root\.venv\Scripts\pythonw.exe" -ArgumentList '-B', 'from-source\harness_window.py', 'open' -WorkingDirectory $root
}

Add-Type -AssemblyName System.Windows.Forms, System.Drawing
$icon = New-Object Windows.Forms.NotifyIcon
$icon.Icon = New-Object Drawing.Icon "$root\app\windows\icons\app.ico", ([Windows.Forms.SystemInformation]::SmallIconSize)
$icon.Text = $product.name
$menu = New-Object Windows.Forms.ContextMenuStrip
$open = $menu.Items.Add('Open')
$open.Font = New-Object Drawing.Font $open.Font, ([Drawing.FontStyle]::Bold)
$open.add_Click({ Open-Page })
$menu.Items.Add('Quit...').add_Click({
    $yes = [Windows.Forms.MessageBox]::Show('Quit the program? A working run is saved and stopped, with its computer.', $product.name, 'YesNo', 'Question', 'Button2')
    if ($yes -eq 'Yes') { Start-Process "$root\from-source\stop-for-gaming.cmd" -WorkingDirectory $root }
})
$icon.ContextMenuStrip = $menu
$icon.add_MouseClick({ if ($_.Button -eq 'Left') { Open-Page } })

# (a host that starts anew after setup is away for a moment: only the second look in a row counts)
$script:missed = 0
$look = New-Object Windows.Forms.Timer
$look.Interval = 5000
$look.add_Tick({
    if (Test-HostWorks) { $script:missed = 0 } else { $script:missed++ }
    if ($script:missed -ge 2) { [Windows.Forms.Application]::Exit() }
})
try {
    $icon.Visible = $true
    $look.Start()
    [Windows.Forms.Application]::Run()
} finally {
    $icon.Visible = $false
    $icon.Dispose()
    $only.ReleaseMutex()
}

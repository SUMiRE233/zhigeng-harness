param([string]$Workspace = "demo-work", [int]$Port = 8765, [ValidateSet("stub", "gateway")][string]$Adapter = "stub", [switch]$AllowReal)
$entry = Join-Path $PSScriptRoot "evaluation/app/web.py"
$arguments = @("-B", "-X", "utf8", $entry, "--workspace", $Workspace, "--port", $Port, "--adapter", $Adapter, "--projects", "A", "B", "--demo")
if ($AllowReal) { $arguments += "--allow-real" }
& python @arguments
exit $LASTEXITCODE

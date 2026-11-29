param([string]$Workspace = "default", [ValidateSet("stub", "gateway")][string]$Adapter = "stub", [switch]$AllowReal)
$entry = Join-Path $PSScriptRoot "evaluation/app/workbench.py"
$arguments = @("-B", "-X", "utf8", $entry, "--workspace", $Workspace, "--adapter", $Adapter)
if ($AllowReal) { $arguments += "--allow-real" }
& python @arguments
exit $LASTEXITCODE

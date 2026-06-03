# Run PowerShell as Administrator.
# This allows the dev ports only on the Tailscale interface alias.

$InterfaceAlias = "Tailscale"
$Ports = @(5050, 5173, 4173)

foreach ($Port in $Ports) {
  $Name = "Dev Starter Tailscale TCP $Port"
  if (!(Get-NetFirewallRule -DisplayName $Name -ErrorAction SilentlyContinue)) {
    New-NetFirewallRule `
      -DisplayName $Name `
      -Direction Inbound `
      -Action Allow `
      -Protocol TCP `
      -LocalPort $Port `
      -InterfaceAlias $InterfaceAlias
  }
}

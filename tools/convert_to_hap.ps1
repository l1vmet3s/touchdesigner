<#
.SYNOPSIS
  Convierte a HAP todos los vídeos, GIF e imágenes de una carpeta (clipmixer, mediaGEN…).
  Versión de línea de comandos; con interfaz: hap_app.bat.

.DESCRIPTION
  HAP guarda cada frame como textura comprimida (sin GOP): los saltos de cue
  cuestan ~1 ms en vez de 100-300 ms en H.264, y GIF / imágenes abren en segundo
  plano en vez de bloquear TouchDesigner. Ocupa ~15-20x más en disco que H.264.

  Sin -Source abre un selector de carpeta. La salida va a <Source>\HAP salvo
  que se indique -Dest. Los archivos ya convertidos se saltan.
  -Format auto: hap, o hap_alpha para GIF/PNG/TGA/TIFF/WebP (transparencia).
  -MaxSize: lado mayor máximo en px (0 = sin límite); nunca amplía.

.EXAMPLE
  .\convert_to_hap.ps1
  .\convert_to_hap.ps1 -Source "D:\Clips" -Format hap_q -MaxSize 1920
#>
param(
	[string]$Source,
	[string]$Dest,
	[ValidateSet('auto', 'hap', 'hap_alpha', 'hap_q')]
	[string]$Format = 'auto',
	[int]$MaxSize = 0,
	[switch]$KeepAudio,
	[switch]$Overwrite
)

$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'hap_lib.ps1')

$ffmpeg = Find-HapFfmpeg
if (-not $ffmpeg) {
	Write-Host 'No encuentro ffmpeg. Instálalo con: winget install Gyan.FFmpeg' -ForegroundColor Red
	exit 1
}

# --- Carpeta de origen -----------------------------------------------------------
if (-not $Source) {
	Add-Type -AssemblyName System.Windows.Forms
	$dlg = New-Object System.Windows.Forms.FolderBrowserDialog
	$dlg.Description = 'Carpeta con los vídeos, GIF o imágenes a convertir a HAP'
	if ($dlg.ShowDialog() -ne 'OK') { Write-Host 'Cancelado.'; exit 0 }
	$Source = $dlg.SelectedPath
}
if (-not (Test-Path -LiteralPath $Source -PathType Container)) {
	Write-Host "No existe la carpeta: $Source" -ForegroundColor Red
	exit 1
}
if (-not $Dest) { $Dest = Join-Path $Source 'HAP' }
try {
	New-Item -ItemType Directory -Force -Path $Dest | Out-Null
} catch {
	Write-Host "No puedo escribir en $Dest. Elige otro destino con -Dest." -ForegroundColor Red
	exit 1
}

$files = @(Get-HapSourceFiles $Source)
if (-not $files) { Write-Host "No hay vídeos, GIF ni imágenes en $Source"; exit 0 }
$names = Get-HapOutNames $files

Write-Host "Origen:  $Source"
Write-Host "Destino: $Dest"
$limit = if ($MaxSize -gt 0) { "lado mayor <= $MaxSize px" } else { 'sin límite' }
Write-Host "Formato: $Format   Resolución: $limit   ($($files.Count) archivos)`n"

$ok = 0; $skip = 0; $fail = @()
$i = 0
foreach ($f in $files) {
	$i++
	$out = Join-Path $Dest $names[$f.FullName]
	if ((Test-Path -LiteralPath $out) -and -not $Overwrite) {
		Write-Host "[$i/$($files.Count)] ya existe, salto: $($f.Name)" -ForegroundColor DarkGray
		$skip++
		continue
	}
	Write-Host "[$i/$($files.Count)] $($f.Name) ..." -NoNewline
	$sw = [Diagnostics.Stopwatch]::StartNew()
	$ffargs = Get-HapArgs $f.FullName $out $Format $MaxSize ([bool]$KeepAudio)
	& $ffmpeg @ffargs
	if ($LASTEXITCODE -eq 0) {
		$mb = [math]::Round((Get-Item -LiteralPath $out).Length / 1MB, 1)
		Write-Host " OK ($mb MB, $([math]::Round($sw.Elapsed.TotalSeconds,1)) s)" -ForegroundColor Green
		$ok++
	} else {
		Write-Host ' FALLO' -ForegroundColor Red
		if (Test-Path -LiteralPath $out) { Remove-Item -LiteralPath $out }
		$fail += $f.Name
	}
}

Write-Host "`nConvertidos: $ok   Saltados: $skip   Fallos: $($fail.Count)"
if ($fail) { $fail | ForEach-Object { Write-Host "  - $_" -ForegroundColor Red } }
Write-Host "En clipmixer (Video Folder) o mediaGEN (Folder), apunta a: $Dest"

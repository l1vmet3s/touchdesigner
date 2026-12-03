<#
  hap_lib.ps1 — lógica común de la conversión a HAP (la usan convert_to_hap.ps1 y hap_app.ps1).
  Se carga con:  . (Join-Path $PSScriptRoot 'hap_lib.ps1')

  HAP guarda cada frame como textura comprimida: abre en segundo plano y se decodifica en GPU.
  GIF e imágenes se convierten también (TouchDesigner los decodifica en el hilo principal al
  abrirlos: 30-140 ms de tirón con GIF de 10-20 MB). Imagen fija = .mov de 1 frame.
#>

$HapVideoExt = @('.mp4', '.mov', '.m4v', '.avi', '.mkv', '.webm', '.wmv', '.mpg', '.mpeg', '.mxf')
$HapGifExt = @('.gif')
$HapImageExt = @('.png', '.jpg', '.jpeg', '.bmp', '.tga', '.tif', '.tiff', '.webp')
# Formatos que pueden traer transparencia: con Format = auto van a hap_alpha.
$HapAlphaExt = @('.gif', '.png', '.tga', '.tif', '.tiff', '.webp')
$HapAllExt = $HapVideoExt + $HapGifExt + $HapImageExt

function Find-HapFfmpeg {
	# ffmpeg del PATH o de la instalación de winget. Devuelve la ruta o $null.
	$f = (Get-Command ffmpeg -ErrorAction SilentlyContinue).Source
	if (-not $f) {
		$f = Get-ChildItem "$env:LOCALAPPDATA\Microsoft\WinGet\Packages" -Recurse -Filter ffmpeg.exe -ErrorAction SilentlyContinue |
			Select-Object -First 1 -ExpandProperty FullName
	}
	return $f
}

function Find-HapFfprobe([string]$Ffmpeg) {
	if (-not $Ffmpeg) { return $null }
	$p = Join-Path (Split-Path $Ffmpeg -Parent) 'ffprobe.exe'
	if (Test-Path -LiteralPath $p) { return $p }
	$c = (Get-Command ffprobe -ErrorAction SilentlyContinue).Source
	return $c
}

function Get-HapKind([string]$Ext) {
	$e = $Ext.ToLower()
	if ($HapGifExt -contains $e) { return 'gif' }
	if ($HapImageExt -contains $e) { return 'image' }
	return 'video'
}

function Get-HapSourceFiles([string]$Source) {
	Get-ChildItem -LiteralPath $Source -File | Where-Object { $HapAllExt -contains $_.Extension.ToLower() } |
		Sort-Object Name
}

function Get-HapOutNames($Files) {
	# Nombre de salida por archivo: "a.gif" y "a.png" no pueden ir los dos a "a.mov".
	$count = @{}
	foreach ($f in $Files) { $k = $f.BaseName.ToLower(); $count[$k] = 1 + [int]$count[$k] }
	$names = @{}
	foreach ($f in $Files) {
		$n = $f.BaseName
		if ($count[$n.ToLower()] -gt 1) { $n = $n + '_' + $f.Extension.ToLower().TrimStart('.') }
		$names[$f.FullName] = $n + '.mov'
	}
	return $names
}

function Get-HapFormat([string]$Ext, [string]$Format) {
	# auto = hap (vídeo, JPG, BMP) o hap_alpha (formatos que pueden traer transparencia)
	if ($Format -and $Format -ne 'auto') { return $Format }
	if ($HapAlphaExt -contains $Ext.ToLower()) { return 'hap_alpha' }
	return 'hap'
}

function Get-HapScaleFilter([int]$MaxSize) {
	# HAP exige ancho y alto múltiplos de 4 (mínimo 4). MaxSize > 0: el lado mayor como mucho
	# MaxSize px, manteniendo la proporción y sin ampliar nunca. Las comas van escapadas (\,)
	# porque separan filtros en la sintaxis de ffmpeg.
	if ($MaxSize -le 0) {
		return 'scale=max(4\,trunc(iw/4)*4):max(4\,trunc(ih/4)*4)'
	}
	$k = "min(1\,$MaxSize/max(iw\,ih))"
	return "scale=max(4\,trunc(iw*$k/4)*4):max(4\,trunc(ih*$k/4)*4)"
}

function Get-HapOutSize([int]$W, [int]$H, [int]$MaxSize) {
	# Misma cuenta que Get-HapScaleFilter, para enseñarla antes de convertir.
	if ($W -le 0 -or $H -le 0) { return @(0, 0) }
	$k = 1.0
	if ($MaxSize -gt 0) { $k = [math]::Min(1.0, $MaxSize / [double][math]::Max($W, $H)) }
	$ow = [math]::Max(4, [math]::Floor($W * $k / 4) * 4)
	$oh = [math]::Max(4, [math]::Floor($H * $k / 4) * 4)
	return @([int]$ow, [int]$oh)
}

function Get-HapArgs([string]$InFile, [string]$OutFile, [string]$Format, [int]$MaxSize, [bool]$KeepAudio) {
	$ext = [IO.Path]::GetExtension($InFile).ToLower()
	$a = @('-hide_banner', '-v', 'error', '-y', '-i', $InFile, '-vf', (Get-HapScaleFilter $MaxSize))
	if ($HapImageExt -contains $ext) { $a += @('-frames:v', '1') }          # imagen fija = 1 frame
	$a += @('-c:v', 'hap', '-format', (Get-HapFormat $ext $Format), '-chunks', '4')
	if ($KeepAudio -and (Get-HapKind $ext) -eq 'video') { $a += @('-c:a', 'pcm_s16le') } else { $a += @('-an') }
	$a += @($OutFile)
	return $a
}

function Get-HapProbe([string]$Ffprobe, [string]$File) {
	# Ancho, alto y duración (s) del primer stream de vídeo. Sin ffprobe o si falla: ceros.
	$r = @{ w = 0; h = 0; dur = 0.0 }
	if (-not $Ffprobe) { return $r }
	try {
		$out = & $Ffprobe -v error -select_streams v:0 -show_entries stream=width,height:format=duration -of csv=p=0:s=x -- $File 2>$null
		foreach ($line in @($out)) {
			if ($line -match '^(\d+)x(\d+)$') { $r.w = [int]$Matches[1]; $r.h = [int]$Matches[2] }
			elseif ($line -match '^[\d.]+$') { $r.dur = [double]::Parse($line, [Globalization.CultureInfo]::InvariantCulture) }
		}
	} catch { }
	return $r
}

function Quote-HapArg([string]$A) {
	# Para ProcessStartInfo.Arguments (una sola cadena): comillas si hace falta.
	if ($A -eq '') { return '""' }
	if ($A -notmatch '[\s"]') { return $A }
	return '"' + ($A -replace '(\\*)"', '$1$1\"' -replace '(\\+)$', '$1$1') + '"'
}

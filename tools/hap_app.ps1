<#
.SYNOPSIS
  Interfaz web local para convertir carpetas a HAP (se abre con hap_app.bat).

.DESCRIPTION
  Servidor HTTP mínimo (System.Net.HttpListener) solo en localhost + la página hap_app.html.
  Sin instalar nada: PowerShell 5.1 y el ffmpeg de winget (el mismo que convert_to_hap.ps1).
  La lógica de conversión es la de hap_lib.ps1 (compartida con la línea de comandos).

  Seguridad: escucha solo en localhost, comprueba la cabecera Host (contra DNS rebinding) y
  cada llamada a /api exige el token aleatorio que lleva la página (otra web abierta en el
  navegador no puede lanzar conversiones ni abrir carpetas).

  Se ejecuta en STA (-STA en el .bat) para poder abrir el selector de carpetas de Windows.
#>
param(
	[int]$Port = 8765,
	[switch]$NoBrowser
)

$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'hap_lib.ps1')
Add-Type -AssemblyName System.Windows.Forms

$ffmpeg = Find-HapFfmpeg
$ffprobe = Find-HapFfprobe $ffmpeg
$token = [guid]::NewGuid().ToString('N')
$htmlPath = Join-Path $PSScriptRoot 'hap_app.html'
$settingsPath = Join-Path $env:LOCALAPPDATA 'td_hap_app.json'
$utf8 = New-Object Text.UTF8Encoding $false

# --- Servidor: primer puerto libre desde $Port ------------------------------------------------
$listener = $null
for ($p = $Port; $p -lt $Port + 20; $p++) {
	$l = New-Object Net.HttpListener
	$l.Prefixes.Add("http://localhost:$p/")
	try { $l.Start(); $listener = $l; $Port = $p; break } catch { $l.Close() }
}
if (-not $listener) { Write-Host "No hay puerto libre entre $Port y $($Port + 19)." -ForegroundColor Red; exit 1 }
$base = "http://localhost:$Port/"
Write-Host "Convertir a HAP: $base"
Write-Host 'Deja esta ventana abierta mientras uses la página. Para salir: botón Cerrar o Ctrl+C.'

# --- Estado de la conversión ------------------------------------------------------------------
$job = @{ running = $false; cancel = $false; items = @(); index = -1; proc = $null; sw = $null; dest = '' }
$quit = $false

function Send-Text($ctx, [int]$code, [string]$body, [string]$type) {
	$bytes = $utf8.GetBytes($body)
	$r = $ctx.Response
	$r.StatusCode = $code
	$r.ContentType = $type
	$r.Headers['Cache-Control'] = 'no-store'
	$r.ContentLength64 = $bytes.Length
	$r.OutputStream.Write($bytes, 0, $bytes.Length)
	$r.OutputStream.Close()
}

function Send-Json($ctx, $obj, [int]$code = 200) {
	Send-Text $ctx $code (ConvertTo-Json $obj -Depth 6 -Compress) 'application/json; charset=utf-8'
}

function Read-Json($ctx) {
	$sr = New-Object IO.StreamReader($ctx.Request.InputStream, $utf8)
	$t = $sr.ReadToEnd()
	$sr.Close()
	if (-not $t) { return New-Object psobject }
	return ConvertFrom-Json $t
}

function Get-Settings {
	if (Test-Path -LiteralPath $settingsPath) {
		try { return ConvertFrom-Json ([IO.File]::ReadAllText($settingsPath, $utf8)) } catch { }
	}
	return New-Object psobject
}

function Save-Settings($obj) {
	try { [IO.File]::WriteAllText($settingsPath, (ConvertTo-Json $obj -Compress), $utf8) } catch { }
}

function Select-Folder([string]$Description, [string]$Start) {
	# Selector de carpetas de Windows por encima del navegador (formulario dueño TopMost).
	$owner = New-Object Windows.Forms.Form
	$owner.TopMost = $true
	$owner.ShowInTaskbar = $false
	$owner.StartPosition = 'CenterScreen'
	$owner.Size = New-Object Drawing.Size(1, 1)
	$owner.Opacity = 0
	$owner.Show()
	$owner.Activate()
	$dlg = New-Object Windows.Forms.FolderBrowserDialog
	$dlg.Description = $Description
	$dlg.ShowNewFolderButton = $true
	if ($Start -and (Test-Path -LiteralPath $Start -PathType Container)) { $dlg.SelectedPath = $Start }
	$res = $dlg.ShowDialog($owner)
	$owner.Close()
	if ($res -eq 'OK') { return $dlg.SelectedPath }
	return ''
}

function Get-Scan([string]$Source, [string]$Dest) {
	$files = @(Get-HapSourceFiles $Source)
	$names = Get-HapOutNames $files
	$list = @()
	foreach ($f in $files) {
		$pr = Get-HapProbe $ffprobe $f.FullName
		$out = $names[$f.FullName]
		$list += @{
			name   = $f.Name
			ext    = $f.Extension.ToLower()
			kind   = Get-HapKind $f.Extension
			mb     = [math]::Round($f.Length / 1MB, 2)
			w      = $pr.w
			h      = $pr.h
			dur    = $pr.dur
			out    = $out
			exists = [bool]($Dest -and (Test-Path -LiteralPath (Join-Path $Dest $out)))
		}
	}
	return $list
}

function Start-Convert($req) {
	if ($job.running) { return 'Ya hay una conversión en marcha.' }
	if (-not $ffmpeg) { return 'No encuentro ffmpeg. Instálalo con: winget install Gyan.FFmpeg' }
	$src = [string]$req.source
	if (-not (Test-Path -LiteralPath $src -PathType Container)) { return "No existe la carpeta de origen: $src" }
	$dest = [string]$req.dest
	if (-not $dest) { $dest = Join-Path $src 'HAP' }
	try { New-Item -ItemType Directory -Force -Path $dest | Out-Null } catch { return "No puedo escribir en $dest" }
	$wanted = @{}
	foreach ($n in @($req.files)) { $wanted[[string]$n] = $true }
	$files = @(Get-HapSourceFiles $src)
	$names = Get-HapOutNames $files
	$items = @()
	foreach ($f in $files) {
		if (-not $wanted.ContainsKey($f.Name)) { continue }
		$out = Join-Path $dest $names[$f.FullName]
		$st = 'pending'
		if ((Test-Path -LiteralPath $out) -and -not [bool]$req.overwrite) { $st = 'skip' }
		$items += @{ name = $f.Name; src = $f.FullName; out = $out; status = $st; pct = 0; mb = 0; secs = 0; msg = ''
			dur = (Get-HapProbe $ffprobe $f.FullName).dur }
	}
	if (-not $items) { return 'No hay archivos seleccionados.' }
	$job.items = $items
	$job.index = -1
	$job.cancel = $false
	$job.dest = $dest
	$job.format = [string]$req.format
	$job.maxSize = [int]$req.maxSize
	$job.keepAudio = [bool]$req.keepAudio
	$job.running = $true
	Save-Settings @{ source = $src; dest = [string]$req.dest; format = $job.format; maxSize = $job.maxSize
		keepAudio = $job.keepAudio; overwrite = [bool]$req.overwrite }
	return ''
}

function Update-Job {
	# Se llama ~6 veces por segundo desde el bucle del servidor: avanza la cola de ffmpeg.
	if (-not $job.running) { return }
	if ($job.proc) {
		$it = $job.items[$job.index]
		if ($job.proc.HasExited) {
			$err = ''
			try { $err = $job.proc.StandardError.ReadToEnd().Trim() } catch { }
			$it.secs = [math]::Round($job.sw.Elapsed.TotalSeconds, 1)
			if ($it.status -eq 'cancel') {
				if (Test-Path -LiteralPath $it.out) { Remove-Item -LiteralPath $it.out -ErrorAction SilentlyContinue }
			} elseif ($job.proc.ExitCode -eq 0 -and (Test-Path -LiteralPath $it.out)) {
				$it.status = 'ok'; $it.pct = 100
				$it.mb = [math]::Round((Get-Item -LiteralPath $it.out).Length / 1MB, 2)
			} else {
				$it.status = 'fail'
				$it.msg = if ($err) { ($err -split "`n")[-1] } else { "ffmpeg salió con código $($job.proc.ExitCode)" }
				if (Test-Path -LiteralPath $it.out) { Remove-Item -LiteralPath $it.out -ErrorAction SilentlyContinue }
			}
			if ($it.progress -and (Test-Path -LiteralPath $it.progress)) { Remove-Item -LiteralPath $it.progress -ErrorAction SilentlyContinue }
			$job.proc.Dispose()
			$job.proc = $null
		} else {
			# Progreso: ffmpeg -progress escribe out_time_us; con la duración da el %.
			if ($it.dur -gt 0 -and (Test-Path -LiteralPath $it.progress)) {
				try {
					$fs = New-Object IO.FileStream($it.progress, 'Open', 'Read', 'ReadWrite')
					$sr = New-Object IO.StreamReader($fs)
					$txt = $sr.ReadToEnd(); $sr.Close()
					$m = [regex]::Matches($txt, 'out_time_us=(\d+)')
					if ($m.Count) { $it.pct = [math]::Min(99, [math]::Round(100 * [double]$m[$m.Count - 1].Groups[1].Value / 1e6 / $it.dur)) }
				} catch { }
			}
			$it.secs = [math]::Round($job.sw.Elapsed.TotalSeconds, 1)
			return
		}
	}
	# Siguiente de la cola
	for ($i = $job.index + 1; $i -lt $job.items.Count; $i++) {
		$it = $job.items[$i]
		if ($it.status -ne 'pending') { continue }
		if ($job.cancel) { $it.status = 'cancel'; continue }
		$job.index = $i
		$it.status = 'running'
		$it.progress = [IO.Path]::Combine([IO.Path]::GetTempPath(), "hap_progress_$($token)_$i.txt")
		$a = @(Get-HapArgs $it.src $it.out $job.format $job.maxSize $job.keepAudio)
		$a = $a[0..($a.Count - 2)] + @('-progress', $it.progress, '-nostats') + @($a[-1])
		$psi = New-Object Diagnostics.ProcessStartInfo
		$psi.FileName = $ffmpeg
		$psi.Arguments = ($a | ForEach-Object { Quote-HapArg $_ }) -join ' '
		$psi.UseShellExecute = $false
		$psi.CreateNoWindow = $true
		$psi.RedirectStandardError = $true
		$job.sw = [Diagnostics.Stopwatch]::StartNew()
		try {
			$job.proc = [Diagnostics.Process]::Start($psi)
		} catch {
			$it.status = 'fail'; $it.msg = "No pude arrancar ffmpeg: $($_.Exception.Message)"
			continue
		}
		return
	}
	$job.running = $false
}

function Stop-Job {
	$job.cancel = $true
	if ($job.proc -and -not $job.proc.HasExited) {
		$job.items[$job.index].status = 'cancel'
		try { $job.proc.Kill() } catch { }
	}
}

function Get-Status {
	$list = @()
	foreach ($it in $job.items) {
		$list += @{ name = $it.name; status = $it.status; pct = $it.pct; mb = $it.mb; secs = $it.secs; msg = $it.msg }
	}
	return @{ running = $job.running; dest = $job.dest; items = $list }
}

function Invoke-Api($ctx, [string]$path) {
	switch ($path) {
		'/api/info' {
			Send-Json $ctx @{ ffmpeg = [bool]$ffmpeg; ffprobe = [bool]$ffprobe; settings = (Get-Settings) }
		}
		'/api/pick' {
			$q = Read-Json $ctx
			$desc = if ($q.kind -eq 'dest') { 'Carpeta de destino (los .mov HAP)' } else { 'Carpeta con vídeos, GIF o imágenes' }
			Send-Json $ctx @{ path = (Select-Folder $desc ([string]$q.start)) }
		}
		'/api/scan' {
			$q = Read-Json $ctx
			$src = [string]$q.source
			if (-not (Test-Path -LiteralPath $src -PathType Container)) { Send-Json $ctx @{ error = "No existe la carpeta: $src" }; return }
			$dest = [string]$q.dest
			if (-not $dest) { $dest = Join-Path $src 'HAP' }
			Send-Json $ctx @{ dest = $dest; files = @(Get-Scan $src $dest) }
		}
		'/api/convert' { Send-Json $ctx @{ error = (Start-Convert (Read-Json $ctx)) } }
		'/api/status' { Send-Json $ctx (Get-Status) }
		'/api/cancel' { Stop-Job; Send-Json $ctx @{ ok = $true } }
		'/api/open' {
			$q = Read-Json $ctx
			$p = [string]$q.path
			if ($p -and (Test-Path -LiteralPath $p -PathType Container)) { Start-Process explorer.exe -ArgumentList ('"' + $p + '"') }
			Send-Json $ctx @{ ok = $true }
		}
		'/api/quit' { Stop-Job; Send-Json $ctx @{ ok = $true }; $script:quit = $true }
		default { Send-Json $ctx @{ error = 'not found' } 404 }
	}
}

function Invoke-Request($ctx) {
	$req = $ctx.Request
	$hostOk = $req.Headers['Host'] -in @("localhost:$Port", "127.0.0.1:$Port")
	if (-not $hostOk) { Send-Text $ctx 403 'forbidden' 'text/plain'; return }
	$path = $req.Url.AbsolutePath
	if ($path -eq '/' -and $req.HttpMethod -eq 'GET') {
		$html = [IO.File]::ReadAllText($htmlPath, $utf8).Replace('__TOKEN__', $token)
		Send-Text $ctx 200 $html 'text/html; charset=utf-8'
		return
	}
	if ($path.StartsWith('/api/')) {
		if ($req.HttpMethod -ne 'POST' -or $req.Headers['X-Token'] -ne $token) { Send-Text $ctx 403 'forbidden' 'text/plain'; return }
		Invoke-Api $ctx $path
		return
	}
	Send-Text $ctx 404 'not found' 'text/plain'
}

# --- Bucle principal ----------------------------------------------------------------------------
if (-not $NoBrowser) { Start-Process $base }
try {
	$pending = $listener.GetContextAsync()
	while ($listener.IsListening -and -not $quit) {
		if ($pending.Wait(150)) {
			$ctx = $pending.Result
			try { Invoke-Request $ctx } catch {
				try { Send-Json $ctx @{ error = $_.Exception.Message } 500 } catch { }
			}
			if (-not $quit) { $pending = $listener.GetContextAsync() }
		}
		Update-Job
	}
} finally {
	Stop-Job
	$listener.Stop()
	$listener.Close()
	Write-Host 'Servidor cerrado.'
}

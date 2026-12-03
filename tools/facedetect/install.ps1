<#
.SYNOPSIS
  Instalador del detector de faceTrackGEN (Windows).

.DESCRIPTION
  Prepara esta carpeta para que el módulo faceTrackGEN pueda lanzar el detector:
    1. Comprueba la GPU NVIDIA y el driver (elige torch con CUDA o CPU).
    2. Instala Python 3.12 con winget si no está.
    3. Crea el entorno .venv (o lo reutiliza si ya funciona).
    4. Instala torch/torchvision, requirements.txt y los modelos YOLO que falten.
    5. Ejecuta check_env.py (GPU, modelos, Spout, NDI, OSC) y guarda install_report.txt.
    6. Guarda la ruta de esta carpeta en la variable de usuario FACETRACK_HOME, que el
       módulo usa si Detector Folder / Image Folder están vacíos.

  Se puede ejecutar las veces que haga falta: lo que ya está bien no se repite.

.PARAMETER Force   Borra y recrea el entorno .venv.
.PARAMETER Cpu     Instala torch sin CUDA aunque haya GPU NVIDIA.
.PARAMETER NoEnv   No toca FACETRACK_HOME (útil para pruebas).
.PARAMETER Yes     No pregunta (acepta instalar Python 3.12 con winget).
#>
param(
	[switch]$Force,
	[switch]$Cpu,
	[switch]$NoEnv,
	[switch]$Yes
)

# 'Continue': en PowerShell 5.1, con 'Stop' cualquier texto en stderr de un programa
# externo (avisos de pip, un traceback esperado) aborta el script. Los fallos se
# comprueban por código de salida.
$ErrorActionPreference = 'Continue'
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch {}
$Here = Split-Path -Parent $MyInvocation.MyCommand.Path
$Venv = Join-Path $Here '.venv'
$VenvPy = Join-Path $Venv 'Scripts\python.exe'
$Log = Join-Path $Here 'install.log'
$Report = Join-Path $Here 'install_report.txt'

function Step($msg) { Write-Host "`n== $msg" -ForegroundColor Cyan; Add-Content -Path $Log -Value "== $msg" -Encoding UTF8 }
function Info($msg) { Write-Host "   $msg"; Add-Content -Path $Log -Value "   $msg" -Encoding UTF8 }
function Fail($msg) {
	Write-Host "`nERROR: $msg" -ForegroundColor Red
	Add-Content -Path $Log -Value "ERROR: $msg" -Encoding UTF8
	Write-Host "Detalles en $Log"
	exit 1
}
function Run-Logged([string]$exe, [string[]]$arguments) {
	# Ejecuta un programa volcando su salida al log; devuelve el código de salida.
	& $exe @arguments *>> $Log
	return $LASTEXITCODE
}

Set-Content -Path $Log -Value "faceTrackGEN install $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')" -Encoding UTF8
Write-Host "faceTrackGEN · instalador del detector" -ForegroundColor White
Info "Carpeta: $Here"

# ---------------------------------------------------------------------------
Step '1/6 GPU'
$index = 'https://download.pytorch.org/whl/cpu'
$gpuInfo = 'sin GPU NVIDIA: se instala torch para CPU (funciona, pero lento)'
$smi = Get-Command nvidia-smi -ErrorAction SilentlyContinue
if ($Cpu) {
	$gpuInfo = 'forzado a CPU (-Cpu)'
} elseif ($smi) {
	$q = & nvidia-smi --query-gpu=name,driver_version --format=csv,noheader 2>$null | Select-Object -First 1
	if ($q) {
		$name, $drv = $q.Split(',') | ForEach-Object { $_.Trim() }
		$major = [int]($drv.Split('.')[0])
		if ($major -ge 570) { $index = 'https://download.pytorch.org/whl/cu128'; $cu = 'CUDA 12.8' }
		elseif ($major -ge 560) { $index = 'https://download.pytorch.org/whl/cu126'; $cu = 'CUDA 12.6' }
		elseif ($major -ge 452) { $index = 'https://download.pytorch.org/whl/cu118'; $cu = 'CUDA 11.8' }
		else { $cu = $null }
		if ($cu) { $gpuInfo = "$name · driver $drv · torch con $cu" }
		else { $gpuInfo = "$name · driver $drv demasiado antiguo: actualiza el driver NVIDIA (se instala CPU)" }
	}
}
Info $gpuInfo

# ---------------------------------------------------------------------------
Step '2/6 Python 3.12'
$py = $null
try { & py -3.12 -c "import sys" 2>$null; if ($LASTEXITCODE -eq 0) { $py = 'py' } } catch {}
if (-not $py) {
	Info 'Python 3.12 no encontrado.'
	if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
		Fail 'No hay winget. Instala Python 3.12 desde python.org (marca "Add to PATH") y vuelve a ejecutar.'
	}
	if (-not $Yes) {
		$a = Read-Host '   ¿Instalarlo ahora con winget? (s/n)'
		if ($a -notmatch '^[sSyY]') { Fail 'Instalación cancelada.' }
	}
	if ((Run-Logged 'winget' @('install', '--id', 'Python.Python.3.12', '-e', '--source', 'winget',
			'--accept-source-agreements', '--accept-package-agreements', '--silent', '--scope', 'user')) -ne 0) {
		Fail 'winget no pudo instalar Python 3.12.'
	}
	& py -3.12 -c "import sys" 2>$null
	if ($LASTEXITCODE -ne 0) { Fail 'Python 3.12 instalado pero no aparece. Cierra esta ventana y vuelve a ejecutar.' }
	$py = 'py'
}
Info (& py -3.12 --version)

# ---------------------------------------------------------------------------
Step '3/6 Entorno .venv'
if ($Force -and (Test-Path $Venv)) { Info 'Borrando .venv (-Force)'; Remove-Item -Recurse -Force $Venv }
$venvOk = $false
if (Test-Path $VenvPy) {
	& $VenvPy -c "import sys; assert sys.version_info[:2] == (3, 12)" 2>$null
	$venvOk = ($LASTEXITCODE -eq 0)
	if (-not $venvOk) { Info 'El .venv existente no sirve (otra versión o movido): se recrea'; Remove-Item -Recurse -Force $Venv }
}
if (-not $venvOk) {
	if ((Run-Logged 'py' @('-3.12', '-m', 'venv', $Venv)) -ne 0) { Fail 'No pude crear el entorno .venv.' }
	Info 'Entorno creado'
} else {
	Info 'Entorno existente reutilizado'
}
Run-Logged $VenvPy @('-m', 'pip', 'install', '--upgrade', 'pip', '--progress-bar', 'off', '-q') | Out-Null

# ---------------------------------------------------------------------------
Step '4/6 torch'
$want = if ($index -like '*cpu') { 'cpu' } else { 'cuda' }
& $VenvPy -c "import torch,sys; sys.exit(0 if (torch.version.cuda is None) == ('$want' == 'cpu') else 1)" 2>$null
if ($LASTEXITCODE -eq 0) {
	Info 'torch ya instalado con la variante correcta'
} else {
	Info "Descargando torch ($want). Con CUDA son ~3 GB: puede tardar varios minutos..."
	if ((Run-Logged $VenvPy @('-m', 'pip', 'install', '--progress-bar', 'off', '--upgrade', '--force-reinstall',
			'torch', 'torchvision', '--index-url', $index)) -ne 0) {
		Fail 'Falló la instalación de torch (¿conexión a internet?).'
	}
	Info 'torch instalado'
}

# ---------------------------------------------------------------------------
Step '5/6 Librerías'
if ((Run-Logged $VenvPy @('-m', 'pip', 'install', '--progress-bar', 'off', '-r', (Join-Path $Here 'requirements.txt'))) -ne 0) {
	Fail 'Falló la instalación de requirements.txt.'
}
Info 'ultralytics, lap, python-osc, opencv, cyndilib, SpoutGL'

# Modelos YOLO: no viajan con los módulos (tienen su propia licencia). Se bajan de sus autores y se comprueba el hash.
$Models = @(
	@('yolov12n-face.pt', 'https://github.com/akanametov/yolo-face/releases/download/1.0.0/yolov12n-face.pt', '024dbd51abc8de8271a1180eec867ed0a490c6c829b33f7748d860abc0b4e7fc'),
	@('yolo11n.pt', 'https://github.com/ultralytics/assets/releases/download/v8.3.0/yolo11n.pt', '0ebbc80d4a7680d14987a577cd21342b65ecfd94632bd9a8da63ae6417644ee1'),
	@('yolo11n-pose.pt', 'https://github.com/ultralytics/assets/releases/download/v8.3.0/yolo11n-pose.pt', '869e83fcdffdc7371fa4e34cd8e51c838cc729571d1635e5141e3075e9319dc0')
)
$ModelDir = Join-Path $Here 'models'
New-Item -ItemType Directory -Force -Path $ModelDir | Out-Null
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$ProgressPreference = 'SilentlyContinue'
foreach ($m in $Models) {
	$file = Join-Path $ModelDir $m[0]
	if (Test-Path $file) { continue }
	Info "Descargando modelo $($m[0])..."
	$tmp = "$file.tmp"
	try { Invoke-WebRequest -Uri $m[1] -OutFile $tmp -UseBasicParsing -ErrorAction Stop } catch { Fail "No pude descargar $($m[1])" }
	if ((Get-FileHash $tmp -Algorithm SHA256).Hash -ne $m[2]) { Remove-Item $tmp; Fail "El modelo $($m[0]) descargado no es el esperado." }
	Move-Item $tmp $file
}
Info 'Modelos de caras, cuerpos y cabezas'

# ---------------------------------------------------------------------------
Step '6/6 Comprobación'
$out = & $VenvPy (Join-Path $Here 'check_env.py') 2>$null
$code = $LASTEXITCODE
$out | Where-Object { $_ -notlike 'RESULT *' } | ForEach-Object { Info $_ }
$lines = @("faceTrackGEN · informe de instalación · $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')",
	"Carpeta: $Here", "GPU: $gpuInfo", '') + $out
Set-Content -Path $Report -Value $lines -Encoding UTF8

if (-not $NoEnv) {
	[Environment]::SetEnvironmentVariable('FACETRACK_HOME', $Here, 'User')
	Info "FACETRACK_HOME = $Here"
}

if ($code -eq 0) {
	Write-Host "`nListo." -ForegroundColor Green
	Write-Host '  1. Arrastra faceTrackGEN.tox al proyecto y conecta el vídeo a su entrada.'
	Write-Host '  2. Página Transport → Check Installation: Status "check OK · …".'
	Write-Host '  3. Página Detector → Run: Status "ok · face · spout".'
	Write-Host '  (No hace falta reiniciar TouchDesigner: el módulo lee FACETRACK_HOME al momento.)'
} else {
	Write-Host "`nInstalado con problemas: revisa las líneas FALLO de arriba." -ForegroundColor Yellow
	Write-Host "Informe: $Report"
	exit 1
}

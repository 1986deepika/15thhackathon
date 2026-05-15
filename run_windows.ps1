$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$python = Join-Path $root ".venv\Scripts\python.exe"

if (-not (Test-Path $python)) {
    Write-Host "Virtual environment not found. Creating .venv..."
    py -m venv (Join-Path $root ".venv")
}

Write-Host "Installing dependencies..."
& $python -m pip install -r (Join-Path $root "requirements.txt")

$env:API_BASE_URL = "http://127.0.0.1:8000"

function Get-AvailablePort {
    param(
        [int]$PreferredPort = 8501
    )

    for ($port = $PreferredPort; $port -lt ($PreferredPort + 20); $port++) {
        $listener = $null
        try {
            $listener = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback, $port)
            $listener.Start()
            return $port
        }
        catch {
            continue
        }
        finally {
            if ($listener) {
                $listener.Stop()
            }
        }
    }

    throw "No free frontend port found between $PreferredPort and $($PreferredPort + 19)"
}

Write-Host "Starting FastAPI backend on http://127.0.0.1:8000 ..."
$backendArgs = "-m uvicorn main:app --host 127.0.0.1 --port 8000"
$backend = Start-Process `
    -FilePath $python `
    -ArgumentList $backendArgs `
    -WorkingDirectory $root `
    -PassThru

try {
    $ready = $false
    for ($attempt = 1; $attempt -le 30; $attempt++) {
        try {
            Invoke-WebRequest -Uri "http://127.0.0.1:8000/health" -UseBasicParsing | Out-Null
            $ready = $true
            break
        }
        catch {
            Start-Sleep -Seconds 1
        }
    }

    if (-not $ready) {
        throw "Backend did not become ready at http://127.0.0.1:8000/health"
    }

    $frontendPort = Get-AvailablePort -PreferredPort 8501
    Write-Host "Starting Streamlit frontend on http://127.0.0.1:$frontendPort ..."
    & $python -m streamlit run `
        (Join-Path $root "frontend\app.py") `
        --server.address 127.0.0.1 `
        --server.port $frontendPort `
        --browser.serverAddress 127.0.0.1 `
        --browser.serverPort $frontendPort
}
finally {
    if ($backend -and -not $backend.HasExited) {
        Stop-Process -Id $backend.Id
    }
}

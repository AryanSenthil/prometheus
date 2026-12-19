<#
Prometheus setup. Checks what this PC has, gets what is missing, connects Claude Code, and proves it works.

  setup.ps1 -Check [-Json]     change nothing; one line per thing, found or missing; exit 0 when ready
  setup.ps1                    get the ready-built app (no compiler needed) into runtime\, connect Claude, prove it
  setup.ps1 -Zip <file>        the same, from a zip you already have (its SHA-256 is checked)
  setup.ps1 -FromSource        build it on this PC instead (installs tools; asks first, or -Yes)
  setup.ps1 -FromSource -WhatIf    print that plan and do nothing
  setup.ps1 -PortRange 8787-8789   choose this copy's port from that range (default 8765 to 8799; also the
                                   environment variable PROMETHEUS_PORT_RANGE)

The port: setup chooses one once for this copy, free and not written down by another copy on this PC, and writes it
in .prometheus-port and .mcp.json here (see prometheus\ports.py). Running setup again keeps it while it is free or
this copy's own, and puts this copy back in the book of ports; when another program holds it, setup says which and
chooses another.

Easiest: ./setup.bat (PowerShell, cmd) or ./setup.sh (Git Bash) with the same options; both run this file with Windows PowerShell.
Written for Windows PowerShell 5.1; also runs in PowerShell 7. Needs no administrator rights except to install
the Build Tools for -FromSource.
#>
param(
    [switch]$Check,
    [switch]$Json,
    [string]$Zip = '',
    [switch]$FromSource,
    [switch]$Yes,
    [switch]$WhatIf,
    [int]$ProofPort = 0,
    [switch]$NoProof,
    [string]$PortRange = ''
)

$ErrorActionPreference = 'Continue'
$ProgressPreference = 'SilentlyContinue'
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Me = './setup.bat'                      # how the person ran it, for the messages (setup.sh says so)
if ($env:PROMETHEUS_SETUP_AS) { $Me = $env:PROMETHEUS_SETUP_AS }
$VcpkgUrl = 'https://github.com/microsoft/vcpkg.git'
$VcpkgCommit = '2f5a750a236d056eac8007ccf8a4bf30b016e80c'      # the public vcpkg commit this build was made with
$Triplet = 'x64-windows-release'
$Libraries = @('opencascade[freetype]', 'imgui[win32-binding,opengl3-binding]', 'nlohmann-json', 'cpp-httplib', 'stb')
$BuildToolsDir = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio\2022\BuildTools'

# ------------------------------------------------------------------ small helpers

function Say([string]$text) { if (-not $Json) { Write-Host $text } }

function Rel([string]$path) {
    # a path as seen from this folder, for messages
    $full = [IO.Path]::GetFullPath($path)
    $base = [IO.Path]::GetFullPath($Root).TrimEnd('\') + '\'
    if ($full.StartsWith($base, [StringComparison]::OrdinalIgnoreCase)) { return $full.Substring($base.Length) }
    return $full
}

function Same-Path([string]$a, [string]$b) {
    if (-not $a -or -not $b) { return $false }
    try {
        $x = [IO.Path]::GetFullPath($a.Replace('/', '\')).TrimEnd('\')
        $y = [IO.Path]::GetFullPath($b.Replace('/', '\')).TrimEnd('\')
        return [string]::Equals($x, $y, [StringComparison]::OrdinalIgnoreCase)
    } catch { return $false }
}

function Quote-Arg([string]$a) {
    # one argument for a Windows command line, quoted the way programs read it back
    if ($a.Length -gt 0 -and $a -notmatch '[\s"]') { return $a }
    $out = '"'; $slashes = 0
    foreach ($ch in $a.ToCharArray()) {
        if ($ch -eq '\') { $slashes++; continue }
        if ($ch -eq '"') { $out += ('\' * ($slashes * 2 + 1)) + '"' }
        else { $out += ('\' * $slashes) + $ch }
        $slashes = 0
    }
    return $out + ('\' * ($slashes * 2)) + '"'
}

function Run([string]$exe, [string[]]$arguments, [switch]$Capture, [int]$TimeoutSeconds = 0) {
    # Runs a program. With -Capture: returns @{code; out; err}; otherwise its words go straight to this window.
    $info = New-Object Diagnostics.ProcessStartInfo
    $info.FileName = $exe
    $info.Arguments = (($arguments | ForEach-Object { Quote-Arg $_ }) -join ' ')
    $info.UseShellExecute = $false
    $info.WorkingDirectory = $Root
    if ($Capture) {
        $info.RedirectStandardOutput = $true
        $info.RedirectStandardError = $true
        $info.CreateNoWindow = $true
    }
    try { $p = [Diagnostics.Process]::Start($info) } catch { return @{ code = -1; out = ''; err = $_.Exception.Message } }
    if ($Capture) {
        $o = $p.StandardOutput.ReadToEndAsync(); $e = $p.StandardError.ReadToEndAsync()
        if ($TimeoutSeconds -gt 0) {
            if (-not $p.WaitForExit($TimeoutSeconds * 1000)) { try { $p.Kill() } catch { }; return @{ code = -1; out = ''; err = 'timed out' } }
        }
        $p.WaitForExit()
        return @{ code = $p.ExitCode; out = $o.Result; err = $e.Result }
    }
    $p.WaitForExit()
    return @{ code = $p.ExitCode; out = ''; err = '' }
}

function Write-Utf8([string]$path, [string]$text) {
    [IO.File]::WriteAllText($path, $text, (New-Object Text.UTF8Encoding $false))
}

function Read-Release {
    $file = Join-Path $Root 'prometheus\package\release.json'
    if (-not (Test-Path -LiteralPath $file)) { return $null }
    try { return (Get-Content -LiteralPath $file -Raw -Encoding UTF8 | ConvertFrom-Json) } catch { return $null }
}

function Read-Version([string]$appDir) {
    $file = Join-Path $appDir 'prometheus\VERSION'
    if (-not (Test-Path -LiteralPath $file)) { return '' }
    return ((Get-Content -LiteralPath $file -Encoding UTF8 | Select-Object -First 1) -as [string]).Trim()
}

function Size-Words($bytes) {
    if (-not $bytes) { return 'size not known' }
    return ('{0:N0} MB' -f ([double]$bytes / 1000000))
}

function Ask-Yes([string]$question) {
    if ($Yes) { return $true }
    if ([Console]::IsInputRedirected) {
        Say 'Nothing was installed: this window cannot ask a question. Once the person has agreed, run it again with -Yes.'
        return $false
    }
    $answer = Read-Host "$question (yes or no)"
    return ($answer -match '^\s*(y|yes)\s*$')
}

# ------------------------------------------------------------------ what is here

$Release = Read-Release
$AppName = ''
if ($Release -and $Release.name) { $AppName = [string]$Release.name } else { $AppName = Read-Version $Root }
if (-not $AppName) { $AppName = 'Prometheus' }

function Find-App {
    # The copy of the app this folder uses: the shared folder itself, a build from source, or runtime\<name>.
    $exeRel = 'prometheus\native\build\Prometheus.exe'
    $shared = Join-Path $Root 'python\python.exe'
    if ((Test-Path -LiteralPath $shared) -and (Test-Path -LiteralPath (Join-Path $Root $exeRel))) {
        return @{ layout = 'shared'; dir = $Root; python = $shared; words = 'in this folder' }
    }
    $venv = Join-Path $Root '.venv\Scripts\python.exe'
    if ((Test-Path -LiteralPath $venv) -and (Test-Path -LiteralPath (Join-Path $Root $exeRel))) {
        return @{ layout = 'source'; dir = $Root; python = $venv; words = 'built from source in prometheus\native\build' }
    }
    $runtime = Join-Path $Root 'runtime'
    $candidates = @()
    if ($AppName) { $candidates += (Join-Path $runtime $AppName) }
    if (Test-Path -LiteralPath $runtime) {
        $candidates += (Get-ChildItem -LiteralPath $runtime -Directory | Where-Object { $_.Name -notlike '.*' } | ForEach-Object { $_.FullName })
    }
    foreach ($dir in $candidates) {
        $py = Join-Path $dir 'python\python.exe'
        if ((Test-Path -LiteralPath $py) -and (Test-Path -LiteralPath (Join-Path $dir $exeRel)) -and
            (Test-Path -LiteralPath (Join-Path $dir 'prometheus\app.py'))) {
            return @{ layout = 'runtime'; dir = $dir; python = $py; words = 'in ' + (Rel $dir) }
        }
    }
    return $null
}

function Read-Mcp {
    $file = Join-Path $Root '.mcp.json'
    if (-not (Test-Path -LiteralPath $file)) { return $null }
    try { $doc = Get-Content -LiteralPath $file -Raw -Encoding UTF8 | ConvertFrom-Json } catch { $doc = $null }
    if (-not ($doc -is [Management.Automation.PSCustomObject])) { return @{ bad = 'is not valid JSON'; broken = $true } }
    $entry = $null
    if ($doc.mcpServers) { $entry = $doc.mcpServers.prometheus }
    if (-not $entry) { return @{ bad = 'has no "prometheus" entry'; doc = $doc } }
    $list = @($entry.args)
    $script = ''; $port = 0
    for ($i = 0; $i -lt $list.Count; $i++) {
        if ([string]$list[$i] -like '*mcp.py') { $script = [string]$list[$i] }
        if ($list[$i] -eq '--port' -and $i + 1 -lt $list.Count) { $port = [int]$list[$i + 1] }
    }
    return @{ command = [string]$entry.command; script = $script; port = $port; doc = $doc }
}

function Find-Python312 {
    $tries = @()
    $py = Get-Command py -ErrorAction SilentlyContinue
    if ($py) {
        $r = Run $py.Source @('-3.12', '-c', 'import sys; print(sys.executable)') -Capture -TimeoutSeconds 30
        if ($r.code -eq 0 -and $r.out.Trim()) { $tries += $r.out.Trim() }
    }
    $tries += (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python312\python.exe')
    $tries += (Join-Path $env:ProgramFiles 'Python312\python.exe')
    $onPath = Get-Command python -ErrorAction SilentlyContinue
    if ($onPath -and $onPath.Source -notlike '*\WindowsApps\*') { $tries += $onPath.Source }
    foreach ($t in $tries) {
        if (-not (Test-Path -LiteralPath $t)) { continue }
        $r = Run $t @('-c', 'import sys; print(sys.version_info[:2] == (3, 12))') -Capture -TimeoutSeconds 30
        if ($r.code -eq 0 -and $r.out.Trim() -eq 'True') { return $t }
    }
    return ''
}

function Test-Packages([string]$python) {
    # '' when every package in prometheus\requirements.txt is installed at its pinned version; else what is not
    if (-not (Test-Path -LiteralPath $python)) { return 'no .venv' }
    $pins = Get-Content -LiteralPath (Join-Path $Root 'prometheus\requirements.txt') |
        Where-Object { $_ -match '^\s*[A-Za-z0-9_.\-]+==\S+' } | ForEach-Object { $_.Trim() }
    $code = "import importlib.metadata as m, sys`nbad = []`nfor pin in sys.argv[1:]:`n" +
            "    name, want = pin.split('==')`n    try:`n        have = m.version(name)`n" +
            "    except m.PackageNotFoundError:`n        have = 'none'`n" +
            "    if have != want: bad.append(name + ' ' + have)`nprint(', '.join(bad))"
    $r = Run $python (@('-B', '-c', $code) + $pins) -Capture -TimeoutSeconds 60
    if ($r.code -ne 0) { return 'the .venv Python does not run' }
    return $r.out.Trim()
}

function Find-BuildTools {
    # build.bat looks only in the Build Tools' usual folder, so that is the one that counts
    $dev = Join-Path $BuildToolsDir 'Common7\Tools\VsDevCmd.bat'
    if (-not (Test-Path -LiteralPath $dev)) { return '' }
    $cl = Get-ChildItem -Path (Join-Path $BuildToolsDir 'VC\Tools\MSVC\*\bin\Hostx64\x64\cl.exe') -ErrorAction SilentlyContinue | Select-Object -First 1
    $cmake = Join-Path $BuildToolsDir 'Common7\IDE\CommonExtensions\Microsoft\CMake\CMake\bin\cmake.exe'
    if (-not $cl -or -not (Test-Path -LiteralPath $cmake)) { return '' }
    return $BuildToolsDir
}

function Find-Git {
    $g = Get-Command git -ErrorAction SilentlyContinue
    if ($g) { return $g.Source }
    $t = Join-Path $env:ProgramFiles 'Git\cmd\git.exe'
    if (Test-Path -LiteralPath $t) { return $t }
    return ''
}

function Vcpkg-Places {
    # where build.bat looks (PROMETHEUS_VCPKG, then vcpkg or .swarm\vcpkg here and up to three folders above),
    # and where -FromSource puts one when this folder's path has a space in it
    $places = @()
    if ($env:PROMETHEUS_VCPKG) { $places += $env:PROMETHEUS_VCPKG }
    $d = $Root
    for ($i = 0; $i -lt 4 -and $d; $i++) {
        $places += (Join-Path $d '.swarm\vcpkg'); $places += (Join-Path $d 'vcpkg')
        $d = Split-Path -Parent $d
    }
    $places += (Own-VcpkgDir)
    return $places
}

function Own-VcpkgDir {
    if ($Root -notmatch ' ') { return (Join-Path $Root 'vcpkg') }
    $local = Join-Path $env:LOCALAPPDATA 'Prometheus\vcpkg'
    if ($local -notmatch ' ') { return $local }
    return (Join-Path $env:SystemDrive 'prometheus-vcpkg')
}

function Find-Vcpkg {
    foreach ($p in (Vcpkg-Places)) {
        if ($p -and (Test-Path -LiteralPath (Join-Path $p 'scripts\buildsystems\vcpkg.cmake'))) { return $p }
    }
    return ''
}

function Test-Libraries([string]$vcpkg) {
    # '' when every library is installed for the triplet; else the names that are not
    if (-not $vcpkg) { return 'no vcpkg' }
    $info = Join-Path $vcpkg 'installed\vcpkg\info'
    $missing = @()
    foreach ($port in @('opencascade', 'freetype', 'imgui', 'nlohmann-json', 'cpp-httplib', 'stb')) {
        if (-not (Get-ChildItem -Path (Join-Path $info "$($port)_*_$Triplet.list") -ErrorAction SilentlyContinue)) { $missing += $port }
    }
    foreach ($h in @('imgui_impl_win32.h', 'imgui_impl_opengl3.h')) {
        if (-not (Test-Path -LiteralPath (Join-Path $vcpkg "installed\$Triplet\include\$h")) -and $missing -notcontains 'imgui') { $missing += "imgui ($h)" }
    }
    return ($missing -join ', ')
}

function Get-State([bool]$source) {
    $rows = New-Object Collections.ArrayList
    $add = { param($what, $ok, $detail) [void]$rows.Add([ordered]@{ what = $what; found = [bool]$ok; detail = $detail }) }

    $win = ($env:OS -eq 'Windows_NT') -and [Environment]::Is64BitOperatingSystem
    $osWords = 'Windows ' + [Environment]::OSVersion.Version.ToString()
    if ($win) { & $add '64-bit Windows' $true $osWords } else { & $add '64-bit Windows' $false 'this beta runs on 64-bit Windows 10 or 11 only' }

    $app = Find-App
    $appOk = $false
    if ($app) {
        $version = Read-Version $app.dir
        if (-not $version) { $version = 'unknown version' }
        $app.version = $version
        if ($app.layout -eq 'runtime' -and $Release -and $Release.name -and $version -ne [string]$Release.name) {
            & $add 'the app' $false "$version $($app.words), but this checkout expects $($Release.name)"
        } else {
            $appOk = $true
            & $add 'the app' $true "$version $($app.words)"
        }
    } else {
        $how = 'not set up yet'
        if (Test-Path -LiteralPath (Join-Path $Root 'runtime')) { $how = 'runtime\ holds no complete copy' }
        & $add 'the app' $false $how
    }

    $mcp = Read-Mcp
    $mcpOk = $false
    if (-not $mcp) { & $add 'the tools connection' $false 'no .mcp.json in this folder' }
    elseif ($mcp.bad) { & $add 'the tools connection' $false ".mcp.json $($mcp.bad)" }
    elseif (-not (Test-Path -LiteralPath $mcp.command) -or -not $mcp.script -or -not (Test-Path -LiteralPath $mcp.script)) {
        & $add 'the tools connection' $false '.mcp.json names files that do not exist'
    } elseif ($app -and -not ((Same-Path $mcp.command $app.python) -and (Same-Path $mcp.script (Join-Path $app.dir 'prometheus\mcp.py')))) {
        & $add 'the tools connection' $false '.mcp.json points to another copy of the app'
    } elseif (-not $app) {
        & $add 'the tools connection' $false '.mcp.json is there, but there is no app for it'
    } else {
        $mcpOk = $true
        & $add 'the tools connection' $true ".mcp.json, port $($mcp.port)"
    }

    $portOk = $false
    if ($app) {
        $p = Port-Step $app 'check'
        $portOk = $p.ok
        & $add 'the port' $p.ok $p.say
    } else {
        & $add 'the port' $false 'chosen when the app is set up'
    }

    $srcOk = $true
    $found = @{}
    if ($source) {
        $p = Find-Python312; $found.python = $p
        if ($p) { & $add 'Python 3.12' $true $p } else { & $add 'Python 3.12' $false 'not installed'; $srcOk = $false }
        $venvPy = Join-Path $Root '.venv\Scripts\python.exe'
        $bad = Test-Packages $venvPy
        if (-not $bad) { & $add 'the Python packages' $true '.venv has prometheus\requirements.txt' }
        else { & $add 'the Python packages' $false $bad; $srcOk = $false }
        $g = Find-Git; $found.git = $g
        if ($g) { & $add 'Git' $true $g } else { & $add 'Git' $false 'not installed (needed to fetch vcpkg)' }
        $bt = Find-BuildTools; $found.buildtools = $bt
        if ($bt) { & $add 'the C++ Build Tools' $true 'Visual Studio 2022 Build Tools with C++' }
        else { & $add 'the C++ Build Tools' $false "not in $BuildToolsDir"; $srcOk = $false }
        $v = Find-Vcpkg; $found.vcpkg = $v
        $libs = Test-Libraries $v
        if (-not $libs) { & $add 'the libraries' $true "vcpkg in $(Rel $v), $Triplet" }
        elseif ($v) { & $add 'the libraries' $false "vcpkg in $(Rel $v) lacks: $libs"; $srcOk = $false }
        else { & $add 'the libraries' $false 'no vcpkg found'; $srcOk = $false }
        $exe = Join-Path $Root 'prometheus\native\build\Prometheus.exe'
        if (Test-Path -LiteralPath $exe) { & $add 'Prometheus.exe built' $true 'prometheus\native\build' }
        else { & $add 'Prometheus.exe built' $false 'not built yet'; $srcOk = $false }
    }

    $ready = $win -and $appOk -and $mcpOk -and $portOk
    if ($source) { $ready = $ready -and $srcOk -and $app.layout -eq 'source' }
    return @{ rows = $rows; ready = $ready; win = $win; app = $app; appOk = $appOk; mcp = $mcp; mcpOk = $mcpOk; portOk = $portOk; found = $found }
}

function Show-State($state) {
    foreach ($r in $state.rows) {
        $mark = 'missing'; if ($r.found) { $mark = 'found  ' }
        Say ("{0}  {1}: {2}" -f $mark, $r.what, $r.detail)
    }
}

function Next-Words($state) {
    if ($state.ready) { return 'Ready.' }
    if (-not $state.win) { return 'This PC cannot run this beta: it needs 64-bit Windows 10 or 11.' }
    if ($FromSource) { return "Not ready. Run $Me -FromSource to install what is missing and build it (it lists everything first)." }
    if ($state.appOk) { return "Not ready. Run $Me to give this copy its own port and connect Claude Code to the app; it fetches nothing." }
    $size = ''
    if ($Release -and $Release.bytes) { $size = " ($(Size-Words $Release.bytes))" }
    if (Test-Pieces) { return "Not ready. Run $Me to set up the ready-built $AppName that came with this folder$size; nothing is downloaded and no compiler is needed." }
    return "Not ready. Run $Me to get the ready-built $AppName$size; no compiler is needed."
}

# ------------------------------------------------------------------ doing things

function Port-Step($app, [string]$verb) {
    # This copy's port, by prometheus\ports.py run with the app's Python: 'choose' (setup's step: keeps the port written
    # down while it is free or this copy's own, else takes a free one no other copy wrote down, and writes it in
    # .prometheus-port) or 'check' (changes nothing). Returns @{ ok; port; say }.
    $script = Join-Path $Root 'prometheus\ports.py'
    if (-not (Test-Path -LiteralPath $script)) { return @{ ok = $false; port = 0; say = 'prometheus\ports.py is missing; get the whole folder again' } }
    $a = @('-B', $script, $verb, '--root', $Root, '--app', $app.dir, '--again', "run $Me again to give this copy another port")
    if ($PortRange) { $a += @('--range', $PortRange) }
    $r = Run $app.python $a -Capture -TimeoutSeconds 60
    $line = @($r.out -split "`n" | Where-Object { $_.Trim().StartsWith('{') }) | Select-Object -Last 1
    if (-not $line) { return @{ ok = $false; port = 0; say = ("the port could not be checked: " + ([string]$r.err).Trim()) } }
    $doc = $line | ConvertFrom-Json
    return @{ ok = [bool]$doc.ok; port = [int]$doc.port; say = [string]$doc.say }
}

function Choose-Port($app) {
    $p = Port-Step $app 'choose'
    if (-not $p.ok -or $p.port -le 0) { Say "No port for this copy: $($p.say)"; return 0 }
    Say "The port: $($p.say) (written in .prometheus-port)"
    return $p.port
}

function Write-Mcp($app, [int]$port) {
    # .mcp.json in this folder: this copy's own Python and door, on this copy's port. Keeps any other servers there.
    $file = Join-Path $Root '.mcp.json'
    $old = Read-Mcp
    $command = $app.python.Replace('\', '/')
    $script = (Join-Path $app.dir 'prometheus\mcp.py').Replace('\', '/')
    $doc = $null
    if ($old -and $old.doc) { $doc = $old.doc }
    $otherKeys = @()
    if ($doc) {
        $otherKeys = @($doc.PSObject.Properties | Where-Object { $_.Name -ne 'mcpServers' })
        if ($doc.mcpServers) { $otherKeys += @($doc.mcpServers.PSObject.Properties | Where-Object { $_.Name -ne 'prometheus' }) }
    }
    if ($old -and $old.broken) {
        # not valid JSON: keep a copy beside it before writing a new one
        $copy = "$file.broken-" + (Get-Date -Format 'yyyyMMdd-HHmmss')
        Copy-Item -LiteralPath $file -Destination $copy
        Say "The .mcp.json here was not valid JSON; a copy of it is kept as $(Split-Path -Leaf $copy)."
    }
    if ($otherKeys.Count -gt 0) {
        # other servers or settings are there: keep them all, and add or update only the prometheus entry
        $entry = [pscustomobject][ordered]@{ command = $command; args = @('-B', $script, '--port', [string]$port) }
        if (-not $doc.mcpServers) { $doc | Add-Member -NotePropertyName mcpServers -NotePropertyValue ([pscustomobject]@{}) -Force }
        $doc.mcpServers | Add-Member -NotePropertyName prometheus -NotePropertyValue $entry -Force
        $text = (ConvertTo-Json -InputObject $doc -Depth 20) + "`n"
    } else {
        $esc = { param($s) $s.Replace('\', '\\').Replace('"', '\"') }
        $text = "{`n  `"mcpServers`": {`n    `"prometheus`": {`n      `"command`": `"$(& $esc $command)`",`n" +
                "      `"args`": [`"-B`", `"$(& $esc $script)`", `"--port`", `"$port`"]`n    }`n  }`n}`n"
    }
    if ((Test-Path -LiteralPath $file) -and ((Get-Content -LiteralPath $file -Raw -Encoding UTF8) -ceq $text)) {
        Say 'The tools connection (.mcp.json) is already right.'
        return
    }
    Write-Utf8 $file $text
    Say "Wrote .mcp.json: Claude Code opened in this folder gets the prometheus tools (port $port)."
}

function Free-Port {
    $l = New-Object Net.Sockets.TcpListener ([Net.IPAddress]::Loopback, 0)
    $l.Start(); $port = $l.LocalEndpoint.Port; $l.Stop()
    return $port
}

function Ask-App([int]$port, [string]$tool, $body, [int]$timeout = 330) {
    $url = "http://127.0.0.1:$port/tools"
    if ($tool) { $url = "http://127.0.0.1:$port/tool/$tool" }
    $request = [Net.HttpWebRequest]::Create($url)
    $request.Timeout = $timeout * 1000
    $request.ReadWriteTimeout = $timeout * 1000
    $request.Proxy = $null
    if ($tool) {
        $request.Method = 'POST'
        $request.ContentType = 'application/json'
        $bytes = (New-Object Text.UTF8Encoding $false).GetBytes((ConvertTo-Json -InputObject $body -Compress -Depth 10))
        $request.ContentLength = $bytes.Length
        $s = $request.GetRequestStream(); $s.Write($bytes, 0, $bytes.Length); $s.Close()
    }
    $response = $request.GetResponse()
    $reader = New-Object IO.StreamReader ($response.GetResponseStream(), [Text.Encoding]::UTF8)
    $text = $reader.ReadToEnd(); $reader.Close(); $response.Close()
    return ($text | ConvertFrom-Json)
}

function Invoke-Proof($app) {
    # Starts this copy's tool server with no window on a spare port, opens the nine-part demo, stops it again.
    if ($NoProof) { Say 'Proof skipped (-NoProof).'; return $true }
    $port = $ProofPort
    if ($port -le 0) { $port = Free-Port }
    $proofHome = Join-Path ([IO.Path]::GetTempPath()) ("prometheus-proof-" + [guid]::NewGuid().ToString('N').Substring(0, 8))
    $log = "$proofHome.log"
    $demo = Join-Path $app.dir 'prometheus\demo\session.json'
    Say "Proving it works: starting the tool server with no window on port $port and opening the demo (about half a minute) ..."
    $info = New-Object Diagnostics.ProcessStartInfo
    $info.FileName = $env:ComSpec
    $line = (@($app.python, '-B', (Join-Path $app.dir 'prometheus\app.py'), '--port', [string]$port, '--home', $proofHome) |
        ForEach-Object { Quote-Arg $_ }) -join ' '
    $info.Arguments = '/d /s /c "' + $line + ' > ' + (Quote-Arg $log) + ' 2>&1"'
    $info.UseShellExecute = $false
    $info.CreateNoWindow = $true
    $info.WorkingDirectory = $app.dir
    $p = [Diagnostics.Process]::Start($info)
    $ok = $false
    try {
        $deadline = (Get-Date).AddSeconds(90)
        $up = $false
        while ((Get-Date) -lt $deadline -and -not $p.HasExited) {
            try { $null = Ask-App $port '' $null 3; $up = $true; break } catch { Start-Sleep -Milliseconds 400 }
        }
        if (-not $up) {
            Say "The tool server did not start. What it said is in $log"
            return $false
        }
        $answer = Ask-App $port 'open_file' @{ path = $demo } 300
        $said = [string]$answer.say
        if ($answer.error) { Say "The demo did not open: $said"; return $false }
        if ($said -match '(\d+) parts built' -and [int]$Matches[1] -eq 9) {
            Say "Proof: $said"
            $ok = $true
        } else {
            Say "The demo opened, but not with nine parts built: $said"
        }
    } catch {
        Say "The proof failed: $($_.Exception.Message). What the tool server said is in $log"
    } finally {
        if (-not $p.HasExited) { $null = Run "$env:SystemRoot\System32\taskkill.exe" @('/PID', [string]$p.Id, '/T', '/F') -Capture }
        Start-Sleep -Milliseconds 500
        if ($ok) {
            Remove-Item -LiteralPath $proofHome -Recurse -Force -ErrorAction SilentlyContinue
            Remove-Item -LiteralPath $log -Force -ErrorAction SilentlyContinue
        }
    }
    return $ok
}

function Find-Zip {
    if ($Zip) {
        if ($Zip -match '^/([A-Za-z])/(.*)$') { $Zip = $Matches[1] + ':\' + $Matches[2].Replace('/', '\') }   # /c/Users/... from Git Bash
        if (-not (Test-Path -LiteralPath $Zip)) { throw "There is no file at $Zip." }
        return (Resolve-Path -LiteralPath $Zip).ProviderPath
    }
    $name = ''
    if ($Release -and $Release.zip) { $name = [string]$Release.zip }
    if ($name) {
        foreach ($d in @($Root, (Join-Path $env:USERPROFILE 'Downloads'))) {
            $f = Join-Path $d $name
            if (Test-Path -LiteralPath $f) { Say "Found $name in $d."; return $f }
        }
    }
    return ''
}

function Test-Pieces {
    # True when every piece of the zip named in prometheus\package\release.json is in prometheus\package\download\.
    if (-not $Release -or -not $Release.pieces) { return $false }
    $from = Join-Path $Root 'prometheus\package\download'
    foreach ($n in @($Release.pieces)) {
        if (-not (Test-Path -LiteralPath (Join-Path $from ([string]$n)))) { return $false }
    }
    return $true
}

function Join-Pieces {
    # The ready-built app comes with the folder, cut into pieces small enough for GitHub. Joins them into
    # runtime\download\<zip>, which is then checked and unpacked like any zip. Returns its path, or '' with no pieces.
    if (-not (Test-Pieces)) { return '' }
    $from = Join-Path $Root 'prometheus\package\download'
    $names = @($Release.pieces | ForEach-Object { [string]$_ })
    $dir = Join-Path $Root 'runtime\download'
    New-Item -ItemType Directory -Force -Path $dir | Out-Null
    $target = Join-Path $dir ([string]$Release.zip)
    Say "Joining the $($names.Count) pieces of $AppName that came with this folder ($(Size-Words $Release.bytes)). Nothing is downloaded."
    $out = New-Object IO.FileStream ($target, [IO.FileMode]::Create, [IO.FileAccess]::Write)
    try {
        foreach ($n in $names) {
            $in = [IO.File]::OpenRead((Join-Path $from $n))
            try { $in.CopyTo($out, 1048576) } finally { $in.Close() }
        }
    } finally { $out.Close() }
    return $target
}

function Get-Download {
    # Fetches the zip from the address in prometheus\package\release.json into runtime\download\. Returns its path.
    $url = ''
    if ($Release -and $Release.url) { $url = [string]$Release.url }
    if (-not $url) { return '' }
    $dir = Join-Path $Root 'runtime\download'
    New-Item -ItemType Directory -Force -Path $dir | Out-Null
    $target = Join-Path $dir ([string]$Release.zip)
    if ((Test-Path -LiteralPath $target) -and (Get-FileHash -LiteralPath $target -Algorithm SHA256).Hash -eq ([string]$Release.sha256).ToUpper()) {
        Say "The zip is already downloaded."
        return $target
    }
    Say "Downloading $AppName ($(Size-Words $Release.bytes)) from $url ..."
    try { [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12 } catch { }
    $part = "$target.part"
    try {
        # HttpWebRequest into a FileStream: the folder's name is taken as it is (no wildcards, so [ ] & are fine)
        $request = [Net.HttpWebRequest]::Create($url)
        $request.Timeout = 60000
        $request.ReadWriteTimeout = 120000
        $response = $request.GetResponse()
        $in = $response.GetResponseStream()
        $out = New-Object IO.FileStream ($part, [IO.FileMode]::Create, [IO.FileAccess]::Write)
        try { $in.CopyTo($out, 1048576) } finally { $out.Close(); $in.Close(); $response.Close() }
    } catch {
        Remove-Item -LiteralPath $part -Force -ErrorAction SilentlyContinue
        $runtime = Split-Path -Parent $dir
        foreach ($d in @($dir, $runtime)) {
            if (-not (Get-ChildItem -LiteralPath $d -Force)) { Remove-Item -LiteralPath $d -Force -ErrorAction SilentlyContinue }
        }
        $why = $_.Exception.Message
        if ($_.Exception.InnerException) { $why = $_.Exception.InnerException.Message }
        $why = $why.Trim().TrimEnd('.') + '.'
        throw "The download failed: $why Check the internet connection and run setup again."
    }
    Move-Item -LiteralPath $part -Destination $target -Force
    return $target
}

function Test-Zip([string]$file, [bool]$ours) {
    # Refuses a zip whose SHA-256 is not the one in prometheus\package\release.json.
    if (-not $Release -or -not $Release.sha256) { throw 'prometheus\package\release.json gives no SHA-256, so no zip can be checked. Get a newer checkout.' }
    $want = ([string]$Release.sha256).ToUpper()
    Say "Checking the zip's SHA-256 ..."
    $have = (Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash
    if ($have -ne $want) {
        if ($ours) { Remove-Item -LiteralPath $file -Force -ErrorAction SilentlyContinue }
        throw "Refused: $(Split-Path -Leaf $file) is not the zip this checkout expects (its SHA-256 is $have, not $want). Get $($Release.zip) for $AppName again, or pull the newest checkout. Nothing was changed."
    }
    Say 'The SHA-256 matches.'
}

function Install-Zip([string]$file, [bool]$ours) {
    # Checks the zip, unpacks it into runtime\<name>, and replaces an older copy there.
    Test-Zip $file $ours
    $runtime = Join-Path $Root 'runtime'
    New-Item -ItemType Directory -Force -Path $runtime | Out-Null
    $drive = [IO.DriveInfo]::new([IO.Path]::GetPathRoot($runtime))
    if ($drive.AvailableFreeSpace -lt 600MB) { throw "There is not enough free disk space on $($drive.Name): unpacking needs about 600 MB." }
    $tmp = Join-Path $runtime ('.unpacking-' + [guid]::NewGuid().ToString('N').Substring(0, 8))
    Say "Unpacking into $(Rel (Join-Path $runtime $AppName)) ..."
    try {
        Add-Type -AssemblyName System.IO.Compression.FileSystem
        [IO.Compression.ZipFile]::ExtractToDirectory($file, $tmp)
    } catch {
        Remove-Item -LiteralPath $tmp -Recurse -Force -ErrorAction SilentlyContinue
        if ($_.Exception.ToString() -match 'PathTooLong') { throw "This folder's path is too long for the files in the zip. Clone the repository to a shorter folder, such as C:\prometheus, and run setup there." }
        throw "The zip could not be unpacked: $($_.Exception.Message)"
    }
    $inner = Get-ChildItem -LiteralPath $tmp -Directory | Select-Object -First 1
    if (-not $inner -or -not (Test-Path -LiteralPath (Join-Path $inner.FullName 'python\python.exe')) -or
        -not (Test-Path -LiteralPath (Join-Path $inner.FullName 'prometheus\native\build\Prometheus.exe'))) {
        Remove-Item -LiteralPath $tmp -Recurse -Force -ErrorAction SilentlyContinue
        throw 'The zip does not hold the Prometheus folder it should. Get it again.'
    }
    $dest = Join-Path $runtime $inner.Name
    if (Test-Path -LiteralPath $dest) {
        $old = Join-Path $runtime ('.old-' + [guid]::NewGuid().ToString('N').Substring(0, 8))
        try { Move-Item -LiteralPath $dest -Destination $old -ErrorAction Stop }
        catch {
            Remove-Item -LiteralPath $tmp -Recurse -Force -ErrorAction SilentlyContinue
            throw "The copy in $(Rel $dest) is in use. Close the Prometheus window, then run setup again."
        }
        Remove-Item -LiteralPath $old -Recurse -Force -ErrorAction SilentlyContinue
    }
    Move-Item -LiteralPath $inner.FullName -Destination $dest
    Remove-Item -LiteralPath $tmp -Recurse -Force -ErrorAction SilentlyContinue
    foreach ($other in (Get-ChildItem -LiteralPath $runtime -Directory | Where-Object { $_.Name -ne $inner.Name -and $_.Name -notlike '.*' -and $_.Name -ne 'download' })) {
        Say "An older copy is still in $(Rel $other.FullName); delete it when you like."
    }
    if ($ours) {
        Remove-Item -LiteralPath $file -Force -ErrorAction SilentlyContinue
        $dl = Split-Path -Parent $file
        if (-not (Get-ChildItem -LiteralPath $dl -Force)) { Remove-Item -LiteralPath $dl -Force -ErrorAction SilentlyContinue }
    }
}

function Say-Next {
    Say 'Next (in Git Bash or PowerShell alike):'
    Say '  1. Start the window, once: ./run start'
    Say '  2. Restart Claude Code in this folder to get the prometheus tools; until then call them as ./run <tool> ...'
    Say "  3. Tell Claude which STEP file to open, for example: ./run open_file 'C:\My parts\lid.step'"
}

# ------------------------------------------------------------------ building from source

function Refresh-Path {
    $machine = [Environment]::GetEnvironmentVariable('Path', 'Machine')
    $user = [Environment]::GetEnvironmentVariable('Path', 'User')
    $env:Path = "$machine;$user"
}

function Winget-Install([string]$id, [string[]]$extra) {
    $w = Get-Command winget -ErrorAction SilentlyContinue
    if (-not $w) { throw 'winget is missing. Install "App Installer" from the Microsoft Store, then run setup again.' }
    $a = @('install', '--id', $id, '--exact', '--source', 'winget', '--accept-package-agreements', '--accept-source-agreements', '--disable-interactivity') + $extra
    $r = Run $w.Source $a
    Refresh-Path
    # winget answers non-zero when the package is already there and nothing newer exists; the check after says what counts
    return $r.code
}

function Source-Plan($state) {
    $f = $state.found
    $steps = New-Object Collections.ArrayList
    $add = { param($what, $need, $size) [void]$steps.Add([ordered]@{ what = $what; need = [bool]$need; size = $size }) }
    & $add 'Python 3.12 (winget Python.Python.3.12)' (-not $f.python) 'about 30 MB to download, 100 MB on disk'
    & $add 'Git (winget Git.Git), to fetch vcpkg' ((-not $f.git) -and [bool](Test-Libraries $f.vcpkg)) 'about 70 MB to download, 350 MB on disk'
    & $add 'Visual Studio 2022 Build Tools with the C++ workload (winget Microsoft.VisualStudio.2022.BuildTools; Windows asks for administrator rights)' (-not $f.buildtools) 'about 2 GB to download, 4 to 7 GB on disk, 10 to 30 minutes'
    $libsMissing = [bool](Test-Libraries $f.vcpkg)
    $vdir = $f.vcpkg; if (-not $vdir) { $vdir = Own-VcpkgDir }
    $vwords = "vcpkg at commit $($VcpkgCommit.Substring(0, 12)) in $(Rel $vdir)"
    if ($f.vcpkg) { $vwords = "the vcpkg found in $(Rel $vdir)" }
    & $add "$vwords, and the libraries: $($Libraries -join ', ')" $libsMissing 'about 1 GB to download, 3 GB on disk, 20 to 60 minutes of building'
    $bad = Test-Packages (Join-Path $Root '.venv\Scripts\python.exe')
    & $add '.venv with prometheus\requirements.txt' ([bool]$bad) 'about 120 MB to download, 370 MB on disk'
    & $add 'prometheus\native\build.bat, which builds Prometheus.exe' (-not (Test-Path -LiteralPath (Join-Path $Root 'prometheus\native\build\Prometheus.exe'))) 'a few minutes, about 100 MB'
    & $add '.mcp.json for Claude Code' $true 'a small file'
    & $add 'the proof: the tool server opens the nine-part demo' $true 'about half a minute'
    return $steps
}

function Do-FromSource {
    $state = Get-State $true
    if (-not $state.win) { Say 'This PC cannot build this beta: it needs 64-bit Windows 10 or 11.'; return 2 }
    $plan = Source-Plan $state
    Say 'Building from source. What this PC has:'
    Show-State $state
    Say ''
    Say 'The plan, in order:'
    $n = 0
    foreach ($s in $plan) {
        $n++
        $mark = 'already there, skip'; if ($s.need) { $mark = $s.size }
        Say ("  {0}. {1}: {2}" -f $n, $s.what, $mark)
    }
    if (-not $state.found.buildtools) {
        Say ''
        Say "Microsoft's licence note for the Build Tools: they are free to use for building open-source software and its"
        Say 'dependencies, or for anyone whose organisation holds a Visual Studio licence; otherwise the organisation needs one.'
        Say 'The terms are at https://visualstudio.microsoft.com/license-terms/ ; read them before saying yes.'
    }
    if ($WhatIf) { Say ''; Say 'That is the plan; -WhatIf did nothing.'; return 0 }
    Say ''
    if (-not (Ask-Yes 'Install and build all of the above?')) { Say 'Stopped; nothing was installed.'; return 1 }

    if ($plan[0].need) {
        Say 'Installing Python 3.12 ...'
        $null = Winget-Install 'Python.Python.3.12' @('--scope', 'user')
        $state.found.python = Find-Python312
        if (-not $state.found.python) { Say 'Python 3.12 is still not found. Install it from python.org, then run setup again.'; return 1 }
    }
    if ($plan[1].need) {
        Say 'Installing Git ...'
        $null = Winget-Install 'Git.Git' @()
        $state.found.git = Find-Git
        if (-not $state.found.git) { Say 'Git is still not found. Install it from git-scm.com, then run setup again.'; return 1 }
    }
    if ($plan[2].need) {
        Say 'Installing the Visual Studio 2022 Build Tools with C++ (Windows asks for administrator rights; this takes a while) ...'
        $null = Winget-Install 'Microsoft.VisualStudio.2022.BuildTools' @('--override', '--wait --passive --add Microsoft.VisualStudio.Workload.VCTools --includeRecommended')
        if (-not (Find-BuildTools)) { Say "The C++ Build Tools are still not in $BuildToolsDir. Run setup again, or install them with the Visual Studio Installer."; return 1 }
    }
    $vcpkg = $state.found.vcpkg
    if ($plan[3].need) {
        if (-not $vcpkg) {
            $vcpkg = Own-VcpkgDir
            Say "Fetching vcpkg at commit $VcpkgCommit into $vcpkg ..."
            $git = $state.found.git
            New-Item -ItemType Directory -Force -Path $vcpkg | Out-Null
            foreach ($a in @(@('init', '-q', $vcpkg), @('-C', $vcpkg, 'remote', 'add', 'origin', $VcpkgUrl),
                             @('-C', $vcpkg, 'fetch', '--depth', '1', 'origin', $VcpkgCommit), @('-C', $vcpkg, 'checkout', '-q', '--detach', 'FETCH_HEAD'))) {
                $r = Run $git $a
                if ($r.code -ne 0) { Say "Fetching vcpkg failed (git $($a -join ' ')). Check the internet connection, delete $vcpkg and run setup again."; return 1 }
            }
        }
        $exe = Join-Path $vcpkg 'vcpkg.exe'
        if (-not (Test-Path -LiteralPath $exe)) {
            $r = Run $env:ComSpec @('/d', '/c', (Join-Path $vcpkg 'bootstrap-vcpkg.bat'), '-disableMetrics')
            if ($r.code -ne 0) { Say 'vcpkg could not be set up (bootstrap-vcpkg.bat failed).'; return 1 }
        }
        Say 'Building the libraries with vcpkg (20 to 60 minutes) ...'
        $r = Run $exe (@('install') + $Libraries + @('--triplet', $Triplet, '--host-triplet', $Triplet, '--clean-after-build'))
        if ($r.code -ne 0 -or (Test-Libraries $vcpkg)) { Say "vcpkg did not install every library: $(Test-Libraries $vcpkg). Its words are above."; return 1 }
    }
    if ($plan[4].need) {
        $venv = Join-Path $Root '.venv'
        $venvPy = Join-Path $venv 'Scripts\python.exe'
        if (-not (Test-Path -LiteralPath $venvPy)) {
            Say 'Making .venv with Python 3.12 ...'
            $r = Run $state.found.python @('-m', 'venv', $venv)
            if ($r.code -ne 0) { Say 'Python could not make .venv.'; return 1 }
        }
        Say 'Installing the Python packages (prometheus\requirements.txt) ...'
        $r = Run $venvPy @('-m', 'pip', 'install', '--disable-pip-version-check', '-r', (Join-Path $Root 'prometheus\requirements.txt'))
        $bad = Test-Packages $venvPy
        if ($r.code -ne 0 -or $bad) { Say "The Python packages did not all install: $bad. pip's words are above."; return 1 }
    }
    if ($plan[5].need) {
        Say 'Building Prometheus.exe with prometheus\native\build.bat ...'
        $env:PROMETHEUS_VCPKG = $vcpkg
        $bat = Join-Path $Root 'prometheus\native\build.bat'
        $info = New-Object Diagnostics.ProcessStartInfo
        $info.FileName = $env:ComSpec
        $info.Arguments = '/d /s /c ""' + $bat + '""'
        $info.UseShellExecute = $false
        $info.WorkingDirectory = $Root
        $p = [Diagnostics.Process]::Start($info); $p.WaitForExit()
        if ($p.ExitCode -ne 0 -or -not (Test-Path -LiteralPath (Join-Path $Root 'prometheus\native\build\Prometheus.exe'))) {
            Say 'The build failed; its words are above.'; return 1
        }
    }
    $app = Find-App
    if (-not $app -or $app.layout -ne 'source') { Say 'Prometheus.exe or .venv is still missing after the build.'; return 1 }
    $port = Choose-Port $app
    if (-not $port) { return 1 }
    Write-Mcp $app $port
    if (-not (Invoke-Proof $app)) { return 1 }
    Say ''
    Say "Ready. $AppName is built from source in this folder."
    Say-Next
    return 0
}

# ------------------------------------------------------------------ the routes

function Main {
    if ($Check) {
        $state = Get-State ([bool]$FromSource)
        $next = Next-Words $state
        if ($Json) {
            $layout = $null; $where = $null; $version = $null
            if ($state.app) { $layout = $state.app.layout; $where = Rel $state.app.dir; $version = $state.app.version }
            $out = [ordered]@{ ready = [bool]$state.ready; name = $AppName; layout = $layout; app = $where; version = $version
                               checks = @($state.rows); next = $next }
            [Console]::Out.WriteLine((ConvertTo-Json -InputObject $out -Depth 5))
        } else {
            Show-State $state
            Say $next
        }
        if ($state.ready) { return 0 }
        if (-not $state.win) { return 2 }
        return 1
    }
    if ($FromSource) { return (Do-FromSource) }

    $state = Get-State $false
    if ($Zip -and $state.ready) {
        # a zip given again: still check it, but a copy of the same version that is ready is left as it is
        Test-Zip (Find-Zip) $false
    }
    if ($state.ready) {
        # put this copy back in the book of ports, in case its folder moved or the book was lost (no change otherwise)
        Port-Step $state.app 'enlist' | Out-Null
        Show-State $state
        Say "Ready. $AppName is set up $($state.app.words); nothing to do."
        Say-Next
        return 0
    }
    if (-not $state.win) { Show-State $state; Say (Next-Words $state); return 2 }

    $app = $state.app
    if (-not $state.appOk) {
        $file = Find-Zip
        $ours = $false
        $joined = $false
        if (-not $file) {
            $file = Join-Pieces
            $ours = [bool]$file
            $joined = [bool]$file
        }
        if (-not $file) {
            $file = Get-Download
            $ours = [bool]$file
        }
        if (-not $file) {
            Say "The ready-built $AppName did not come with this folder, no download address is published, and no zip was given."
            Say "Ask the person who shared Prometheus for $($Release.zip) ($(Size-Words $Release.bytes)) and run: $Me -Zip <where the zip is>"
            Say "Or build it on this PC instead (installs a compiler and libraries, about 10 GB): $Me -FromSource"
            return 1
        }
        Install-Zip $file $ours
        if ($joined) {
            # the pieces stay in the checkout, so the joined copy is not needed once it is unpacked
            Remove-Item -LiteralPath $file -Force -ErrorAction SilentlyContinue
            $dl = Split-Path -Parent $file
            if ((Test-Path -LiteralPath $dl) -and -not (Get-ChildItem -LiteralPath $dl -Force)) { Remove-Item -LiteralPath $dl -Force -ErrorAction SilentlyContinue }
        }
        $app = Find-App
        if (-not $app) { Say 'The app is still not complete after unpacking.'; return 1 }
    }
    $port = Choose-Port $app
    if (-not $port) { return 1 }
    Write-Mcp $app $port
    if (-not (Invoke-Proof $app)) { Say 'Not ready: the proof did not pass.'; return 1 }
    $state = Get-State $false
    Say ''
    if (-not $state.ready) { Show-State $state; Say (Next-Words $state); return 1 }
    Say "Ready. $AppName is set up $($state.app.words)."
    Say-Next
    return 0
}

try { $code = @(Main)[-1] } catch { Say $_.Exception.Message; $code = 1 }
exit $code

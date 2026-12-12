# PPP open-folder helper (พิพัฒนพงศ์การช่าง): opens the Downloads folder in Explorer and selects a file.
# Called by the pppfolder: link from PPP.CNC / PPP.Mass. Only a bare file name is accepted.
param([string]$u)
$n = $u -replace '^pppfolder:(//)?', ''
try { $n = [uri]::UnescapeDataString($n).Trim().TrimEnd('/') } catch { $n = '' }
$dl = (New-Object -ComObject Shell.Application).NameSpace('shell:Downloads').Self.Path
if (-not $dl) { $dl = Join-Path $env:USERPROFILE 'Downloads' }
$ok = $n -and ($n.Length -lt 200) -and ($n -notmatch '[\\/:*?"<>|]') -and ($n -notmatch '\.\.')
if ($ok) {
  $p = Join-Path $dl $n
  if (-not (Test-Path -LiteralPath $p)) {
    # the browser may have saved it as "name (1).ext": take the newest match
    $b = [IO.Path]::GetFileNameWithoutExtension($n); $e = [IO.Path]::GetExtension($n)
    $m = Get-ChildItem -LiteralPath $dl -File | Where-Object { $_.Name.StartsWith($b) -and $_.Extension -eq $e } | Sort-Object LastWriteTime -Descending | Select-Object -First 1
    if ($m) { $p = $m.FullName }
  }
  if (Test-Path -LiteralPath $p) { Start-Process explorer.exe ('/select,"' + $p + '"'); exit }
}
Start-Process explorer.exe ('"' + $dl + '"')

$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot          # always run from the project folder
$env:PGOPTIONS = '-c client_min_messages=warning'
$plotsSha = (Get-FileHash data\AK_CA_Burned_Plot_Data_1983_2016.csv -Algorithm SHA256).Hash
$agcSha   = (Get-FileHash data\AGC_bands_dNBR_1415.csv -Algorithm SHA256).Hash
Get-ChildItem sql\*.sql | Sort-Object Name | ForEach-Object {
    Write-Host "Running $($_.Name)"
    psql -v ON_ERROR_STOP=1 -v "plots_sha=$plotsSha" -v "agc_sha=$agcSha" -f $_.FullName
    if ($LASTEXITCODE -ne 0) { throw "Stopped at $($_.Name)" }
}

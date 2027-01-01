# Save the AI settings as environment variables of the current Windows user.
$ErrorActionPreference = 'Stop'

function Save-Setting($name, $prompt, [switch]$Secret) {
    $has = [Environment]::GetEnvironmentVariable($name, 'User')
    $note = if ($has) { 'Enter = keep the saved one' } else { 'Enter = skip' }
    if ($Secret) {
        $hidden = Read-Host "$prompt ($note)" -AsSecureString
        $value = (New-Object System.Net.NetworkCredential('', $hidden)).Password
    } else {
        $value = Read-Host "$prompt ($note)"
    }
    $value = "$value".Trim()
    if (-not $value) { return }
    [Environment]::SetEnvironmentVariable($name, $value, 'User')
    Write-Host "  $name saved."
}

try {
    Write-Host "These are stored UNENCRYPTED in your Windows user settings."
    Write-Host "Other programs running as you can read them. Nothing is shown while you type a key."
    Write-Host "OpenAI is used when both providers are set. Skip what you do not have."
    Write-Host ""
    Save-Setting 'OPENAI_API_KEY' 'OpenAI API key' -Secret
    Save-Setting 'OPENAI_MODEL' 'OpenAI model (blank = default)'
    Write-Host ""
    Write-Host "General OpenAI-compatible provider: all three are needed."
    Save-Setting 'INFERENCE_API_KEY' 'Inference API key' -Secret
    Save-Setting 'INFERENCE_BASE_URL' 'Inference base URL (https://...)'
    Save-Setting 'INFERENCE_MODEL' 'Inference model name'
    Write-Host ""
    Write-Host "Done. If SecondLook is running, close it and start it again."
} catch {
    Write-Host "Could not save: $_" -ForegroundColor Red
    exit 1
}

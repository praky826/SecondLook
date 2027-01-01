# The settings the AI replies read. Used by the other scripts.
$SecondLookKeys = 'OPENAI_API_KEY', 'OPENAI_MODEL', 'INFERENCE_API_KEY',
    'INFERENCE_BASE_URL', 'INFERENCE_MODEL', 'SECONDLOOK_AI_PROVIDER'

# Pick up values saved by set_keys.bat without signing out of Windows first.
function Import-SecondLookKeys {
    foreach ($name in $SecondLookKeys) {
        if ([Environment]::GetEnvironmentVariable($name, 'Process')) { continue }
        $value = [Environment]::GetEnvironmentVariable($name, 'User')
        if ($value) { [Environment]::SetEnvironmentVariable($name, $value, 'Process') }
    }
}

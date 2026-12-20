param(
  [Parameter(Mandatory = $true)][string]$TextoPath,
  [Parameter(Mandatory = $true)][string]$Salida
)

Add-Type -AssemblyName System.Speech
$sintetizador = New-Object System.Speech.Synthesis.SpeechSynthesizer
try {
  $voces = @($sintetizador.GetInstalledVoices() | ForEach-Object { $_.VoiceInfo.Name })
  if ($voces -contains 'Microsoft Helena Desktop') {
    $sintetizador.SelectVoice('Microsoft Helena Desktop')
  } elseif ($voces -contains 'Microsoft Zira Desktop') {
    $sintetizador.SelectVoice('Microsoft Zira Desktop')
  } elseif ($voces | Where-Object { $_ -match 'Helena' }) {
    $sintetizador.SelectVoice(($voces | Where-Object { $_ -match 'Helena' } | Select-Object -First 1))
  }
  $sintetizador.Rate = 0
  $sintetizador.Volume = 100
  $texto = [System.IO.File]::ReadAllText($TextoPath, [System.Text.Encoding]::UTF8)
  $sintetizador.SetOutputToWaveFile($Salida)
  $sintetizador.Speak($texto)
} finally {
  $sintetizador.Dispose()
}

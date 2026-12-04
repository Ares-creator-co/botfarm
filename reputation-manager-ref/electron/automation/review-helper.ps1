# Monster — review console helper.
#
# A small window that sits beside the browser: it shows the account being used,
# keeps the review text on screen to paste, and regex-reads the mailbox for the
# site's verification code, copying it to the clipboard. No CMD, no typing.
param(
  [string]$Title = 'Monster — review helper',
  [string]$Mode = 'trustpilot',
  [string]$Platform = 'Trustpilot',
  [string]$Email = '',
  [string]$Password = '',
  [string]$ImapPassword = '',
  [string]$TargetUrl = '',
  [string]$ApiBase = 'http://127.0.0.1:47610',
  [string]$RunId = '',
  [string]$ReviewTitle = '',
  [string]$ReviewText = '',
  [string]$Rating = '5'
)

Add-Type -AssemblyName System.Windows.Forms, System.Drawing, System.Web
[System.Windows.Forms.Application]::EnableVisualStyles()
$ErrorActionPreference = 'Stop'

function Invoke-Json([string]$Url, [string]$Method = 'GET', $Body = $null) {
  $p = @{ Uri = $Url; Method = $Method; TimeoutSec = 45; UseBasicParsing = $true }
  if ($Body) { $p.Body = $Body; $p.ContentType = 'application/json' }
  return Invoke-RestMethod @p
}

$font = New-Object System.Drawing.Font('Segoe UI', 10)
$fontSmall = New-Object System.Drawing.Font('Segoe UI', 9)
$bg = [System.Drawing.Color]::FromArgb(22, 24, 30)
$fg = [System.Drawing.Color]::FromArgb(232, 234, 238)
$muted = [System.Drawing.Color]::FromArgb(154, 161, 173)
$accent = [System.Drawing.Color]::FromArgb(92, 124, 250)

$f = New-Object System.Windows.Forms.Form
$f.Text = $Title
$f.Size = New-Object System.Drawing.Size(520, 620)
$f.StartPosition = 'CenterScreen'
$f.BackColor = $bg
$f.ForeColor = $fg
$f.Font = $font
$f.TopMost = $true
$f.MaximizeBox = $false

function New-Label($text, $y, $size = 10, $color = $fg, $height = 22) {
  $l = New-Object System.Windows.Forms.Label
  $l.Text = $text
  $l.Location = New-Object System.Drawing.Point(20, $y)
  $l.Size = New-Object System.Drawing.Size(465, $height)
  $l.Font = New-Object System.Drawing.Font('Segoe UI', $size)
  $l.ForeColor = $color
  return $l
}

$f.Controls.Add((New-Label 'Sign in to the browser with this mail.com account' 16 9 $muted))

$emailBox = New-Object System.Windows.Forms.TextBox
$emailBox.Text = $Email
$emailBox.ReadOnly = $true
$emailBox.Location = New-Object System.Drawing.Point(20, 40)
$emailBox.Size = New-Object System.Drawing.Size(330, 26)
$f.Controls.Add($emailBox)

$copyEmail = New-Object System.Windows.Forms.Button
$copyEmail.Text = 'Copy email'
$copyEmail.Location = New-Object System.Drawing.Point(358, 39)
$copyEmail.Size = New-Object System.Drawing.Size(127, 28)
$copyEmail.FlatStyle = 'Flat'
$copyEmail.BackColor = [System.Drawing.Color]::FromArgb(34, 39, 51)
$copyEmail.ForeColor = $fg
$copyEmail.Add_Click({ [System.Windows.Forms.Clipboard]::SetText($emailBox.Text) })
$f.Controls.Add($copyEmail)

$passBox = New-Object System.Windows.Forms.TextBox
$passBox.Text = $Password
$passBox.Location = New-Object System.Drawing.Point(20, 74)
$passBox.Size = New-Object System.Drawing.Size(330, 26)
$passBox.UseSystemPasswordChar = $true
$f.Controls.Add($passBox)

$copyPass = New-Object System.Windows.Forms.Button
$copyPass.Text = 'Copy password'
$copyPass.Location = New-Object System.Drawing.Point(358, 73)
$copyPass.Size = New-Object System.Drawing.Size(127, 28)
$copyPass.FlatStyle = 'Flat'
$copyPass.BackColor = [System.Drawing.Color]::FromArgb(34, 39, 51)
$copyPass.ForeColor = $fg
$copyPass.Add_Click({ [System.Windows.Forms.Clipboard]::SetText($passBox.Text) })
$f.Controls.Add($copyPass)

$f.Controls.Add((New-Label ('Planned review' + $(if ($Rating) { " · $Rating★" } else { '' })) 116 9 $muted))

$titleBox = New-Object System.Windows.Forms.TextBox
$titleBox.Text = $ReviewTitle
$titleBox.ReadOnly = $true
$titleBox.Location = New-Object System.Drawing.Point(20, 140)
$titleBox.Size = New-Object System.Drawing.Size(465, 26)
$f.Controls.Add($titleBox)

$bodyBox = New-Object System.Windows.Forms.TextBox
$bodyBox.Text = $ReviewText
$bodyBox.Multiline = $true
$bodyBox.ScrollBars = 'Vertical'
$bodyBox.Location = New-Object System.Drawing.Point(20, 172)
$bodyBox.Size = New-Object System.Drawing.Size(465, 140)
$f.Controls.Add($bodyBox)

$copyReview = New-Object System.Windows.Forms.Button
$copyReview.Text = 'Copy review text'
$copyReview.Location = New-Object System.Drawing.Point(20, 320)
$copyReview.Size = New-Object System.Drawing.Size(465, 32)
$copyReview.FlatStyle = 'Flat'
$copyReview.BackColor = [System.Drawing.Color]::FromArgb(34, 39, 51)
$copyReview.ForeColor = $fg
$copyReview.Add_Click({ [System.Windows.Forms.Clipboard]::SetText($bodyBox.Text) })
$f.Controls.Add($copyReview)

$openSite = $null
if ($TargetUrl) {
  $openSite = New-Object System.Windows.Forms.Button
  $openSite.Text = "Open $Platform page"
  $openSite.Location = New-Object System.Drawing.Point(20, 358)
  $openSite.Size = New-Object System.Drawing.Size(465, 32)
  $openSite.FlatStyle = 'Flat'
  $openSite.BackColor = $accent
  $openSite.ForeColor = [System.Drawing.Color]::White
  $openSite.Add_Click({ if ($TargetUrl) { Start-Process $TargetUrl } })
  $f.Controls.Add($openSite)
}

$f.Controls.Add((New-Label 'Verification code' 404 9 $muted))

$otpBox = New-Object System.Windows.Forms.TextBox
$otpBox.Location = New-Object System.Drawing.Point(20, 428)
$otpBox.Size = New-Object System.Drawing.Size(330, 30)
$otpBox.Font = New-Object System.Drawing.Font('Consolas', 16)
$f.Controls.Add($otpBox)

$waitBtn = New-Object System.Windows.Forms.Button
$waitBtn.Text = 'Find code'
$waitBtn.Location = New-Object System.Drawing.Point(358, 427)
$waitBtn.Size = New-Object System.Drawing.Size(127, 32)
$waitBtn.FlatStyle = 'Flat'
$waitBtn.BackColor = [System.Drawing.Color]::FromArgb(34, 39, 51)
$waitBtn.ForeColor = $fg
$f.Controls.Add($waitBtn)

$status = New-Label 'Waiting for an action…' 468 9 $muted 40
$f.Controls.Add($status)

$doneBtn = New-Object System.Windows.Forms.Button
$doneBtn.Text = 'Mark as posted'
$doneBtn.Location = New-Object System.Drawing.Point(20, 520)
$doneBtn.Size = New-Object System.Drawing.Size(230, 36)
$doneBtn.BackColor = [System.Drawing.Color]::FromArgb(47, 158, 68)
$doneBtn.ForeColor = [System.Drawing.Color]::White
$doneBtn.FlatStyle = 'Flat'
$f.Controls.Add($doneBtn)

$skipBtn = New-Object System.Windows.Forms.Button
$skipBtn.Text = 'Skip this one'
$skipBtn.Location = New-Object System.Drawing.Point(255, 520)
$skipBtn.Size = New-Object System.Drawing.Size(230, 36)
$skipBtn.FlatStyle = 'Flat'
$skipBtn.BackColor = [System.Drawing.Color]::FromArgb(34, 39, 51)
$skipBtn.ForeColor = $fg
$f.Controls.Add($skipBtn)

$script:lastCode = ''
$script:polling = $false

function Set-Status([string]$text, [bool]$good = $false) {
  $status.Text = $text
  $status.ForeColor = if ($good) { [System.Drawing.Color]::FromArgb(105, 219, 124) } else { $muted }
  [System.Windows.Forms.Application]::DoEvents()
}

function Get-Otp {
  try {
    $resp = Invoke-Json "$ApiBase/otp" 'POST' (@{ mailboxId = $Email } | ConvertTo-Json -Compress)
    if ($resp.code) {
      $otpBox.Text = $resp.code
      [System.Windows.Forms.Clipboard]::SetText($resp.code)
      Set-Status "Code $($resp.code) copied to clipboard. Paste it into $Platform." $true
      return $true
    }
  } catch {
    Set-Status "Mailbox read failed: $($_.Exception.Message)"
  }
  return $false
}

$waitBtn.Add_Click({
  $script:polling = $true
  $deadline = (Get-Date).AddMinutes(3)
  Set-Status "Watching the inbox for a $Platform code…"
  while ($script:polling -and (Get-Date) -lt $deadline) {
    if (Get-Otp) { $script:polling = $false; break }
    Start-Sleep -Seconds 6
    [System.Windows.Forms.Application]::DoEvents()
  }
  if ($script:polling) { $script:polling = $false; Set-Status 'No code arrived in 3 minutes. Press "Find code" to retry.' }
})

$doneBtn.Add_Click({
  if ($RunId) {
    try { Invoke-Json "$ApiBase/complete" 'POST' (@{ runId = $RunId; notes = 'Confirmed in helper' } | ConvertTo-Json -Compress) | Out-Null } catch {
      Set-Status "Could not mark this review posted: $($_.Exception.Message)"
      return
    }
  } else {
    Set-Status 'No review is loaded.'
    return
  }
  Set-Status 'Marked as posted. Loading the next account and its assigned profile…' $true
  Start-Sleep -Milliseconds 700
  $next = $null
  try { $next = Invoke-Json "$ApiBase/next" } catch {
    Set-Status "Next account could not open: $($_.Exception.Message)"
    return
  }
  if ($next -and $next.run) {
    $script:RunId = $next.run.id
    $RunId = $next.run.id
    $Email = $next.mailbox.address
    $Password = $next.mailbox.password
    $passBox.Text = $Password
    $emailBox.Text = $Email
    $Platform = $next.campaign.platform
    $TargetUrl = $next.campaign.targetUrl
    if ($next.campaign -and $next.campaign.requiresTitle -eq $false) {
      $titleBox.Text = 'Google has no review title — paste the body only'
    } else {
      $titleBox.Text = $next.run.title
    }
    $bodyBox.Text = $next.run.text
    $otpBox.Clear()
    Set-Status "Next review loaded for $Email. Open its assigned profile, paste, and use Find code."
  } else {
    Set-Status 'Nothing else is queued right now. You can close this window.'
  }
})

$skipBtn.Add_Click({
  if ($RunId) {
    try { Invoke-Json "$ApiBase/skip" 'POST' (@{ runId = $RunId; reason = 'Skipped in helper' } | ConvertTo-Json -Compress) | Out-Null } catch { }
  }
  Set-Status 'Skipped.'
})

# On open: prompt the email back from the API when started without one.
if (-not $Email) { Set-Status 'Dashboard launched: waiting for its queue. Use the dashboard "Open helper" button.' }

[void]$f.ShowDialog()

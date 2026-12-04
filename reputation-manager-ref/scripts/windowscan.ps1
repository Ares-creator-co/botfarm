Add-Type -AssemblyName System.Drawing
Add-Type @'
using System;
using System.Text;
using System.Runtime.InteropServices;
using System.Collections.Generic;
public class WinScan {
  public delegate bool Cb(IntPtr h, IntPtr l);
  [DllImport("user32.dll")] public static extern bool EnumWindows(Cb c, IntPtr l);
  [DllImport("user32.dll")] public static extern int GetWindowText(IntPtr h, StringBuilder s, int n);
  [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr h);
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out R r);
  [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr h, IntPtr dc, uint flags);
  public struct R { public int L, T, Rt, B; }
  public static List<IntPtr> Find(string needle) {
    var found = new List<IntPtr>();
    EnumWindows((h, l) => {
      var sb = new StringBuilder(300);
      GetWindowText(h, sb, 300);
      if (sb.ToString().Contains(needle)) found.Add(h);
      return true;
    }, IntPtr.Zero);
    return found;
  }
}
'@

$handles = [WinScan]::Find('Monster')
"handles: " + $handles.Count
foreach ($h in $handles) {
  $sb = New-Object System.Text.StringBuilder 300
  [WinScan]::GetWindowText($h, $sb, 300) | Out-Null
  $vis = [WinScan]::IsWindowVisible($h)
  "title='$sb' visible=$vis"
  $r = New-Object WinScan+R
  [WinScan]::GetWindowRect($h, [ref]$r) | Out-Null
  "rect $($r.L),$($r.T) $($r.Rt - $r.L)x$($r.B - $r.T)"
  $w = $r.Rt - $r.L; $ht = $r.B - $r.T
  if ($w -gt 100 -and $ht -gt 100) {
    $bmp = New-Object System.Drawing.Bitmap $w, $ht
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $dc = $g.GetHdc()
    [WinScan]::PrintWindow($h, $dc, 2) | Out-Null
    $g.ReleaseHdc($dc)
    $bmp.Save("C:\Users\leokk\Desktop\win-$h.png")
    "saved win-$h.png"
  }
}

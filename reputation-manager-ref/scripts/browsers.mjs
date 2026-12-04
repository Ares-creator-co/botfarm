// Checks the installed-browser resolution without needing Octo signed in.
process.env.NODE_ENV = 'test'
const path = await import('node:path')
const fs = await import('node:fs')
const roots = [process.env.LOCALAPPDATA || '', process.env.ProgramFiles || '', process.env['ProgramFiles(x86)'] || '']
const tools = [['Octo Browser', [['Programs','Octo Browser','Octo Browser.exe'],['Octo Browser','Octo Browser.exe']]],['Dolphin Anty',[['Programs','Dolphin Anty','Dolphin Anty.exe'],['Dolphin Anty','Dolphin Anty.exe']]]]
let any = ''
for (const [name, dirs] of tools) {
  let found = ''
  for (const root of roots) for (const p of dirs) { const f = path.join(root, ...p); if (!found && fs.existsSync(f)) found = f }
  console.log((found ? 'FOUND ' : 'missing').padEnd(8), name.padEnd(16), found)
  if (found && !any) any = found
}
console.log('\nfallback pick:', any || '(none — nothing installed)')

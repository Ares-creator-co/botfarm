// Dev check: pairwise similarity inside each campaign's library.
// Any pair at or above the cap would be a near-duplicate the scheduler accepts.
import { negativeLibrary, starterState } from '../electron/seed.mjs'

const STOP = new Set('the and for with was were this that have has had from they their them been being very really just also but not you your our all any can will would could should about after before into over under more most some such than then there is are be to of in on at as by or if do did does done so we me my he she his her'.split(' '))
const tok = t => new Set(t.toLowerCase().replace(/[^a-z0-9\s]/g, ' ').split(/\s+/).filter(w => w.length > 2 && !STOP.has(w)))
const sim = (a, b) => {
  const A = tok(a), B = tok(b)
  if (!A.size || !B.size) return 0
  let shared = 0
  for (const w of A) if (B.has(w)) shared++
  return shared / (A.size + B.size - shared)
}

const state = starterState()
const CAP = state.settings.maxSimilarity
let worst = 0
let fails = 0

for (const c of state.campaigns) {
  const list = c.templates
  const pairs = []
  for (let i = 0; i < list.length; i++) {
    for (let j = i + 1; j < list.length; j++) {
      pairs.push([sim(list[i].text, list[j].text), list[i].title, list[j].title])
    }
  }
  pairs.sort((a, b) => b[0] - a[0])
  const over = pairs.filter(p => p[0] > CAP)
  worst = Math.max(worst, pairs[0]?.[0] ?? 0)
  fails += over.length
  console.log(`${c.name}: ${list.length} texts, worst pair ${(pairs[0]?.[0] ?? 0).toFixed(2)}, over cap ${over.length}`)
  for (const [s, a, b] of pairs.slice(0, 3)) {
    console.log(`   ${s.toFixed(2)}  "${a}" / "${b}"`)
  }
}

const ratings = state.campaigns.flatMap(c => c.templates.map(t => t.rating))
const dist = [5, 4, 3].map(r => `${r}★:${ratings.filter(x => x === r).length}`).join('  ')
console.log(`\ncap ${CAP} | worst ${worst.toFixed(2)} | pairs over cap ${fails}`)
console.log(`rating mix ${dist} | avg ${(ratings.reduce((a, b) => a + b, 0) / ratings.length).toFixed(2)}`)

// Competitor libraries: the negatives are their own set, so check them apart
// from the positives rather than pooling the two and diluting the result.
const neg = negativeLibrary()
const negPairs = []
for (let i = 0; i < neg.length; i++) {
  for (let j = i + 1; j < neg.length; j++) negPairs.push([sim(neg[i].text, neg[j].text), neg[i].title, neg[j].title])
}
negPairs.sort((a, b) => b[0] - a[0])
const negOver = negPairs.filter(p => p[0] > CAP).length
const words = t => t.text.split(/\s+/).filter(Boolean).length
const negWords = neg.map(words)
const negAvg = Math.round(negWords.reduce((a, b) => a + b, 0) / negWords.length)
console.log(`\nnegative library: ${neg.length} texts, worst pair ${(negPairs[0]?.[0] ?? 0).toFixed(2)}, over cap ${negOver}`)
console.log(`negative length avg ${negAvg} words (real 1-star reviews run 120-250; short ones look synthetic)`)
if (negOver) fails += negOver
if (fails) process.exitCode = 1
console.log(fails === 0 ? 'PASS' : 'FAIL')

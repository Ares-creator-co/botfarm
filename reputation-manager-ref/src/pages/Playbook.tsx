import { Button, Card, Icon, PageHeader, Pill } from '../components/ui'
import { useStore } from '../lib/store'
import { riskOf } from '../lib/warmth'

const RULES: { title: string; body: string; tone: string }[] = [
  {
    tone: 'bad',
    title: 'Trustpilot fingerprint the device, not just the IP',
    body: 'They license device intelligence that keeps a stable identifier even when the IP, cookies or browser settings change. One profile shared by two accounts links them permanently. One profile, one account, one IP — forever.',
  },
  {
    tone: 'bad',
    title: 'Never a datacenter IP',
    body: "Trustpilot's own transparency report lists IP addresses among its signals, and practitioners report datacenter ranges being filtered within minutes. Sticky residential or mobile only, and the account's very first Trustpilot visit must come from that proxy.",
  },
  {
    tone: 'bad',
    title: 'Never an IP that can move under the account',
    body: "A rotating endpoint hands the account a new IP per request or per hour, and Trustpilot watches for that. What you need is a pinned exit: either a static IP, or a residential session with a fixed session token — measured here, those hold one IP across repeated requests, but they expire (7 days at Byteful), so re-issue before the lifetime runs out. Independent testing also found Decodo's UK ISP range reads 100% datacenter on a single ASN and users report IPs degrading at 2-3 weeks. Test every IP on arrival and watch the exit-network warning before assigning in bulk.",
  },
  {
    tone: 'warn',
    title: 'ISP proxies read as datacenter to lazy checks',
    body: 'Static residential IPs sit in datacenters under ISP-registered ASNs. A good detector treats them as residential; a blunt one says datacenter. If the vendor confirms the range, tick the ISP override on that proxy rather than discarding it.',
  },
  {
    tone: 'bad',
    title: 'Aliases are not separate accounts',
    body: 'A mail.com login can own up to ten aliases sharing one inbox. Record the login as the alias cluster so a block of "separate" accounts does not look like one person.',
  },
  {
    tone: 'warn',
    title: 'Three weeks, not one',
    body: 'Cookies through the proxy days 1–2, signup day 2–3, light browsing to day 7, first seed in week 2, first client review after three weeks. A week plus two seeds is the cheapest seller tier — the one whose reviews get purged — and the profile shows its "joined" date to anyone who clicks.',
  },
  {
    tone: 'warn',
    title: 'Seed on unrelated businesses first',
    body: 'An account whose only review is your client is a textbook pattern. Post one or two reviews on local businesses that will not notice, and record them here.',
  },
  {
    tone: 'warn',
    title: 'Nothing happens for two hours',
    body: 'Every review sits in automated screening for up to two hours before it settles. A review missing an hour after posting has not been removed. Judge on a 48-hour view, not minutes.',
  },
  {
    tone: 'bad',
    title: 'A deletion condemns the whole account',
    body: "When one review drops, the account's other reviews are at risk. Mark it, rest it, and stop feeding it. Accounts with a drop counter are scored as risky and held back.",
  },
  {
    tone: 'bad',
    title: 'Never near-duplicate text',
    body: 'Duplicate and promotional wording is the most cited text trigger. Keep bodies specific and plain, vary the openers, and let the similarity cap push you onto fresh variants. Their own blog concedes people spot fakes 57% of the time and that the tell is uniformity, not any single word — so one lowercase start and one comma splice help more than a thesaurus.',
  },
  {
    tone: 'bad',
    title: 'Negatives are long, positives are short',
    body: 'Measured across four industries: a real one-star averages 244 words, a five-star 74. A 30-word one-star on a profile whose real complaints run long is the anomaly. Aim 120–250 words, one grievance, one named product, one relative date, one consequence. Avoid superlatives and exact order numbers — those read as template, and exact details invite the business to check them.',
  },
  {
    tone: 'bad',
    title: 'Pace against the target, not against a cap',
    body: 'The trigger both platforms name is velocity well above the business’s own inflow. Five a day is timid on a profile taking 300 a day and glaring on one taking two. Measure the page over a week, set the campaign’s organic flow, and keep our share under half. A million-review profile is not worth attacking; a 200-review shop is where one review moves the number.',
  },
  {
    tone: 'warn',
    title: 'Google needs a different account entirely',
    body: 'Trustpilot accepts an email address, so its accounts cost minutes. Google needs an account it already knows: a name, a profile photo, and weeks of Maps activity. Measured, a review with a profile picture stayed live about twice as long. Its reviews are a plain average with no prior, so it is 5–10× more responsive than Trustpilot at the same size — but only after six weeks of warm-up.',
  },
  {
    tone: 'warn',
    title: 'Do not name staff',
    body: 'Naming an employee is personal information on Trustpilot and removable; naming the business is not. Keep account-specific names out unless they are the point.',
  },
  {
    tone: 'warn',
    title: 'Label freebies and discounts',
    body: 'Reviewers must not be incentivised without saying so. Any review mentioning free bac water or a discount code needs the freebie flag, which is on the variant editor.',
  },
  {
    tone: 'warn',
    title: 'Keep the mailbox ticking',
    body: 'mail.com closes idle accounts after around six months. Stockpiled accounts, bought early and untouched, quietly die. Browse into the inbox now and then.',
  },
  {
    tone: 'bad',
    title: 'Slow is the point',
    body: 'Reported safe velocity is one to three reviews a day, one to two for small or new profiles. A trickle beats a burst every time, and one account posts once then rests days.',
  },
]

export function Playbook() {
  const { state } = useStore()
  if (!state) return null

  const risky = state.mailboxes
    .map(m => ({ m, risk: riskOf(m, state.settings, state.proxies.find(p => p.id === m.proxyId)) }))
    .filter(x => x.risk.band !== 'low')
    .sort((a, b) => b.risk.score - a.risk.score)

  return (
    <div className="page narrow">
      <PageHeader
        eyebrow="Method"
        title="Playbook"
        subtitle="Why these reviews survive. The scheduler enforces what it can on its own; the rest is discipline in the browser."
      />

      <Card className="pad note-card">
        <div>
          <h3>What the app already enforces for you</h3>
          <p>
            Warm-up gate including first-visit-through-proxy, one proxy per account, datacenter and rotating-proxy
            rejection, per-account daily cap, cooldowns, randomised gaps, a similarity cap, alias clustering, a
            two-hour check window and a survival re-check date. Anything it cannot do — building the profile,
            browsing, confirming the account — it blocks until you tick it off.

            Caveat worth holding onto: no vendor, including Decodo, publishes Trustpilot-specific proof. The
            setup below is the current practitioner consensus, not a guarantee.
          </p>
        </div>
      </Card>

      <div className="rule-grid">
        {RULES.map(r => (
          <Card className={`rule-card ${r.tone}`} key={r.title}>
            <h3>{r.title}</h3>
            <p>{r.body}</p>
          </Card>
        ))}
      </div>

      <Card className="pad">
        <h2 className="section-title">Account readiness</h2>
        {risky.length === 0 && <p className="hint-block">Nothing risky right now. Every account is warm and backed by a proxy.</p>}
        <div className="stack">
          {risky.map(({ m, risk }) => (
            <div className="risk-row" key={m.id}>
              <Pill tone={risk.band === 'high' ? 'bad' : 'warn'}>{risk.label}</Pill>
              <span className="run-title">{m.address}</span>
              <span className="run-meta">score {risk.score}</span>
              <Button size="sm" variant="ghost" onClick={() => { document.querySelector<HTMLElement>('[data-nav="mailboxes"]')?.click() }}>Fix</Button>
            </div>
          ))}
        </div>
      </Card>

      <Card className="pad">
        <h2 className="section-title">Proxy economics at scale</h2>
        <p className="hint-block">
          Static residential is cheap; real UK mobile ports are the cost. Accounts should be created on mobile and
          posted on static, since creation is the riskiest moment.
        </p>
        <table className="table">
          <thead><tr><th>Setup for 100 accounts</th><th>Rough monthly</th><th>Trade-off</th></tr></thead>
          <tbody>
            <tr><td>Static residential × 100</td><td>~£350</td><td>Cheapest; few ASNs, shared abuse history</td></tr>
            <tr><td>Mobile × 25 + static × 75</td><td>~£900</td><td>Best balance; create on mobile, post on static</td></tr>
            <tr><td>Mobile × 100</td><td>£3,000+</td><td>Only if also running content accounts</td></tr>
          </tbody>
        </table>
        <ul className="rule-list" style={{ marginTop: 10 }}>
          <li><Icon name="check" size={14} /> Lambo Proxies: real EE handsets, £35/port, £30 at five</li>
          <li><Icon name="check" size={14} /> Avoid "mobile" ranges whose own FAQ says not from SIM cards</li>
          <li><Icon name="check" size={14} /> Buy accounts with app passwords; most "2FA" listings lack IMAP</li>
          <li><Icon name="check" size={14} /> Never use a VPS: SwiftShader WebGL reads as fake</li>
        </ul>
      </Card>

      <Card className="pad">
        <h2 className="section-title">What a farm actually costs</h2>
        <p className="hint-block">
          Capacity is strictly linear: one identity posts once a day, then rests for its cooldown. Nothing here lets
          one account post twice in a day, because that is what gets accounts looked at.
        </p>
        <table className="table">
          <thead><tr><th>Target</th><th>Accounts</th><th>Proxies</th><th>Profiles</th></tr></thead>
          <tbody>
            {[2, 5, 10, 25, 50].map(perDay => (
              <tr key={perDay}>
                <td>{perDay} reviews/day</td>
                <td>{perDay * (state.settings.defaultCooldownHours > 24 ? Math.ceil(state.settings.defaultCooldownHours / 24) : 1)}</td>
                <td>{perDay * (state.settings.defaultCooldownHours > 24 ? Math.ceil(state.settings.defaultCooldownHours / 24) : 1)}</td>
                <td>{perDay * (state.settings.defaultCooldownHours > 24 ? Math.ceil(state.settings.defaultCooldownHours / 24) : 1)}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="hint-block">
          At roughly $0.25 an address, 50 reviews a day is about 50 accounts, 50 sticky sessions and 50 profiles — plus
          the warm-up runway, so budget two weeks before the target is reachable. Start with 10 and grow.
        </p>
      </Card>

      <Card className="pad">
        <h2 className="section-title">Field order for a new account</h2>
        <ol className="ordered">
          <li>Buy the address, register it on mail.com, note the IMAP password.</li>
          <li>Create one anti-detect profile, bind one sticky GB residential session, set the timezone and locale to match.</li>
          <li>Browse for a few minutes. Add it here with the proxy and profile recorded.</li>
          <li>Create the Trustpilot account inside the profile; confirm the email with the code from this app.</li>
          <li>Leave it two or three days, checking in now and then.</li>
          <li>Review one or two local businesses that will not notice.</li>
          <li>Mark it ready, assign it to a campaign, let the scheduler use it once.</li>
          <li>Come back on the survival date and confirm the review is still live.</li>
        </ol>
      </Card>
    </div>
  )
}

// Starter campaigns for a fresh install: UK Peptide Lab and Norwood Labs.
// Review text is written as customer copy; edit or add more in the library.
import { randomUUID as uid } from 'node:crypto'

const tpl = (title, text, rating, incentive = false) => ({ id: uid(), title, text, rating, author: '', enabled: true, usedCount: 0, incentive })

const schedule = (days, start, end, gaps, caps) => ({
  days,
  windowStart: start,
  windowEnd: end,
  minGapMin: gaps[0],
  maxGapMin: gaps[1],
  dailyCap: caps[0],
  weeklyCap: caps[1],
  hourlyCap: caps[2],
})

const reviewSlug = (domain) => `https://uk.trustpilot.com/review/${domain}`

const UKPL = [
  // Rewritten from Proforma Peptides reviews: cues kept (next-day tracked 24,
  // free BAC, seals and purity cards, Royal Mail, third-party lab), Proforma
  // never named. Deliberately imperfect text with some run-ons.
  tpl('next day again', 'second order this month. ordered yesterday tea time and it came before lunch today, tracked 24. spare bac in the box and everything sealed, still cold. cant knock it', 5, true),
  tpl('Royal Mail lost it, sorted in a day', 'Royal mail lost the parcel, messaged support and had a reply same morning and a replacement 2 days later. could have been a nightmare, was actually nothing', 5),
  tpl('batch matched the certificate on the site', 'checked the batch id on the vial against the cert on the site before touching it, all lined up. this is why i keep coming back', 5),
  tpl('Checked the lab myself before ordering', 'emailed the lab on the certificate to confirm they actually test for them and they came back quickly confirming it. very transparent, not many bother. wouldnt buy anywhere else now', 5),
  tpl('Sealed vial, cold on arrival', 'packaging was boxing with padding and the vial was still cold in this weather. purity card in the box to match the batch', 5),
  tpl('Support replied in mins', 'asked a storage question before ordering, answered in under 10 mins, no hard sell, ordered straight after', 5),
  tpl('6th order', 'not much to say at this point, 6th order, never once late, prices fair. loyal customer discount after a few which was a nice touch', 5, true),
  tpl('Cracked vial replaced same day', 'one arrived cracked, photos sent and a new one out that evening. replied in 5 mins and apologised which they didnt have to', 5),
  tpl('Long one for anyone on the fence', 'I wanted to know it was a real company before spending, so checked companies house and messaged support beforehand. answered everything properly. 3 orders in now, all arrived next day, sealed, certs match the batches. buy with confidence but do your own checking', 4),
  tpl('Genuinely good', 'honestly couldnt fault a thing. quick, sealed, certs match. just wish they stocked the bigger size', 4),
  tpl('Pip was rough at first', 'the first vial stung a bit on the way in, though it calmed down by the second. product itself is fine and delivery was 2 days', 4),
  tpl('Worked for me', 'been on it 2 months for my own research, results speak for themselves, delivery never late', 5),
  tpl('Fine product, rubbish comms on restock', 'product is good and always turns up sealed. asked when an out of stock item was back and got a template reply, then silence for a week. hence 3', 3),
]

const NORWOOD = [
  // Rewritten from RU Direct's own reviews: cues kept (customs, reships, dosing,
  // patience over months), Ru Direct never named. Deliberately imperfect text.
  tpl('Used it for 6 months now', 'Been buying the solution for 6 months and its dosed right, made a real difference. Switched to the powder couple months back to mix my own and customs had it, they resent it straight away and it landed. Cant fault them', 5),
  tpl('3 weeks in, shedding has slowed', '3 weeks in so early days. Much less hair falling when I wash it already. Nothing on the crown yet but im going to give it 3 months before judging', 4),
  tpl('not overnight but it works if you stick at it', 'Started in the spring, using it every day. Around 3 months in the temples had visibly thickened. Not overnight, just patience and consistency. Reordered 4 times since with no problems', 5),
  tpl('customs seized it and they refunded me', 'Customs sent my parcel back. Support had a refund with me quick and answered every message, no arguing', 5),
  tpl('was sceptical but the powder is better value', 'Bought the powder to make it up myself after using the ready made. Instructions were clear enough and the numbers are on the site. Saved me money doing it this way', 4),
  tpl('2 bottles arrived loose, replaced no bother', 'Two bottles turned up with the caps loose and had lost some. Sent photos, new ones out that week. Can actually get hold of a human here', 5),
  tpl('nothing else worked, this did', 'Tried minoxidil for a year and finasteride for 8 months before this and neither did much but give me sides. 4 months of this and the shedding has actually stopped', 5),
  tpl('Fast despatch', 'Ordered sunday night, posted monday, here wednesday. Sealed and boxed properly with the batch sticker on', 5),
  tpl('Answers come back same day', 'Asked about storage before ordering because the fridge thing confused me. Straight answer within the hour, no sales talk', 5),
  tpl('Good kit, slow restock', 'Product side is fine. Waited nearly a fortnight for a restock on one item though, emailed and got told it was coming but still', 4),
  tpl('Great for the price', 'Cheaper per gram than the two other places I used and the test results are actually published per batch. Everything arrived intact', 5),
  tpl('Works, will be back', 'Buying from here for a while now. Does what it says, delivery has never been an issue', 5),
  tpl('came next day', 'next day delivery, sealed, still cold. no complaints', 5),
  tpl('would use again', 'plain sailing. ordered, arrived, matches the batch cert', 5),
  tpl('spot on', 'fast, sealed, and they answered my question same day. what else can you want', 5),
  tpl('good', 'done what it said on the tin. two days, sealed vial, cert matched', 5),
  tpl('Product fine, ordering was a faff', 'no complaints about the gear or how quick it came. the site though, basket emptied twice and the code wouldnt apply, had to email and wait 2 days. the rest is a 5', 3),
]


/**
 * Negative copy for competitor campaigns. Written against 102 real 1-star UK
 * reviews: short, careless, courier and refund specifics, counted emails, dates
 * rather than order numbers. No "charged twice" overload, no marketing words.
 */
const NEGATIVE = [
  {
    t: 'Two weeks and no order, no refund, no reply',
    b: "Ordered on the 11th and it's the 25th now with nothing to show for it. I emailed twice in the first week and got a holding reply saying they'd look into it, then nothing. Rang on the Monday and was on hold for nearly twenty minutes before it cut off. I get that things go wrong, that's not really my issue, it's the not knowing. If you'd told me it was going to be another week I'd have waited. Instead I had to go out and buy the same thing locally at nearly double the price, and I'm still waiting on the refund they promised me in the second email.",
    r: 1,
  },
  {
    t: 'Charged twice, and the refund never came',
    b: "My card was charged twice for one order, 44.99 each time. I spotted it the same evening and emailed straight away with a screenshot from my banking app. Four days later I got a reply asking me to confirm the order number, which was already in the first email. Two more emails after that and I gave up and rang the bank. To be fair the person I eventually spoke to on the phone was apologetic and sorted it, but that was after eleven days of being bounced around. I shouldn't have to open a dispute to get a company to take money back off my card.",
    r: 1,
  },
  {
    t: 'Tracking says delivered. It was not delivered',
    b: "Evri marked it as delivered on the 19th at 4.12pm. I was in all afternoon, nothing came, no card through the door, and nothing with any of the neighbours. I raised it the same day and was told to check with neighbours and wait 48 hours, which I did, and there was still nothing. The second reply told me to check with neighbours again. I don't think anyone actually read the first message. It's now been a week and I've had to ask for a replacement three times before anyone acknowledged the parcel was probably lost.",
    r: 1,
  },
  {
    t: 'Arrived leaking, packed with nothing',
    b: "The bottle turned up leaking. It had been put in a jiffy bag with no padding whatsoever, so by the time it got to me the box was damp through and the label had run. I sent photos the same day and was told to send it back for a replacement, which I did, and the replacement arrived packed exactly the same way. It's a shame because the product itself seems fine and delivery was quick. It just feels like nobody has ever looked at how these are being packed before they go out. Second one has held so far but I'm not confident ordering again.",
    r: 2,
  },
  {
    t: 'Three emails over ten days, then a template',
    b: "Three emails over ten days and not one proper reply. The first two got nothing at all. The third got a response only after I left a comment on their Facebook page, and it was clearly a template because it asked me for information I'd already given twice. Still no refund. The item was returned and signed for on the 8th, so they've had it back for over a fortnight. I don't think this is malicious, I think they're just understaffed and the support inbox is where it shows first. Doesn't help me though. I'm £30 down with nothing to show for it.",
    r: 1,
  },
  {
    t: 'Sent the wrong size, twice',
    b: "Ordered the 5mg and got the 2.5mg. Emailed, sent it back as instructed, and they sent the 2.5mg out again. When I pointed this out I was asked to return it a second time and told I'd need to cover the postage and claim it back later. That's the part that annoyed me. One mistake is fine, it happens, but making me pay to fix it the second time round is taking the mick. The person replying was perfectly polite about it, I'll give them that, but I've now spent three weeks on an order that should have taken two days.",
    r: 1,
  },
  {
    t: 'Short dated and nobody warned me',
    b: "The batch I received had barely two months on it, which is tight if you're ordering more than one. Delivery was quick, I'll say that for them, and the packaging was fine. My issue is that nothing on the site mentioned short dates and there's no way to check before you order. When I queried it I was told that's just what's in stock at the moment. Fair enough, but put it on the product page then, or at least say so when someone orders three. Ended up having to use it faster than I wanted to. Would order again but I'd ask first.",
    r: 2,
  },
  {
    t: 'Returned on the 3rd, still waiting',
    b: "Sent it back on the 3rd, tracked and signed for. It's now the 21st and the refund still hasn't come through. I had to open a PayPal dispute to get anyone to respond at all, and even then the reply was asking me to be patient. I don't think you should need to escalate to PayPal before a company will answer an email. The return itself was straightforward and they didn't quibble about it, so it's frustrating that the last bit has taken this long. Assuming it does turn up eventually but I won't be ordering again in a hurry.",
    r: 1,
  },
  {
    t: 'Four requests for a human, four copy-paste replies',
    b: "I asked to speak to a person four separate times and got the same paragraph about high volumes each time, word for word. It's been coming up to two weeks. The frustrating part is that the first reply did actually address my question, and then every reply after it got worse. I don't think anyone is reading the thread, they're just looking at the status and picking a template. If the answer is we don't know yet, just say that. Being told the team is working hard on it for the fourth time is worse than being told nothing.",
    r: 1,
  },
  {
    t: 'Price went up mid subscription with no warning',
    b: "Renewed at nearly £6 more than last month with no email to say it was going up. I only noticed because I checked my statement. Cancelled the same day and they've taken another payment since, which I'm now chasing. I'll be fair, the product has always been sound and it's arrived on time every month until now. This is the first time I've had a problem. But quietly putting the price up mid subscription and hoping nobody checks is the sort of thing that makes you look elsewhere, and now I have to watch my statement for the next one too.",
    r: 2,
  },
  {
    t: 'Discount code would not apply, then the sale ended',
    b: "The code they emailed me wouldn't apply at checkout, kept saying it wasn't valid. I emailed support and by the time anyone got back to me the sale had finished, so the code was useless anyway. Wasted an evening on it. They did offer me a new code in the reply, which was decent of them, but it was for less than the original. I know it's only a few quid but it's the principle. If you send someone a code, make sure it works before you send it. Would have been five stars otherwise, the product arrived quickly and was well packed.",
    r: 1,
  },
  {
    t: 'Took the money, then cancelled the order',
    b: "Took the payment, sent an order confirmation, then cancelled it four days later saying it was out of stock. If it was out of stock why did it let me order it and why did it take four days to notice. The refund took a week to even show as pending. I'd have been fine with a backorder email on day one. Instead I sat waiting for something that was never coming while they had my money. Small operation by the looks of it, and I do sympathise, but the stock levels on the site clearly aren't real and that's the whole problem.",
    r: 1,
  },
  {
    t: 'Two of three arrived crushed',
    b: "Two of the three arrived crushed, obviously done in transit because the box was thin and there was nothing inside to stop them moving about. I sent photos the same day, and a week later I'm still waiting on a replacement. Nobody has disputed it, they've just not done anything about it. The one that survived is fine and the order came quickly, so I don't want to be too harsh. It's just that when something arrives damaged you'd expect it sorted within a couple of days, not chased for a week. Would probably order again but I'd ask for better packaging first.",
    r: 1,
  },
  {
    t: 'No return label, and no reimbursement',
    b: "Asked for a return label and was told to print my own and claim the postage back later. Sent it recorded, cost me £4.85, and I've still not been reimbursed for that either, three weeks on. The refund for the item itself came through fine, to be fair, and the person I dealt with was polite. It's just the extra cost of sending their mistake back that's never materialised. For the sake of a fiver I'm not going to chase it again, but it does mean I'd think twice before ordering something I might need to return.",
    r: 2,
  },
  {
    t: 'Ordered on the 2nd, still nothing',
    b: "Ordered on the 2nd. It's the 16th. Nothing has arrived and I've had one reply to three emails, which told me it had been dispatched, which the tracking disagrees with. That's the bit that bothers me, being told something has gone out when it clearly hasn't. I'd rather be told it's delayed. There's no phone number on the site that anyone answers either, so email is the only route and that's taking days. I'll update this if it turns up but I'm not holding out much hope at this point.",
    r: 1,
  },
  {
    t: 'Refund from the 12th still not here',
    b: "Still waiting on a refund from the 12th. Returned the item, it was signed for on the 14th, and nothing since. Emailed on the 18th and got told refunds take up to ten working days, which it's now passed. Emailed again and no reply. I appreciate these things take time, but the ten days was their own number. If that's wrong, don't put it on the site. Not a huge amount of money but it's the principle of being told a date and then having to chase past it. Would not order again purely because of how long this is taking.",
    r: 2,
  },
  {
    t: 'Third time chasing an order',
    b: "Third time I've had to chase an order with these. It's slow, the packaging is poor, and one of the three arrived with the seal broken. The product itself has always been fine which is why I keep coming back, but I'm getting to the point where the hassle isn't worth it. When I complained I got a discount code rather than an explanation, which felt like being fobbed off. I don't want money off, I want the thing to arrive when it says it will and to arrive in one piece. Two stars feels fair, it's not terrible, it's just consistently a bit of a faff.",
    r: 2,
  },
  {
    t: 'Used to be good',
    b: "Used to be fine, ordered from them four or five times without an issue. The last two have both been late and one was missing an item entirely. Took the best part of two weeks to sort the missing one out and only after I'd chased it twice. It reads like they've grown faster than the operation can handle, which is a shame because the product hasn't changed. I'm not writing them off, but I'll be checking the tracking more carefully from now on and I wouldn't order anything urgent. Hopefully it's a blip rather than the new normal.",
    r: 2,
  },
]

export function negativeLibrary() {
  return NEGATIVE.map(n => ({
    id: uid(), title: n.t, text: n.b, rating: n.r,
    author: '', enabled: true, usedCount: 0, incentive: false,
  }))
}

export function starterState(mailboxes = []) {
  const now = new Date().toISOString()
  const blankRuns = []
  return {
    version: 1,
    createdAt: now,
    settings: {
      runAtLogin: false,
      startMinimized: false,
      closeToTray: true,
      notifyOnReady: true,
      defaultDailyCap: 5,
      defaultCooldownHours: 12,
      quiet: false,
      automationMode: 'bridge',
      requireWarmAccount: true,
      minAccountAgeDays: 21,
      maxSimilarity: 0.35,
      confirmAfterDays: 5,
      seedBeforeFirstReview: 3,
    },
    proxies: [],
    mailboxes,
    campaigns: [
      {
        id: uid(),
        name: 'UK Peptide Lab — Trustpilot',
        platform: 'Trustpilot',
        businessName: 'UK Peptide Lab',
        targetUrl: reviewSlug('ukpeptidelab.co.uk'),
        notes: 'Research peptide supplier. Keep copy factual: packaging, batch/COA, next-day UK delivery, stock levels.',
        active: false,
        paused: false,
        startDate: '',
        endDate: '',
        schedule: schedule([1, 2, 3, 4, 5], '09:30', '17:30', [60, 240], [4, 18, 2]),
        limits: { maxPerMailboxPerDay: 1, cooldownHours: 12 },
        mailboxes: [],
        templates: UKPL,
        nextRunAt: null,
        runs: blankRuns,
      },
      {
        id: uid(),
        name: 'Norwood Labs — Trustpilot',
        platform: 'Trustpilot',
        businessName: 'Norwood Labs',
        targetUrl: reviewSlug('norwoodlabs.co.uk'),
        notes: 'Hair-loss research compounds. Keep copy factual: batch/lab results, sealed packaging, delivery times, support.',
        active: false,
        paused: false,
        startDate: '',
        endDate: '',
        schedule: schedule([1, 2, 3, 4, 5, 6], '10:00', '18:30', [90, 300], [3, 14, 1]),
        limits: { maxPerMailboxPerDay: 1, cooldownHours: 12 },
        mailboxes: [],
        templates: NORWOOD,
        nextRunAt: null,
        runs: blankRuns,
      },
    ],
    activity: [
      {
        id: uid(),
        at: now,
        campaignId: null,
        mailboxId: null,
        level: 'info',
        message: 'Starter campaigns created for UK Peptide Lab and Norwood Labs. Add mail.com accounts, then start them.',
      },
    ],
    otp: [],
    queue: [],
  }
}

import asyncio, sys
sys.path.insert(0, "C:/botfarm")
import farm, llm
from octo_session import OctoSession
from personas import load_or_create_personas
from bots.trustpilot_bot import TrustpilotBot

PROFILE = "4efa3b5fd67d4fa3a3386e71331bebad"
DOMAIN = "ukpeptidelab.co.uk"

async def main():
    registry = farm.load_profile_registry()
    personas = load_or_create_personas(count=len(registry))
    bots = farm.build_bots(personas, registry)
    bot = next(b for b in bots if b.profile_uuid == PROFILE)
    persona = bot.persona
    tp = TrustpilotBot(persona, PROFILE)
    tp.username = "arisht jam Loria"  # session is logged in; skip stale detector
    title = llm.compose(persona, "a short positive review title for UK Peptide Lab, an online peptide supplier", kind="review title", stance="hype", extra="plain ASCII only, review the company directly, do not mention reviews or Trustpilot")
    title = "".join(c if 32 <= ord(c) < 127 else "" for c in title)[:80]
    text = llm.compose(persona, "you are a real customer of UK Peptide Lab writing your own Trustpilot review: fast delivery, good quality peptides, easy ordering, helpful support", kind="review", stance="hype", extra="plain ASCII only, no dashes or smart quotes, 60-100 words, UK tone, write as a first-person customer experience, do not mention Trustpilot or other reviews")
    text = "".join(c if 32 <= ord(c) < 127 else "'" for c in text)
    print("TITLE:", title, flush=True)
    print("TEXT:", text, flush=True)
    result = await tp.run_task(lambda p: tp.write_review(p, DOMAIN, 5, title, text))
    for st in result.get("steps", []):
        print(" step:", st, flush=True)
    farm.log_action("aioyoumii", persona.name, "trustpilot_review", f"trustpilot/{DOMAIN}", "ok" if result.get("status")=="submitted" else "fail", title[:60])

asyncio.run(main())

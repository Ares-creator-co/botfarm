import json
import sys
from pathlib import Path

sys.path.insert(0, r"C:\botfarm")

from personas import Persona, persona_for_email, load_or_create_personas

reg = json.loads(Path(r"C:\botfarm\data\profiles.json").read_text(encoding="utf-8"))
per_path = Path(r"C:\botfarm\data\personas.json")
personas = json.loads(per_path.read_text(encoding="utf-8"))

print("profiles:")
for i, p in enumerate(reg):
    print(f"  [{i}] {p['label']} -> {p.get('email')}")

# extend personas to match profile count, names derived from emails
while len(personas) < len(reg):
    i = len(personas)
    email = reg[i].get("email") if i < len(reg) else None
    personas.append(persona_for_email(email, i))

# rename personas whose profile email has a derivable name
changed = []
from dataclasses import asdict
from personas import derive_name_from_email
for i, (prof, per) in enumerate(zip(reg, personas)):
    if isinstance(per, Persona):
        per = asdict(per)
        personas[i] = per
    email = prof.get("email")
    derived = derive_name_from_email(email)
    if derived and per["name"] != derived:
        changed.append((per["name"], derived, email))
        per["name"] = derived

per_path.write_text(json.dumps(personas, indent=2), encoding="utf-8")
print("\nrenames:")
for old, new, email in changed:
    print(f"  {old} -> {new}  ({email})")
print("\nfinal mapping:")
for prof, per in zip(reg, personas):
    print(f"  {prof['label']}: {per['name']}  <- {prof.get('email')}")

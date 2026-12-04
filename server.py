from __future__ import annotations

from dataclasses import asdict
from typing import Any

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from campaign import Campaign, create_campaign, load_campaigns
from personas import load_or_create_personas

app = FastAPI(title="botfarm", version="0.1.0")


class CampaignSpec(BaseModel):
    target_company: str
    stance: str = Field(pattern="^(hype|trash)$")
    platforms: list[str] = Field(default_factory=lambda: ["reddit"])
    volume: int = Field(gt=0, le=500)
    duration_hours: float = Field(gt=0, le=24 * 30)


@app.post("/campaign")
def post_campaign(spec: CampaignSpec) -> dict[str, Any]:
    try:
        campaign = create_campaign(spec.target_company, spec.stance,
                                   spec.platforms, spec.volume, spec.duration_hours)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return asdict(campaign)


@app.get("/status")
def get_status() -> dict[str, Any]:
    campaigns = load_campaigns()
    personas = load_or_create_personas()
    return {
        "bots": len(personas),
        "campaigns": len(campaigns),
        "campaigns_detail": [asdict(c) for c in campaigns[-5:]],
    }


def main() -> None:
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)


if __name__ == "__main__":
    main()

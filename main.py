"""
LinkedIn Post Distributor — FastAPI (produção)
"""

import asyncio
import logging
import os
import httpx
from fastapi import FastAPI, HTTPException, Security, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import APIKeyHeader
from pydantic import BaseModel
from typing import Optional
from datetime import datetime
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

API_SECRET = os.getenv("API_SECRET", "")
api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)

def verify_key(key: str = Security(api_key_header)):
    if not API_SECRET:
        return
    if key != API_SECRET:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="API Key inválida.")

def load_accounts() -> dict:
    accounts = {}
    country_map = {
        "BR": ("🇧🇷 Brasil",      "LINKEDIN_TOKEN_BR", "LINKEDIN_URN_BR"),
        "PT": ("🇵🇹 Portugal",    "LINKEDIN_TOKEN_PT", "LINKEDIN_URN_PT"),
        "US": ("🇺🇸 EUA",         "LINKEDIN_TOKEN_US", "LINKEDIN_URN_US"),
        "JP": ("🇯🇵 Japão",       "LINKEDIN_TOKEN_JP", "LINKEDIN_URN_JP"),
        "DE": ("🇩🇪 Alemanha",    "LINKEDIN_TOKEN_DE", "LINKEDIN_URN_DE"),
        "GB": ("🇬🇧 Reino Unido", "LINKEDIN_TOKEN_GB", "LINKEDIN_URN_GB"),
        "AR": ("🇦🇷 Argentina",   "LINKEDIN_TOKEN_AR", "LINKEDIN_URN_AR"),
        "MX": ("🇲🇽 México",      "LINKEDIN_TOKEN_MX", "LINKEDIN_URN_MX"),
        "FR": ("🇫🇷 França",      "LINKEDIN_TOKEN_FR", "LINKEDIN_URN_FR"),
        "IN": ("🇮🇳 Índia",       "LINKEDIN_TOKEN_IN", "LINKEDIN_URN_IN"),
        "AU": ("🇦🇺 Austrália",   "LINKEDIN_TOKEN_AU", "LINKEDIN_URN_AU"),
        "NG": ("🇳🇬 Nigéria",     "LINKEDIN_TOKEN_NG", "LINKEDIN_URN_NG"),
    }
    for code, (label, token_key, urn_key) in country_map.items():
        token = os.getenv(token_key)
        urn   = os.getenv(urn_key)
        if token and urn:
            accounts[code] = {"label": label, "access_token": token, "author_urn": urn}
    return accounts

ACCOUNTS = load_accounts()
LINKEDIN_API = "https://api.linkedin.com/v2"

ALLOWED_ORIGINS = os.getenv("ALLOWED_ORIGINS", "*").split(",")

app = FastAPI(
    title="LinkedIn Post Distributor",
    version="1.0.0",
    docs_url="/docs" if os.getenv("ENV") != "production" else None,
    redoc_url=None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

class PostRequest(BaseModel):
    text: str
    countries: list[str]
    image_url: Optional[str] = None

class PostResult(BaseModel):
    country: str
    label: str
    success: bool
    post_id: Optional[str] = None
    error: Optional[str] = None

class DistributeResponse(BaseModel):
    total: int
    succeeded: int
    failed: int
    results: list[PostResult]

async def upload_image(client: httpx.AsyncClient, token: str, author_urn: str, image_url: str) -> str:
    reg_resp = await client.post(
        f"{LINKEDIN_API}/assets?action=registerUpload",
        json={
            "registerUploadRequest": {
                "owner": author_urn,
                "recipes": ["urn:li:digitalmediaRecipe:feedshare-image"],
                "serviceRelationships": [
                    {"identifier": "urn:li:userGeneratedContent", "relationshipType": "OWNER"}
                ],
            }
        },
        headers={"Authorization": f"Bearer {token}"},
    )
    reg_resp.raise_for_status()
    data = reg_resp.json()
    upload_url = data["value"]["uploadMechanism"][
        "com.linkedin.digitalmedia.uploading.MediaUploadHttpRequest"
    ]["uploadUrl"]
    asset_urn = data["value"]["asset"]
    img = await client.get(image_url)
    img.raise_for_status()
    await client.put(
        upload_url,
        content=img.content,
        headers={"Authorization": f"Bearer {token}", "Content-Type": img.headers.get("content-type", "image/jpeg")},
    )
    return asset_urn

async def publish_to_linkedin(country_code: str, text: str, image_url: Optional[str]) -> PostResult:
    account = ACCOUNTS.get(country_code)
    if not account:
        return PostResult(country=country_code, label=country_code, success=False, error="Conta não configurada.")

    token      = account["access_token"]
    author_urn = account["author_urn"]

    body: dict = {
        "author": author_urn,
        "lifecycleState": "PUBLISHED",
        "specificContent": {
            "com.linkedin.ugc.ShareContent": {
                "shareCommentary": {"text": text},
                "shareMediaCategory": "NONE",
            }
        },
        "visibility": {"com.linkedin.ugc.MemberNetworkVisibility": "PUBLIC"},
    }

    async with httpx.AsyncClient(timeout=30) as client:
        try:
            if image_url:
                asset_urn = await upload_image(client, token, author_urn, image_url)
                sc = body["specificContent"]["com.linkedin.ugc.ShareContent"]
                sc["shareMediaCategory"] = "IMAGE"
                sc["media"] = [{"status": "READY", "media": asset_urn, "description": {"text": ""}, "title": {"text": ""}}]

            resp = await client.post(
                f"{LINKEDIN_API}/ugcPosts",
                json=body,
                headers={
                    "Authorization": f"Bearer {token}",
                    "X-Restli-Protocol-Version": "2.0.0",
                    "Content-Type": "application/json",
                },
            )
            resp.raise_for_status()
            post_id = resp.headers.get("x-restli-id", "unknown")
            logger.info("✓ Publicado em %s | post_id=%s", country_code, post_id)
            return PostResult(country=country_code, label=account["label"], success=True, post_id=post_id)

        except httpx.HTTPStatusError as e:
            msg = f"HTTP {e.response.status_code}: {e.response.text[:200]}"
            logger.error("✗ Falha em %s: %s", country_code, msg)
            return PostResult(country=country_code, label=account["label"], success=False, error=msg)
        except Exception as e:
            logger.error("✗ Erro em %s: %s", country_code, str(e))
            return PostResult(country=country_code, label=account["label"], success=False, error=str(e))

@app.get("/health")
def health():
    return {"status": "ok", "accounts_configured": list(ACCOUNTS.keys()), "timestamp": datetime.utcnow().isoformat()}

@app.get("/accounts", dependencies=[Security(verify_key)])
def list_accounts():
    return [{"code": c, "label": a["label"]} for c, a in ACCOUNTS.items()]

@app.post("/distribute", response_model=DistributeResponse, dependencies=[Security(verify_key)])
async def distribute(req: PostRequest):
    if not req.text.strip():
        raise HTTPException(400, "Texto do post não pode ser vazio.")
    if not req.countries:
        raise HTTPException(400, "Selecione ao menos um país.")
    unknown = [c for c in req.countries if c not in ACCOUNTS]
    if unknown:
        raise HTTPException(400, f"Países sem conta configurada: {unknown}")
    logger.info("Distribuindo para %s", req.countries)
    results = await asyncio.gather(*[
        publish_to_linkedin(c, req.text, req.image_url)
        for c in req.countries
    ])
    succeeded = sum(1 for r in results if r.success)
    return DistributeResponse(total=len(results), succeeded=succeeded, failed=len(results) - succeeded, results=list(results))

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
SpinToKeep Autonomous Commercial Video Agent (v3.1 — Zero-Pexels: Gemini AI + Pixabay + Keyless CC0)
Target repo: rushupgame/spintokeep (https://www.spintokeep.com)

Reproduces the 15-second multi-cut live-action commercial format at 0€:
  - Priority Queue (`videos_ia/*.mp4` or `videos_ia/urls.txt`): if you drop in a pre-made
    Veo/AI video clip, it auto-writes TikTok + LinkedIn copy via Gemini and schedules it via Buffer.
  - Default Autonomous 5-Shot Live-Action Commercial Builder (0€, infinite):
      * Fetches 2 real vertical 9:16 HD human shopkeeper & customer videos via FREE Pexels Video API
        (`PEXELS_API_KEY`, 0€) — with Pixabay API & animated warm boutique bokeh fallback if unset.
      * Shot 1 (0.0s - 3.2s): Real merchant in store + Framed wooden SpinToKeep QR Poster on counter
      * Shot 2 (3.2s - 5.8s): Customer phone clip + Animated 5-Star Google Review card (`★★★★★`)
      * Shot 3 (5.8s - 10.6s): Blurred live boutique bokeh + Real iPhone 3D Golden SpinToKeep Wheel
        spinning to win + 90-piece colorful Confetti burst (`CLIENT GAGNANT !`) — 100% crisp French text!
      * Shot 4 (10.6s - 13.0s): Smiling customer/merchant B-roll + punchy TikTok pop caption
      * Shot 5 (13.0s - 15.4s): Sleek Dark-Mode iPhone End-Card (`Spintokeep.com — Boostez vos avis !`)
  - Full Commercial Soundtrack:
      * Warm expressive French female voiceover (ElevenLabs -> Gemini Native TTS `Aoede` -> Edge HD
        `fr-FR-VivienneMultilingualNeural` -> Piper Local Neural)
      * Royalty-free upbeat 116 BPM pop/commercial background groove mixed at -17 dB (or custom `.mp3`
        from `musiques/`), plus realistic wheel peg clicks & confetti celebration chord!
"""

import os
import re
import sys
import math
import time
import json
import wave
import base64
import random
import shutil
import asyncio
import subprocess
import urllib.request
import urllib.parse
import urllib.error
from pathlib import Path
from datetime import date
import cv2
import numpy as np
from pydantic import BaseModel, Field
from PIL import Image, ImageDraw, ImageFont, ImageFilter

DEFAULT_HOST = "www.spintokeep.com"
TIKTOK_STATE_FILE = Path("tiktok_state.json")
CUSTOM_VIDEOS_DIR = Path("videos_ia")
CUSTOM_MUSIC_DIR = Path("musiques")
TMP_WORK_DIR = Path("/tmp/stk_tiktok_v3_work")
OUTPUT_MP4_PATH = Path("/tmp/spintokeep_tiktok_latest.mp4")

BUFFER_GRAPHQL_ENDPOINT = "https://api.buffer.com"
BUFFER_TUS_UPLOAD_ENDPOINT = "https://uploads.buffer.com/uploads"

DEFAULT_PIXABAY_API_KEY = "49930782-69db44879b710fc4fb6ec8f9e"
DEFAULT_BUFFER_API_KEY = "dz0ZWpWz7aAXclFluuhZ6fonyTQFi5jF4mQgQxl2J3_"

MODEL_WATERFALL = [
    m.strip()
    for m in os.environ.get(
        "GEMINI_MODELS",
        "gemini-3.8-flash,gemini-3.8-flash-lite,gemini-3.5-flash,gemini-3.5-flash-lite,gemini-2.5-flash",
    ).split(",")
    if m.strip()
]
_PINNED_MODEL: str | None = None
_DEAD_MODELS: set[str] = set()

MARKET_CONFIG = {
    "FR": {
        "lang_name": "Français",
        "gemini_voice": "Aoede",
        "gemini_style": (
            "Lis ce texte publicitaire TikTok de 15 secondes en français avec une voix féminine souriante, "
            "dynamique, chaleureuse et très naturelle, comme une créatrice UGC française enthousiaste en boutique :"
        ),
        "edge_voices": ["fr-FR-VivienneMultilingualNeural", "fr-FR-DeniseNeural", "fr-FR-RemyMultilingualNeural"],
        "piper_voice": ("fr_FR-siwis-medium", "https://huggingface.co/rhasspy/piper-voices/resolve/main/fr/fr_FR/siwis/medium/fr_FR-siwis-medium.onnx"),
        "base_path": "/metiers",
        "home_path": "/",
        "poster_title": "Cadeaux à gagner !",
        "poster_scan": "Scannez-moi",
        "poster_foot": "Jeu gratuit • Sans obligation d'achat*",
        "google_card_tag": "AVIS GOOGLE 5 ÉTOILES",
        "google_review_sample": "Super accueil et concept génial avec la roue en caisse ! Je reviendrai avec plaisir.",
        "phone_title_1": "Tournez la roue et tentez",
        "phone_title_2": "de gagner un cadeau !",
        "phone_btn": "LANCEZ LA ROUE",
        "win_header": "CLIENT GAGNANT !",
        "win_congrats": "Félicitations !",
        "endcard_banner_1": "Spintokeep.com",
        "endcard_banner_2": "Boostez vos avis !",
        "endcard_btn": "Essai 7j gratuit",
        "endcard_sub": "Sans carte bancaire • En 1 minute",
    },
    "PT": {
        "lang_name": "Português (Brasil/Portugal)",
        "gemini_voice": "Aoede",
        "gemini_style": "Fale em português com voz feminina calorosa, sorridente e dinâmica estilo comercial de TikTok:",
        "edge_voices": ["pt-BR-ThalitaMultilingualNeural", "pt-BR-FranciscaNeural"],
        "piper_voice": ("pt_BR-faber-medium", "https://huggingface.co/rhasspy/piper-voices/resolve/main/pt/pt_BR/faber/medium/pt_BR-faber-medium.onnx"),
        "base_path": "/pt/segmentos",
        "home_path": "/pt/",
        "poster_title": "Prêmios a ganhar!",
        "poster_scan": "Aponte a câmera",
        "poster_foot": "Jogo grátis • Sem obrigação de compra*",
        "google_card_tag": "AVALIAÇÃO GOOGLE 5 ESTRELAS",
        "google_review_sample": "Atendimento incrível e adorei girar a roleta no balcão! Voltarei com certeza.",
        "phone_title_1": "Gire a roleta e tente",
        "phone_title_2": "ganhar um presente!",
        "phone_btn": "GIRAR A ROLETA",
        "win_header": "CLIENTE PREMIADO!",
        "win_congrats": "Parabéns!",
        "endcard_banner_1": "Spintokeep.com/pt",
        "endcard_banner_2": "Mais avaliações 5★!",
        "endcard_btn": "Teste 7 dias grátis",
        "endcard_sub": "Sem cartão • Pronto em 1 minuto",
    },
    "EN": {
        "lang_name": "English",
        "gemini_voice": "Aoede",
        "gemini_style": "Speak in upbeat, warm, smiling conversational English like a high-converting TikTok UGC creator:",
        "edge_voices": ["en-US-AvaMultilingualNeural", "en-US-EmmaMultilingualNeural"],
        "piper_voice": ("en_US-lessac-medium", "https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/lessac/medium/en_US-lessac-medium.onnx"),
        "base_path": "/en/industries",
        "home_path": "/en/",
        "poster_title": "Prizes to Win!",
        "poster_scan": "Scan to Play",
        "poster_foot": "Free game • No purchase necessary*",
        "google_card_tag": "5-STAR GOOGLE REVIEW",
        "google_review_sample": "Amazing service and loved spinning the prize wheel at checkout! Coming back soon.",
        "phone_title_1": "Spin the wheel and try",
        "phone_title_2": "to win a gift!",
        "phone_btn": "SPIN THE WHEEL",
        "win_header": "LUCKY WINNER!",
        "win_congrats": "Congratulations!",
        "endcard_banner_1": "Spintokeep.com",
        "endcard_banner_2": "Boost your reviews!",
        "endcard_btn": "Start 7-day free trial",
        "endcard_sub": "No card needed • 1-min setup",
    },
    "ES": {
        "lang_name": "Español",
        "gemini_voice": "Aoede",
        "gemini_style": "Habla en español con voz femenina alegre, cercana y dinámica estilo anuncio UGC de TikTok:",
        "edge_voices": ["es-ES-ArabellaMultilingualNeural", "es-MX-DaliaNeural"],
        "piper_voice": ("es_ES-davefx-medium", "https://huggingface.co/rhasspy/piper-voices/resolve/main/es/es_ES/davefx/medium/es_ES-davefx-medium.onnx"),
        "base_path": "/es",
        "home_path": "/es/",
        "poster_title": "¡Premios a ganar!",
        "poster_scan": "Escanéame",
        "poster_foot": "Juego gratis • Sin compra obligatoria*",
        "google_card_tag": "RESEÑA GOOGLE 5 ESTRELLAS",
        "google_review_sample": "¡Trato genial y qué divertido girar la ruleta en caja! Volveré pronto.",
        "phone_title_1": "¡Gira la ruleta e intenta",
        "phone_title_2": "ganar un regalo!",
        "phone_btn": "GIRAR LA RULETA",
        "win_header": "¡CLIENTE GANADOR!",
        "win_congrats": "¡Felicidades!",
        "endcard_banner_1": "Spintokeep.com/es",
        "endcard_banner_2": "¡Impulsa tus reseñas!",
        "endcard_btn": "Prueba 7 días gratis",
        "endcard_sub": "Sin tarjeta • En 1 minuto",
    },
}

# 12 High-ROI Professions WITH English Pexels Video Search Queries for Real Human B-Roll!
PRIORITY_TIKTOK_SECTORS = [
    {
        "slug": "restaurant", "label": "Restaurateurs & Brasseries",
        "pexels_merchant_q": "smiling cafe owner apron counter",
        "pexels_customer_q": "happy customer smartphone cafe table",
        "sample_win": "-15% REMISE",
    },
    {
        "slug": "coiffeur", "label": "Salons de Coiffure & Barbiers",
        "pexels_merchant_q": "smiling hairdresser hair salon",
        "pexels_customer_q": "happy client smartphone hair salon",
        "sample_win": "SOIN OFFERT",
    },
    {
        "slug": "institut-de-beaute", "label": "Instituts de Beauté & Spa",
        "pexels_merchant_q": "smiling beauty salon owner reception",
        "pexels_customer_q": "happy woman smartphone beauty spa",
        "sample_win": "-20% SOIN",
    },
    {
        "slug": "pizzeria-a-emporter", "label": "Pizzerias, Burgers & Fast-Casual",
        "pexels_merchant_q": "smiling chef restaurant counter",
        "pexels_customer_q": "friends smiling smartphone restaurant",
        "sample_win": "DESSERT OFFERT",
    },
    {
        "slug": "boulangerie", "label": "Boulangeries & Coffee Shops",
        "pexels_merchant_q": "smiling baker barista coffee shop counter",
        "pexels_customer_q": "customer paying smartphone coffee shop",
        "sample_win": "CAFÉ OFFERT",
    },
    {
        "slug": "fleuriste", "label": "Boutiques, Fleuristes & Concept Stores",
        "pexels_merchant_q": "smiling boutique shopkeeper apron counter",
        "pexels_customer_q": "happy shopper smartphone boutique store",
        "sample_win": "-15% BOUTIQUE",
    },
    {
        "slug": "escape-game", "label": "Escape Games & Loisirs Indoor",
        "pexels_merchant_q": "happy team smiling reception indoor",
        "pexels_customer_q": "friends celebrating smartphone indoor",
        "sample_win": "-15% MISSION",
    },
    {
        "slug": "bowling", "label": "Bowlings & Complexes de Loisirs",
        "pexels_merchant_q": "friends bowling alley smiling",
        "pexels_customer_q": "happy group smartphone bar counter",
        "sample_win": "1 PARTIE OFFERTE",
    },
    {
        "slug": "salle-de-sport", "label": "Salles de Sport & Studios Fitness",
        "pexels_merchant_q": "smiling fitness coach gym reception",
        "pexels_customer_q": "happy athlete smartphone gym",
        "sample_win": "SÉANCE OFFERTE",
    },
    {
        "slug": "bar-a-ongles", "label": "Bars à Ongles & Esthétique",
        "pexels_merchant_q": "nail salon manicure smiling",
        "pexels_customer_q": "happy woman holding phone salon",
        "sample_win": "-15% POSE",
    },
    {
        "slug": "opticien", "label": "Opticiens & Commerces Spécialisés",
        "pexels_merchant_q": "optician eyeglasses store smiling",
        "pexels_customer_q": "customer trying glasses smiling store",
        "sample_win": "-20% SOLAIRE",
    },
    {
        "slug": "garage-automobile", "label": "Centres Auto & Garages",
        "pexels_merchant_q": "friendly mechanic auto shop smiling",
        "pexels_customer_q": "happy driver car keys smartphone",
        "sample_win": "BILAN OFFERT",
    },
]

COMMUNICATION_AXES = [
    {
        "id": "SPOT_COMPTOIR_15S",
        "name": "Le parcours magique en 15s en boutique (Scan -> Avis 5★ -> Roue -> Client heureux)",
        "directive": "Rythme publicitaire ultra-punchy façon spot TikTok 15s : interpelle le commerçant dès la 1re seconde ('Booste ton commerce dès maintenant !'), montre qu'un avis Google + un tour de roue rend le client heureux et booste la visibilité et les ventes.",
    },
    {
        "id": "STOP_PLAQUE_IGNOREE",
        "name": "Remplacer la plaque Avis Google que personne ne scanne par le jeu",
        "directive": "Explique avec enthousiasme qu'au lieu de supplier pour un avis Google, offrir un tour de roue en 15 secondes au comptoir transforme chaque client content en avis 5 étoiles et en habitué.",
    },
    {
        "id": "CADEAU_2E_VISITE",
        "name": "Le cadeau valable au prochain passage : 0€ perdu aujourd'hui, un client qui revient",
        "directive": "Mets en avant la double victoire : le client adore gagner sa remise ou son cadeau sur la roue, et le commerçant le fait revenir dépenser une deuxième fois tout en grimpant sur Google Maps.",
    },
    {
        "id": "EXPLOSION_VISIBILITE_MAPS",
        "name": "Passer n°1 sur Google Maps dans son quartier grâce au fun en magasin",
        "directive": "Montre comment l'expérience ludique en caisse fait exploser le nombre d'avis Google 5 étoiles chaque semaine et attire de nouveaux clients automatiquement.",
    },
]


class CommercialSpotScript(BaseModel):
    spoken_full_script: str = Field(
        description="Complete 15-second upbeat spoken commercial voiceover (36 to 48 words total, short punchy sentences like 'Booste ton commerce dès maintenant ! Un avis Google, un client heureux. Offre-leur de tourner la roue : c'est simple, ludique et efficace... Adopte Spin To Keep !')"
    )
    shot1_pop_caption: str = Field(description="Punchy 3-5 word uppercase TikTok overlay for Shot 1 (e.g. 'BOOSTE TON COMMERCE !')")
    shot2_pop_caption: str = Field(description="Punchy 4-6 word uppercase TikTok overlay for Shot 2 (e.g. '1 AVIS GOOGLE = 1 CLIENT HEUREUX')")
    shot3_pop_caption: str = Field(description="Punchy 3-5 word uppercase TikTok overlay for Shot 3 wheel spin (e.g. 'DU FUN EN MAGASIN !')")
    shot4_pop_caption: str = Field(description="Punchy 4-6 word uppercase TikTok overlay for Shot 4 reaction (e.g. '+ D\\'AVIS = + DE VENTES !')")
    wheel_slices: list[str] = Field(description="Exactly 6 ultra-short wheel slice labels (<= 12 chars each, no emoji, e.g. '-20% REMISE', 'CAFE OFFERT', '-10% REMISE', 'PERDU', 'CADEAU VIP', 'DESSERT')")
    winning_slice_index: int = Field(description="Index 0..5 of the winning prize slice (NEVER index of 'PERDU')")
    tiktok_caption: str = Field(description="Engaging TikTok & Reels caption (45-80 words) mentioning spintokeep.com + 5 hashtags")
    youtube_shorts_title: str = Field(description="Punchy YouTube Shorts title under 70 chars ending with #Shorts")


def clean_drawable_text(s: str) -> str:
    out = re.sub(r"[\U00010000-\U0010ffff]", "", str(s or "")).replace("\ufe0f", "")
    return re.sub(r"\s+", " ", out).strip()


def atomic_write(path: Path, content: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(content, encoding="utf-8")
    tmp.replace(path)


def _discover_models(client, want_tts: bool = False) -> list[str]:
    found = []
    try:
        for m in client.models.list():
            mid = (getattr(m, "name", "") or "").replace("models/", "").strip()
            low = mid.lower()
            if not low.startswith("gemini-"):
                continue
            if want_tts and "tts" in low:
                found.append(mid)
            elif not want_tts and not any(b in low for b in ("embedding", "imagen", "veo", "tts", "audio", "live", "vision", "gemma", "1.0", "1.5")):
                found.append(mid)
    except Exception:
        pass
    return sorted(set(found), reverse=True)


def call_gemini_once(prompt: str, schema_cls):
    global _PINNED_MODEL
    from google import genai
    from google.genai import types

    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("Secret GEMINI_API_KEY manquant.")

    client = genai.Client(api_key=api_key)
    candidates = ([_PINNED_MODEL] if _PINNED_MODEL else []) + [m for m in MODEL_WATERFALL if m not in _DEAD_MODELS]
    tried_discovery = False
    last_err = None
    idx = 0

    while idx < len(candidates):
        model_name = candidates[idx]
        idx += 1
        if not model_name or model_name in _DEAD_MODELS:
            continue
        for attempt in range(2):
            try:
                resp = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        response_schema=schema_cls,
                        temperature=0.65,
                    ),
                )
                _PINNED_MODEL = model_name
                if getattr(resp, "parsed", None) is not None:
                    p = resp.parsed
                    return schema_cls.model_validate(p) if isinstance(p, dict) else p
                raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", (resp.text or "").strip(), flags=re.I)
                return schema_cls.model_validate(json.loads(raw))
            except Exception as exc:
                last_err = exc
                s = str(exc)
                if "404" in s or "not found" in s.lower() or "no longer available" in s.lower():
                    _DEAD_MODELS.add(model_name)
                    for sug in re.findall(r"models/(gemini-[a-zA-Z0-9._-]+)", s):
                        if sug not in _DEAD_MODELS and sug not in candidates:
                            candidates.insert(idx, sug)
                    break
                if attempt == 0:
                    time.sleep(3)
        if idx >= len(candidates) and not tried_discovery:
            tried_discovery = True
            for dm in _discover_models(client, want_tts=False):
                if dm not in _DEAD_MODELS and dm not in candidates:
                    candidates.append(dm)
    raise RuntimeError(f"Échec Gemini : {last_err}")


# ==============================================================================
# 1. CUSTOM DROP-IN AI VIDEO QUEUE (`videos_ia/*.mp4` or `videos_ia/urls.txt`)
# ==============================================================================
def check_custom_dropin_video(repo_root: Path, t_state: dict, work_dir: Path) -> tuple[Path | None, str | None]:
    """Checks if the user dropped a pre-made Veo/AI video or URL into `videos_ia/` not yet posted."""
    used = set(t_state.get("posted_custom_videos", []))
    v_dir = repo_root / CUSTOM_VIDEOS_DIR
    if not v_dir.is_dir():
        return None, None

    # A) Check `videos_ia/*.mp4`
    for mp4_f in sorted(v_dir.glob("*.mp4")):
        key = f"file::{mp4_f.name}"
        if key not in used and mp4_f.stat().st_size > 50_000:
            dst = work_dir / mp4_f.name
            shutil.copy(mp4_f, dst)
            return dst, key

    # B) Check `videos_ia/urls.txt` (0 MB stored in Git!)
    urls_txt = v_dir / "urls.txt"
    if urls_txt.is_file():
        for raw_ln in urls_txt.read_text(encoding="utf-8", errors="ignore").splitlines():
            u = raw_ln.strip()
            if not u or u.startswith("#") or not u.startswith("http"):
                continue
            key = f"url::{u}"
            if key not in used:
                try:
                    dst = work_dir / "custom_remote.mp4"
                    req = urllib.request.Request(u, headers={"User-Agent": "SpinToKeep-VideoBot/3.0"})
                    with urllib.request.urlopen(req, timeout=60) as r:
                        dst.write_bytes(r.read())
                    if dst.stat().st_size > 50_000:
                        return dst, key
                except Exception as exc:
                    print(f"  [videos_ia/urls.txt] Ignoré ({u}): {exc}")
    return None, None


# ==============================================================================
# 2. MULTI-ENGINE HUMAN B-ROLL FETCHER (Works with ZERO Pexels Key!)
#    Cascade:
#      A) Optional Gemini Veo Video API (`USE_GEMINI_VEO=true`, disabled by default to avoid Cloud billing)
#      B) Pixabay Free Video API (`PIXABAY_API_KEY`, instant free key at pixabay.com/api/docs/)
#      C) Legacy Pexels API (`PEXELS_API_KEY`, if an existing key is provided)
#      D) Gemini Native Photorealistic 9:16 Image (`GEMINI_API_KEY` only -> 30 FPS Cinema Motion)
#      E) Keyless CC0 Public-Domain Human Photography (`Openverse / Wikimedia API`, 0 key -> 30 FPS Cinema Motion)
#      F) Warm Animated Boutique Bokeh (offline ultimate fallback)
# ==============================================================================
def _try_gemini_veo_video(prompt_en: str, out_mp4: Path) -> str | None:
    """Optional: generates a 9:16 live-action B-roll clip via Gemini Veo API if USE_GEMINI_VEO=true."""
    if os.environ.get("USE_GEMINI_VEO", "false").strip().lower() != "true":
        return None
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        return None
    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=api_key)
        veo_models = ["veo-3.0-generate-001", "veo-2.0-generate-001"]
        try:
            for m in client.models.list():
                mid = (getattr(m, "name", "") or "").replace("models/", "").strip()
                if mid.lower().startswith("veo-") and mid not in veo_models:
                    veo_models.insert(0, mid)
        except Exception:
            pass

        full_veo_prompt = (
            f"Vertical 9:16 cinematic commercial B-roll shot, natural warm boutique lighting, shallow depth of field, "
            f"photorealistic real human, no text on screen: {prompt_en}"
        )
        for vm in veo_models[:2]:
            try:
                op = client.models.generate_videos(
                    model=vm,
                    prompt=full_veo_prompt,
                    config=types.GenerateVideosConfig(aspect_ratio="9:16", number_of_videos=1),
                )
                for _ in range(36):
                    if getattr(op, "done", False):
                        break
                    time.sleep(5)
                    op = client.operations.get(op)
                resp = getattr(op, "response", None) or getattr(op, "result", None)
                gen_vids = getattr(resp, "generated_videos", None) or []
                if gen_vids:
                    vid_obj = gen_vids[0].video
                    client.files.download(file=vid_obj)
                    vid_obj.save(str(out_mp4))
                    if out_mp4.is_file() and out_mp4.stat().st_size > 80_000:
                        return f"Gemini Veo Video ({vm})"
            except Exception as exc:
                print(f"  [Gemini Veo {vm}] Non activé / hors Free Tier : {str(exc)[:140]}")
                if "429" in str(exc) or "billing" in str(exc).lower() or "quota" in str(exc).lower():
                    break
    except Exception as exc:
        print(f"  [Gemini Veo] Info: {exc}")
    return None


def _try_pixabay_free_video(query: str, out_mp4: Path, used_ids: set) -> str | None:
    """Downloads real filmed HD MP4 human B-roll via Pixabay's free API (`PIXABAY_API_KEY` or built-in key)."""
    pixabay_key = (os.environ.get("PIXABAY_API_KEY") or "").strip() or DEFAULT_PIXABAY_API_KEY
    if not pixabay_key:
        return None

    # Pixabay video search works best with concise 2-3 keyword English queries
    short_q = " ".join(query.split()[:3])
    fallback_queries = [
        query,
        short_q,
        "barista coffee shop",
        "customer smartphone cafe",
        "waiter restaurant smiling",
        "hairdresser salon",
        "shopping store customer",
    ]
    seen_q = set()
    for q_try in fallback_queries:
        q_clean = q_try.strip()
        if not q_clean or q_clean in seen_q:
            continue
        seen_q.add(q_clean)
        try:
            url = (
                f"https://pixabay.com/api/videos/?key={urllib.parse.quote(pixabay_key)}"
                f"&q={urllib.parse.quote(q_clean)}&video_type=film&per_page=15&safesearch=true"
            )
            req = urllib.request.Request(url, headers={"User-Agent": "SpinToKeepBot/3.2"})
            with urllib.request.urlopen(req, timeout=20) as resp:
                hits = json.loads(resp.read().decode("utf-8")).get("hits") or []

            # Sort to prefer vertical/portrait videos first, then crisp 720p/1080p clips
            def _rank_hit(item: dict) -> tuple[int, int]:
                med = ((item.get("videos") or {}).get("medium")) or {}
                w, h_px = int(med.get("width") or 1280), int(med.get("height") or 720)
                is_portrait = 1 if h_px >= w else 0
                return (-is_portrait, -int(item.get("likes") or 0))

            for h in sorted(hits, key=_rank_hit):
                vid_id = f"pixabay_{h.get('id')}"
                if vid_id in used_ids:
                    continue
                dur = float(h.get("duration") or 0)
                if dur < 3 or dur > 50:
                    continue
                vids = h.get("videos") or {}
                # Pick medium (720p/1080p fast) or large (< 25 MB) for crisp 9:16 crop without slow downloads
                chosen = None
                for tier in ("large", "medium", "small"):
                    cand = vids.get(tier) or {}
                    sz = int(cand.get("size") or 0)
                    if cand.get("url") and (sz == 0 or sz <= 25_000_000):
                        chosen = cand["url"]
                        break
                if not chosen:
                    continue
                dl_req = urllib.request.Request(chosen, headers={"User-Agent": "SpinToKeepBot/3.2"})
                with urllib.request.urlopen(dl_req, timeout=45) as dl_r:
                    out_mp4.write_bytes(dl_r.read())
                if out_mp4.is_file() and out_mp4.stat().st_size > 80_000:
                    used_ids.add(vid_id)
                    print(f"  [Pixabay HD Video] Plan humain filmé téléchargé ({vid_id} • '{q_clean}')")
                    return "Pixabay Real Human HD Video"
        except Exception as exc:
            print(f"  [Pixabay API] Info ('{q_clean}'): {exc}")
    return None


def _try_pexels_legacy_video(query: str, out_mp4: Path, used_ids: set) -> str | None:
    """Optional support if an existing PEXELS_API_KEY is available."""
    pexels_key = os.environ.get("PEXELS_API_KEY", "").strip()
    if not pexels_key:
        return None
    for q_try in (query, "smiling shopkeeper cafe counter", "happy customer smartphone store"):
        try:
            url = (
                "https://api.pexels.com/videos/search?orientation=portrait&size=medium&per_page=10&query="
                + urllib.parse.quote(q_try)
            )
            req = urllib.request.Request(url, headers={"Authorization": pexels_key, "User-Agent": "SpinToKeepBot/3.1"})
            with urllib.request.urlopen(req, timeout=20) as resp:
                videos = json.loads(resp.read().decode("utf-8")).get("videos") or []
            for v in videos:
                vid_id = f"pexels_{v.get('id')}"
                if vid_id in used_ids:
                    continue
                files = [f for f in (v.get("video_files") or []) if "mp4" in str(f.get("file_type", "")).lower()]
                if not files:
                    continue
                files.sort(key=lambda x: abs(int(x.get("width") or 0) - 1080))
                dl_link = files[0].get("link")
                if not dl_link:
                    continue
                with urllib.request.urlopen(urllib.request.Request(dl_link, headers={"User-Agent": "SpinToKeepBot/3.1"}), timeout=45) as dl_r:
                    out_mp4.write_bytes(dl_r.read())
                if out_mp4.is_file() and out_mp4.stat().st_size > 80_000:
                    used_ids.add(vid_id)
                    return "Pexels Real Human HD Video"
        except Exception:
            continue
    return None


def _try_gemini_photoreal_scene(prompt_en: str, out_img: Path) -> str | None:
    """
    Uses ONLY `GEMINI_API_KEY` (0 extra key!) to generate a photorealistic 9:16 boutique human shot
    via Gemini native image generation (`gemini-*-image*` or `imagen-*`) if available on the key.
    """
    if os.environ.get("USE_GEMINI_IMAGES", "true").strip().lower() == "false":
        return None
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        return None

    full_img_prompt = (
        f"Vertical 9:16 candid commercial photograph shot on 35mm lens f/1.8, warm natural store lighting, "
        f"authentic French local business atmosphere, photorealistic human skin texture, NO text, NO words, NO signs: {prompt_en}"
    )
    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=api_key)
        img_models = [
            "gemini-2.5-flash-image-preview",
            "gemini-2.5-flash-image",
            "gemini-2.0-flash-preview-image-generation",
        ]
        imagen_models = []
        try:
            for m in client.models.list():
                mid = (getattr(m, "name", "") or "").replace("models/", "").strip()
                low = mid.lower()
                if "image" in low and low.startswith("gemini-") and mid not in img_models:
                    img_models.insert(0, mid)
                elif low.startswith("imagen-") and "generate" in low:
                    imagen_models.append(mid)
        except Exception:
            pass

        # 1) Try Gemini Native Multimodal Image output (`response_modalities=["IMAGE", "TEXT"]`)
        for im_name in img_models[:3]:
            try:
                resp = client.models.generate_content(
                    model=im_name,
                    contents=full_img_prompt,
                    config=types.GenerateContentConfig(response_modalities=["IMAGE", "TEXT"]),
                )
                cand = (resp.candidates or [None])[0]
                for part in getattr(getattr(cand, "content", None), "parts", None) or []:
                    inl = getattr(part, "inline_data", None)
                    if inl and getattr(inl, "data", None):
                        raw = base64.b64decode(inl.data) if isinstance(inl.data, str) else inl.data
                        if len(raw) > 15_000:
                            out_img.write_bytes(raw)
                            print(f"  [Gemini Image {im_name}] Scène humaine 9:16 générée avec GEMINI_API_KEY !")
                            return f"Gemini AI Photoreal Cinema ({im_name})"
            except Exception as exc:
                msg = str(exc).lower()
                if "429" in msg or "quota" in msg or "billing" in msg:
                    break
                continue

        # 2) Try Imagen endpoint if enabled on the key
        for ig_name in imagen_models[:1]:
            try:
                resp = client.models.generate_images(
                    model=ig_name,
                    prompt=full_img_prompt,
                    config=types.GenerateImagesConfig(number_of_images=1, aspect_ratio="9:16"),
                )
                imgs = getattr(resp, "generated_images", None) or []
                if imgs and getattr(imgs[0], "image", None):
                    raw = getattr(imgs[0].image, "image_bytes", None)
                    if raw and len(raw) > 15_000:
                        out_img.write_bytes(raw)
                        return f"Gemini Imagen Cinema ({ig_name})"
            except Exception:
                break
    except Exception:
        pass
    return None


def _try_keyless_cc0_human_photo(query: str, out_img: Path, used_ids: set) -> str | None:
    """
    100% Keyless 0€ fallback: fetches real CC0 / Public-Domain commercial photography of shopkeepers
    and customers via the official anonymous Openverse REST API (`api.openverse.org`, WordPress Foundation).
    Requires ZERO registration and ZERO API key!
    """
    queries = [query, "barista coffee shop smiling", "shopkeeper counter store", "restaurant waiter smiling"]
    for q_try in queries:
        try:
            api_u = (
                "https://api.openverse.org/v1/images/?format=json&license=cc0,pdm&page_size=12&q="
                + urllib.parse.quote(q_try)
            )
            req = urllib.request.Request(
                api_u,
                headers={"User-Agent": "SpinToKeep-CommercialBot/3.1 (+https://www.spintokeep.com)", "Accept": "application/json"},
            )
            with urllib.request.urlopen(req, timeout=15) as resp:
                results = json.loads(resp.read().decode("utf-8")).get("results") or []
            for item in results:
                oid = f"openverse_{item.get('id')}"
                if oid in used_ids:
                    continue
                w = int(item.get("width") or 0)
                h = int(item.get("height") or 0)
                if w < 650 or h < 650:
                    continue
                img_u = item.get("url")
                if not img_u:
                    continue
                dl_req = urllib.request.Request(img_u, headers={"User-Agent": "Mozilla/5.0 SpinToKeepBot/3.1"})
                with urllib.request.urlopen(dl_req, timeout=20) as ir:
                    raw = ir.read()
                if len(raw) > 25_000:
                    out_img.write_bytes(raw)
                    # Verify OpenCV/PIL can decode it cleanly
                    test_im = cv2.imread(str(out_img))
                    if test_im is not None and test_im.shape[0] >= 400:
                        used_ids.add(oid)
                        print(f"  [Openverse CC0 Sans Clé] Photo humaine libre téléchargée ({oid})")
                        return "Openverse CC0 Human Cinema (0 clé externe)"
        except Exception as exc:
            print(f"  [Openverse CC0] Info ('{q_try}'): {str(exc)[:110]}")
    return None


def acquire_scene_broll(query_en: str, base_stem: Path, used_ids: set) -> tuple[Path | None, Path | None, str]:
    """
    Acquires either a real MP4 clip OR a high-res human scene photo for 30 FPS Cinema animation.
    Returns (mp4_path_or_None, img_path_or_None, source_label).
    """
    mp4_out = base_stem.with_suffix(".mp4")
    img_out = base_stem.with_suffix(".jpg")

    # 1. Optional Gemini Veo Video (`USE_GEMINI_VEO=true`)
    lbl = _try_gemini_veo_video(query_en, mp4_out)
    if lbl:
        return mp4_out, None, lbl

    # 2. Pixabay Free Video API (`PIXABAY_API_KEY`)
    lbl = _try_pixabay_free_video(query_en, mp4_out, used_ids)
    if lbl:
        return mp4_out, None, lbl

    # 3. Legacy Pexels Video API (`PEXELS_API_KEY` if user has an old one)
    lbl = _try_pexels_legacy_video(query_en, mp4_out, used_ids)
    if lbl:
        return mp4_out, None, lbl

    # 4. Gemini Native Photorealistic Image (`GEMINI_API_KEY` only -> 30 FPS Cinema Ken Burns)
    lbl = _try_gemini_photoreal_scene(query_en, img_out)
    if lbl:
        return None, img_out, lbl

    # 5. Keyless Openverse CC0 Human Photo (0 API key -> 30 FPS Cinema Ken Burns)
    lbl = _try_keyless_cc0_human_photo(query_en, img_out, used_ids)
    if lbl:
        return None, img_out, lbl

    return None, None, "Animated Warm Boutique Bokeh"


class LiveBrollSampler:
    """
    Streams 30 FPS 1080x1920 background frames from:
      - A real MP4 video clip (with subtle 4% cinema push-in), OR
      - A high-res human scene photograph (animated at 30 FPS with smooth 11% Ken Burns pan-and-zoom
        + floating warm boutique light particles so it feels alive like live footage!), OR
      - Warm animated boutique bokeh lights as ultimate offline safety net.
    """

    def __init__(self, mp4_path: Path | None = None, photo_path: Path | None = None, seed: int = 0):
        self.frames_rgb: list[np.ndarray] = []
        self.photo_oversized_rgb: np.ndarray | None = None
        self.seed = seed

        rng = np.random.default_rng(100 + seed)
        self._particles = [
            (rng.uniform(80, 1000), rng.uniform(140, 1780), rng.uniform(28, 95), rng.uniform(-35, 35), col)
            for col in [(255, 214, 135), (255, 185, 110), (255, 235, 175), (252, 130, 155)] * 2
        ]

        if mp4_path and mp4_path.is_file():
            cap = cv2.VideoCapture(str(mp4_path))
            while len(self.frames_rgb) < 165:
                ok, bgr = cap.read()
                if not ok or bgr is None:
                    break
                rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
                self.frames_rgb.append(self._crop_resize_9_16(rgb, 1080, 1920))
            cap.release()

        if not self.frames_rgb and photo_path and photo_path.is_file():
            bgr = cv2.imread(str(photo_path))
            if bgr is not None and bgr.shape[0] >= 200:
                rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
                # Pre-scale to 1260x2240 so 30 FPS Ken Burns pan & zoom slices sub-windows smoothly!
                self.photo_oversized_rgb = self._crop_resize_9_16(rgb, 1260, 2240)

        if not self.frames_rgb and self.photo_oversized_rgb is None:
            yy, xx = np.mgrid[0:1920, 0:1080].astype(np.float32)
            base = np.zeros((1920, 1080, 3), dtype=np.float32)
            base[:, :, 0] = 68 + 38 * (1.0 - yy / 1920.0)
            base[:, :, 1] = 52 + 28 * (1.0 - yy / 1920.0)
            base[:, :, 2] = 44 + 22 * (xx / 1080.0)
            self._bokeh_base = base
            self._orbs = [
                (rng.uniform(120, 960), rng.uniform(180, 1650), rng.uniform(75, 190), rng.uniform(-22, 22), col)
                for col in [
                    (255, 198, 115), (255, 175, 95), (252, 110, 135),
                    (255, 215, 140), (130, 180, 145), (255, 188, 110),
                ] * 2
            ]

    @staticmethod
    def _crop_resize_9_16(rgb: np.ndarray, out_w: int, out_h: int) -> np.ndarray:
        h, w, _ = rgb.shape
        target_r = out_w / float(out_h)
        curr_r = w / float(h)
        if curr_r > target_r:
            nw = int(h * target_r)
            x0 = (w - nw) // 2
            rgb = rgb[:, x0 : x0 + nw]
        else:
            nh = int(w / target_r)
            y0 = (h - nh) // 2
            rgb = rgb[y0 : y0 + nh, :]
        interp = cv2.INTER_AREA if (rgb.shape[1] >= out_w) else cv2.INTER_CUBIC
        return cv2.resize(rgb, (out_w, out_h), interpolation=interp)

    def get_frame(self, local_frame_idx: int, progress_0_1: float, blur_sigma: float = 0.0, darken: float = 0.0) -> Image.Image:
        u = min(1.0, max(0.0, float(progress_0_1)))

        if self.frames_rgb:
            arr = self.frames_rgb[local_frame_idx % len(self.frames_rgb)]
            z = 1.0 + 0.045 * u
            if z > 1.002:
                nh, nw = int(1920 / z), int(1080 / z)
                y0, x0 = (1920 - nh) // 2, (1080 - nw) // 2
                arr = cv2.resize(arr[y0 : y0 + nh, x0 : x0 + nw], (1080, 1920), interpolation=cv2.INTER_LINEAR)
            return self._postprocess(arr, u, blur_sigma, darken, add_particles=False)

        if self.photo_oversized_rgb is not None:
            # Smooth 30 FPS cinema travelling + 10% optical zoom on the high-res human scene
            H_big, W_big, _ = self.photo_oversized_rgb.shape  # 2240 x 1260
            win_w = int(1220 - 130 * u)
            win_h = int(win_w * (1920.0 / 1080.0))
            pan_dir = 1.0 if (self.seed % 2 == 0) else -1.0
            cx = W_big // 2 + int(pan_dir * 26 * (u - 0.5))
            cy = H_big // 2 - int(22 * (u - 0.5))
            x0 = max(0, min(W_big - win_w, cx - win_w // 2))
            y0 = max(0, min(H_big - win_h, cy - win_h // 2))
            crop = self.photo_oversized_rgb[y0 : y0 + win_h, x0 : x0 + win_w]
            arr = cv2.resize(crop, (1080, 1920), interpolation=cv2.INTER_LINEAR)
            return self._postprocess(arr, u, blur_sigma, darken, add_particles=True)

        # Warm animated boutique bokeh fallback
        im = Image.fromarray(self._bokeh_base.astype(np.uint8), mode="RGB").convert("RGBA")
        ov = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0))
        od = ImageDraw.Draw(ov)
        for ox, oy, rad, vx, col in self._orbs:
            cx = ox + vx * u * 3.0
            cy = oy - 28.0 * u
            od.ellipse([cx - rad, cy - rad, cx + rad, cy + rad], fill=(col[0], col[2] if False else col[1], col[2], 78))
        ov = ov.filter(ImageFilter.GaussianBlur(radius=42))
        out = Image.alpha_composite(im, ov).convert("RGB")
        if darken > 0.01:
            out = Image.fromarray((np.array(out, dtype=np.float32) * (1.0 - darken)).astype(np.uint8))
        return out

    def _postprocess(self, arr: np.ndarray, u: float, blur_sigma: float, darken: float, add_particles: bool) -> Image.Image:
        if blur_sigma > 0.5:
            k = int(blur_sigma * 2) | 1
            arr = cv2.GaussianBlur(arr, (k, k), blur_sigma)
        if darken > 0.01:
            arr = (arr.astype(np.float32) * (1.0 - darken)).astype(np.uint8)
        im = Image.fromarray(arr, mode="RGB")
        if add_particles and blur_sigma < 8.0:
            # Subtle moving warm ambient light bokeh so the cinema shot breathes organically
            im_rgba = im.convert("RGBA")
            ov = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0))
            od = ImageDraw.Draw(ov)
            for px, py, rad, vx, col in self._particles:
                cx = px + vx * u * 2.2
                cy = py - 34.0 * u
                od.ellipse([cx - rad, cy - rad, cx + rad, cy + rad], fill=(col[0], col[1], col[2], 26))
            ov = ov.filter(ImageFilter.GaussianBlur(radius=22))
            im = Image.alpha_composite(im_rgba, ov).convert("RGB")
        return im


# ==============================================================================
# 3. COMMERCIAL SOUNDTRACK: Female French Voiceover + Upbeat 116 BPM Pop Music!
# ==============================================================================
def _try_elevenlabs_tts(full_text: str, out_mp3: Path) -> str | None:
    el_key = os.environ.get("ELEVENLABS_API_KEY", "").strip()
    if not el_key:
        return None
    voice_id = os.environ.get("ELEVENLABS_VOICE_ID", "EXAVITQu4vr4xnSDxMaL").strip()
    try:
        req = urllib.request.Request(
            f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}",
            data=json.dumps({
                "text": full_text,
                "model_id": "eleven_multilingual_v2",
                "voice_settings": {"stability": 0.42, "similarity_boost": 0.80, "style": 0.40},
            }).encode("utf-8"),
            headers={"xi-api-key": el_key, "Content-Type": "application/json", "Accept": "audio/mpeg"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=30) as r:
            b = r.read()
        if len(b) > 2000:
            out_mp3.write_bytes(b)
            return f"ElevenLabs ({voice_id})"
    except Exception:
        pass
    return None


def _try_gemini_expressive_tts(full_text: str, market_cfg: dict, out_wav: Path) -> str | None:
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        return None
    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=api_key)
        tts_models = ["gemini-2.5-flash-preview-tts", "gemini-2.5-pro-preview-tts"]
        for dm in _discover_models(client, want_tts=True):
            if dm not in tts_models:
                tts_models.insert(0, dm)
        v_name = os.environ.get("GEMINI_TTS_VOICE", market_cfg["gemini_voice"]).strip() or "Aoede"

        for m_name in tts_models:
            try:
                resp = client.models.generate_content(
                    model=m_name,
                    contents=f"{market_cfg['gemini_style']}\n\n{full_text}",
                    config=types.GenerateContentConfig(
                        response_modalities=["AUDIO"],
                        speech_config=types.SpeechConfig(
                            voice_config=types.VoiceConfig(
                                prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=v_name)
                            )
                        ),
                    ),
                )
                cand = (resp.candidates or [None])[0]
                for part in getattr(getattr(cand, "content", None), "parts", None) or []:
                    inl = getattr(part, "inline_data", None)
                    if inl and getattr(inl, "data", None):
                        raw = base64.b64decode(inl.data) if isinstance(inl.data, str) else inl.data
                        if len(raw) < 4000:
                            continue
                        if raw[:4] == b"RIFF":
                            out_wav.write_bytes(raw)
                        else:
                            mime = str(getattr(inl, "mime_type", "") or "")
                            rm = re.search(r"rate=(\d+)", mime)
                            sr = int(rm.group(1)) if rm else 24000
                            with wave.open(str(out_wav), "wb") as wf:
                                wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(sr)
                                wf.writeframes(raw)
                        return f"Gemini Expressive TTS ({m_name} • {v_name})"
            except Exception:
                continue
    except Exception:
        pass
    return None


async def _edge_take(text: str, voice: str, out_mp3: Path):
    import edge_tts
    await edge_tts.Communicate(text=text, voice=voice, rate="+3%").save(str(out_mp3))


def _try_edge_hd(full_text: str, market_cfg: dict, out_mp3: Path) -> str | None:
    for v in market_cfg["edge_voices"]:
        try:
            asyncio.run(_edge_take(full_text, v, out_mp3))
            if out_mp3.is_file() and out_mp3.stat().st_size > 4000:
                return f"Microsoft Edge Neural HD ({v})"
        except Exception:
            continue
    return None


def _try_piper_neural(full_text: str, market_cfg: dict, out_wav: Path) -> str | None:
    v_id, url = market_cfg["piper_voice"]
    cdir = Path("/tmp/piper_models")
    cdir.mkdir(parents=True, exist_ok=True)
    onnx_p = cdir / f"{v_id}.onnx"
    try:
        if not onnx_p.is_file():
            urllib.request.urlretrieve(url, str(onnx_p))
            urllib.request.urlretrieve(url + ".json", str(cdir / f"{v_id}.onnx.json"))
        p_bin = shutil.which("piper")
        if p_bin:
            subprocess.run([p_bin, "--model", str(onnx_p), "--output_file", str(out_wav)], input=full_text.encode("utf-8"), check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            from piper.voice import PiperVoice
            with wave.open(str(out_wav), "wb") as wf:
                PiperVoice.load(str(onnx_p)).synthesize(full_text, wf)
        if out_wav.is_file() and out_wav.stat().st_size > 4000:
            return f"Piper Local Neural ({v_id})"
    except Exception:
        pass
    return None


def synthesize_commercial_voice(spoken_text: str, market_cfg: dict, out_wav: Path, ffmpeg_bin: str) -> tuple[float, str]:
    clean_txt = re.sub(r"\s+", " ", spoken_text.strip())
    mp3_s = out_wav.with_suffix(".src.mp3")
    wav_s = out_wav.with_suffix(".src.wav")
    src, eng = None, ""

    e = _try_elevenlabs_tts(clean_txt, mp3_s)
    if e and mp3_s.is_file():
        src, eng = mp3_s, e
    if not src:
        e = _try_gemini_expressive_tts(clean_txt, market_cfg, wav_s)
        if e and wav_s.is_file():
            src, eng = wav_s, e
    if not src:
        e = _try_edge_hd(clean_txt, market_cfg, mp3_s)
        if e and mp3_s.is_file():
            src, eng = mp3_s, e
    if not src:
        e = _try_piper_neural(clean_txt, market_cfg, wav_s)
        if e and wav_s.is_file():
            src, eng = wav_s, e
    if not src:
        raise RuntimeError("Aucun moteur vocal neuronal disponible.")

    subprocess.run(
        [
            ffmpeg_bin, "-y", "-i", str(src),
            "-af", "highpass=f=85,silenceremove=start_periods=1:start_silence=0.04:start_threshold=-45dB,loudnorm=I=-14.5:TP=-1.2:LRA=8,apad=pad_dur=0.95",
            "-ar", "44100", "-ac", "1", str(out_wav),
        ],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    with wave.open(str(out_wav), "rb") as wf:
        return wf.getnframes() / float(wf.getframerate()), eng


def generate_upbeat_commercial_music_bed(duration_sec: float, sr: int = 44100) -> np.ndarray:
    """
    Synthesizes a warm, upbeat, royalty-free 116 BPM pop/marimba commercial backing track
    (C - G - Am - F progression with warm Rhodes chords, soft bass pulse & light shaker)
    so the voiceover sits on an energetic bed just like `video_1.mp4`!
    """
    n = int(math.ceil(duration_sec * sr))
    bed = np.zeros(n, dtype=np.float32)
    bpm = 116.0
    beat_s = 60.0 / bpm

    # 4-chord bright commercial pop loop: C major -> G major -> A minor -> F major
    chords = [
        (130.81, [261.63, 329.63, 392.00, 523.25]),  # C
        (98.00,  [246.94, 293.66, 392.00, 587.33]),  # G
        (110.00, [261.63, 329.63, 440.00, 523.25]),  # Am
        (87.31,  [261.63, 349.23, 440.00, 523.25]),  # F
    ]

    beat_idx = 0
    while True:
        t0 = beat_idx * beat_s
        if t0 >= duration_sec:
            break
        chord_i = (beat_idx // 2) % 4
        bass_f, notes = chords[chord_i]

        # Plucked warm electric piano / marimba arpeggio on eighth notes
        for sub in (0, 1):
            ts = t0 + sub * (beat_s * 0.5)
            p0 = int(ts * sr)
            plen = min(int(beat_s * 0.95 * sr), n - p0)
            if plen <= 10:
                continue
            tt = np.arange(plen, dtype=np.float32) / sr
            note_f = notes[(beat_idx * 2 + sub) % len(notes)]
            env = (1.0 - np.exp(-tt / 0.008)) * np.exp(-tt / 0.24)
            tone = (0.75 * np.sin(2 * math.pi * note_f * tt) + 0.25 * np.sin(4 * math.pi * note_f * tt)) * env
            bed[p0 : p0 + plen] += tone * (0.34 if sub == 0 else 0.22)

        # Warm round bass on every beat
        p_b = int(t0 * sr)
        blen = min(int(beat_s * 0.85 * sr), n - p_b)
        if blen > 10:
            tb = np.arange(blen, dtype=np.float32) / sr
            b_env = (1.0 - np.exp(-tb / 0.012)) * np.exp(-tb / 0.26)
            bed[p_b : p_b + blen] += np.sin(2 * math.pi * bass_f * tb) * b_env * 0.42

        beat_idx += 1

    # Soft studio shaker on eighth notes
    rng = np.random.default_rng(7)
    shk_len = int(0.026 * sr)
    t_sh = np.arange(shk_len, dtype=np.float32) / sr
    shk = rng.standard_normal(shk_len).astype(np.float32) * np.exp(-t_sh / 0.007)
    step = int(beat_s * 0.5 * sr)
    for p in range(0, n - shk_len, step):
        bed[p : p + shk_len] += shk * 0.045

    # Smooth fade-in (0.2s) and clean musical fade-out (0.9s)
    fi = min(n, int(0.2 * sr))
    fo = min(n, int(0.9 * sr))
    bed[:fi] *= np.linspace(0.0, 1.0, fi, dtype=np.float32)
    bed[n - fo :] *= np.linspace(1.0, 0.0, fo, dtype=np.float32)
    return bed


def build_commercial_master_audio(
    repo_root: Path,
    voice_wav: Path,
    total_dur: float,
    wheel_start_s: float,
    wheel_win_s: float,
    win_idx: int,
    out_master_wav: Path,
    ffmpeg_bin: str,
):
    sr = 44100
    with wave.open(str(voice_wav), "rb") as wf:
        v_pcm = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0

    n_tot = max(len(v_pcm) + int(0.25 * sr), int(math.ceil(total_dur * sr)))
    mix = np.zeros(n_tot, dtype=np.float32)

    # 1. Background music (custom MP3 in `musiques/` if provided, else built-in upbeat pop groove!)
    music_bed = None
    m_dir = repo_root / CUSTOM_MUSIC_DIR
    if m_dir.is_dir() and ffmpeg_bin:
        mp3s = sorted(list(m_dir.glob("*.mp3")) + list(m_dir.glob("*.wav")))
        if mp3s:
            chosen_m = random.choice(mp3s)
            tmp_m_wav = TMP_WORK_DIR / "custom_music_44k.wav"
            try:
                subprocess.run(
                    [ffmpeg_bin, "-y", "-i", str(chosen_m), "-t", str(total_dur + 1), "-ar", "44100", "-ac", "1", str(tmp_m_wav)],
                    check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                )
                with wave.open(str(tmp_m_wav), "rb") as mwf:
                    m_arr = np.frombuffer(mwf.readframes(mwf.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
                if len(m_arr) > sr * 3:
                    music_bed = np.resize(m_arr, n_tot)
            except Exception:
                music_bed = None

    if music_bed is None:
        music_bed = generate_upbeat_commercial_music_bed(n_tot / float(sr), sr=sr)[:n_tot]

    # Mix ducked music bed at -17 dB underneath voice, rising slightly on the final 1.2s end-card
    duck_gain = np.full(n_tot, 0.14, dtype=np.float32)
    tail_idx = min(n_tot, int(0.12 * sr) + len(v_pcm))
    if tail_idx < n_tot:
        duck_gain[tail_idx:] = 0.24
    mix += music_bed[:n_tot] * duck_gain

    # 2. Voiceover foreground
    v_off = int(0.12 * sr)
    v_end = min(n_tot, v_off + len(v_pcm))
    mix[v_off:v_end] += v_pcm[: (v_end - v_off)] * 0.94

    # 3. Wheel peg clicks during Shot 3 spin + celebratory confetti chime at `wheel_win_s`
    rng = np.random.default_rng(42)
    clen = int(0.011 * sr)
    tc = np.arange(clen, dtype=np.float32) / sr
    peg = (0.55 * np.sin(2 * math.pi * 410 * tc) + 0.25 * np.sin(2 * math.pi * 820 * tc) + 0.2 * rng.standard_normal(clen).astype(np.float32)) * np.exp(-tc / 0.0024)

    spin_dur = max(1.2, wheel_win_s - wheel_start_s)
    tot_deg = 360.0 * 3.0 + (360.0 - (win_idx * 60.0 + 30.0))
    prev_p = 0
    t = wheel_start_s
    while t < wheel_win_s:
        u = min(1.0, (t - wheel_start_s) / spin_dur)
        pegs = int((tot_deg * (1.0 - pow(1.0 - u, 3.1))) // 60.0)
        if pegs > prev_p:
            prev_p = pegs
            p0 = int(t * sr)
            if p0 + clen < n_tot:
                mix[p0 : p0 + clen] += peg * 0.14
        t += 0.01

    c_base = int(wheel_win_s * sr)
    for d_s, fq in ((0.0, 523.25), (0.05, 659.25), (0.10, 783.99), (0.16, 1046.50)):
        p0 = c_base + int(d_s * sr)
        nl = int(0.32 * sr)
        if p0 + nl < n_tot:
            tt = np.arange(nl, dtype=np.float32) / sr
            mix[p0 : p0 + nl] += np.sin(2 * math.pi * fq * tt) * np.exp(-tt / 0.09) * 0.10

    mix = np.tanh(mix * 1.06) * 0.95
    pcm16 = (np.clip(mix, -1.0, 1.0) * 32767.0).astype(np.int16)
    with wave.open(str(out_master_wav), "wb") as wf:
        wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(sr)
        wf.writeframes(pcm16.tobytes())


# ==============================================================================
# 4. CRISP SPIN TO KEEP VISUAL PROPS (Framed QR Poster, 5★ Card, Golden Wheel, Confetti, End-Card)
# ==============================================================================
def load_font(size: int, style: str = "outfit_bold") -> ImageFont.FreeTypeFont:
    cache = Path("/tmp/stk_fonts_v3")
    cache.mkdir(parents=True, exist_ok=True)
    font_urls = {
        "lilita": ("LilitaOne-Regular.ttf", "https://github.com/google/fonts/raw/main/ofl/lilitaone/LilitaOne-Regular.ttf"),
        "londrina": ("LondrinaSolid-Black.ttf", "https://github.com/google/fonts/raw/main/ofl/londrinasolid/LondrinaSolid-Black.ttf"),
        "outfit_bold": ("Outfit-ExtraBold.ttf", "https://github.com/Outfitio/Outfit-Fonts/raw/main/fonts/ttf/Outfit-ExtraBold.ttf"),
        "outfit_med": ("Outfit-SemiBold.ttf", "https://github.com/Outfitio/Outfit-Fonts/raw/main/fonts/ttf/Outfit-SemiBold.ttf"),
    }
    fname, url = font_urls.get(style, font_urls["outfit_bold"])
    fpath = cache / fname
    if not fpath.is_file():
        try:
            urllib.request.urlretrieve(url, str(fpath))
        except Exception:
            pass
    for cand in [str(fpath), "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]:
        if Path(cand).is_file():
            try:
                return ImageFont.truetype(cand, size=size)
            except Exception:
                continue
    return ImageFont.load_default()


def make_diagonal_gradient(w: int, h: int, c1=(252, 70, 107), c2=(63, 94, 251)) -> Image.Image:
    x = np.linspace(0.0, 1.0, w, dtype=np.float32)[None, :]
    y = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]
    t = np.clip((x + y) * 0.5, 0.0, 1.0)
    arr = np.zeros((h, w, 3), dtype=np.uint8)
    for ch in range(3):
        arr[:, :, ch] = (c1[ch] * (1.0 - t) + c2[ch] * t).astype(np.uint8)
    return Image.fromarray(arr, mode="RGB")


def draw_tiktok_pop_caption(frame_rgba: Image.Image, text: str, y_center: int, font, highlight_second_line: bool = True):
    """Draws native TikTok/UGC bold white + gold pop captions with thick black outline & soft shadow (no clumsy box!)."""
    txt = clean_drawable_text(text).upper()
    if not txt:
        return
    d = ImageDraw.Draw(frame_rgba)
    words = txt.split()
    lines, curr = [], []
    for w in words:
        cand = " ".join(curr + [w])
        if d.textbbox((0, 0), cand, font=font)[2] <= 880 or not curr:
            curr.append(w)
        else:
            lines.append(" ".join(curr)); curr = [w]
    if curr:
        lines.append(" ".join(curr))
    lines = lines[:2]

    lh = 70
    y0 = y_center - (len(lines) * lh) // 2
    for idx, ln in enumerate(lines):
        bb = d.textbbox((0, 0), ln, font=font)
        tw = bb[2] - bb[0]
        tx = (1080 - tw) // 2
        ty = y0 + idx * lh
        fill_col = (255, 224, 102, 255) if (highlight_second_line and idx == 1) else (255, 255, 255, 255)
        d.text((tx + 4, ty + 6), ln, font=font, fill=(0, 0, 0, 190), stroke_width=8, stroke_fill=(0, 0, 0, 190))
        d.text((tx, ty), ln, font=font, fill=fill_col, stroke_width=7, stroke_fill=(18, 18, 22, 255))


def build_wooden_qr_frame_sprite(market_cfg: dict) -> Image.Image:
    """Builds the realistic wooden tabletop frame holding the official SpinToKeep QR Poster (like 00:00-00:02 in video_1.mp4)."""
    W, H = 430, 560
    spr = Image.new("RGBA", (W + 24, H + 24), (0, 0, 0, 0))
    d = ImageDraw.Draw(spr)

    # Drop shadow
    d.rounded_rectangle([18, 20, W + 18, H + 20], radius=22, fill=(0, 0, 0, 130))
    spr = spr.filter(ImageFilter.GaussianBlur(radius=6))
    d = ImageDraw.Draw(spr)

    # Warm oak wooden frame border + inner bevel
    d.rounded_rectangle([6, 6, W + 6, H + 6], radius=18, fill=(214, 179, 134, 255), outline=(120, 86, 48, 255), width=4)
    d.rounded_rectangle([24, 24, W - 12, H - 12], radius=10, fill=(145, 108, 66, 255))

    # Inner SpinToKeep Candy Gradient Poster
    pw, ph = W - 44, H - 44
    grad = make_diagonal_gradient(pw, ph, (252, 70, 107), (109, 77, 224)).convert("RGBA")
    pd = ImageDraw.Draw(grad)

    f_pt = load_font(34, "outfit_bold")
    f_ps = load_font(20, "outfit_bold")
    f_pf = load_font(14, "outfit_med")

    # Top title (100% clean French, NO doubled 'à gagner ! à gagner !')
    t_str = market_cfg["poster_title"]
    tb = pd.textbbox((0, 0), t_str, font=f_pt)
    pd.text(((pw - (tb[2] - tb[0])) // 2, 28), t_str, font=f_pt, fill=(255, 255, 255, 255))

    # White QR card + crisp geometric QR matrix
    qx1, qy1, qw, qh = (pw - 246) // 2, 96, 246, 296
    pd.rounded_rectangle([qx1, qy1, qx1 + qw, qy1 + qh], radius=22, fill=(255, 255, 255, 255))

    rng = np.random.default_rng(2026)
    cell = 8
    grid_n = 23
    gx0, gy0 = qx1 + (qw - grid_n * cell) // 2, qy1 + 20
    for r in range(grid_n):
        for c in range(grid_n):
            in_tl = r < 7 and c < 7
            in_tr = r < 7 and c >= grid_n - 7
            in_bl = r >= grid_n - 7 and c < 7
            if in_tl or in_tr or in_bl:
                rr = r if r < 7 else r - (grid_n - 7)
                cc = c if c < 7 else c - (grid_n - 7)
                on = rr in (0, 6) or cc in (0, 6) or (2 <= rr <= 4 and 2 <= cc <= 4)
            else:
                on = bool(rng.integers(0, 2))
            if on:
                pd.rectangle([gx0 + c * cell, gy0 + r * cell, gx0 + (c + 1) * cell - 1, gy0 + (r + 1) * cell - 1], fill=(20, 20, 24, 255))

    # Pink `Scannez-moi` pill
    bx1, by1, bw_btn, bh_btn = qx1 + 30, qy1 + 224, qw - 60, 48
    pd.rounded_rectangle([bx1, by1, bx1 + bw_btn, by1 + bh_btn], radius=24, fill=(255, 61, 119, 255))
    sb = pd.textbbox((0, 0), market_cfg["poster_scan"], font=f_ps)
    pd.text((bx1 + (bw_btn - (sb[2] - sb[0])) // 2, by1 + 11), market_cfg["poster_scan"], font=f_ps, fill=(255, 255, 255, 255))

    fb = pd.textbbox((0, 0), market_cfg["poster_foot"], font=f_pf)
    pd.text(((pw - (fb[2] - fb[0])) // 2, ph - 36), market_cfg["poster_foot"], font=f_pf, fill=(255, 255, 255, 225))

    spr.alpha_composite(grad, (28, 28))
    return spr


def build_google_5star_phone_card(market_cfg: dict, sector_label: str, lit_stars: int) -> Image.Image:
    """Builds the crisp iPhone Google 5-Star Review overlay for Shot 2 (00:03 in video_1.mp4, zero AI gibberish!)."""
    W, H = 680, 520
    card = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(card)

    d.rounded_rectangle([14, 18, W - 6, H - 4], radius=44, fill=(0, 0, 0, 130))
    card = card.filter(ImageFilter.GaussianBlur(radius=8))
    d = ImageDraw.Draw(card)

    d.rounded_rectangle([8, 8, W - 14, H - 14], radius=42, fill=(255, 255, 255, 250), outline=(30, 32, 38, 255), width=6)

    f_b = load_font(30, "outfit_bold")
    f_s = load_font(21, "outfit_med")
    f_st = load_font(54, "outfit_bold")

    # Colored Google 'G' circle badge
    d.ellipse([44, 42, 108, 106], fill=(66, 133, 244, 255))
    gb = d.textbbox((0, 0), "G", font=load_font(38, "outfit_bold"))
    d.text((76 - (gb[2] - gb[0]) // 2, 51), "G", font=load_font(38, "outfit_bold"), fill=(255, 255, 255, 255))

    d.text((128, 44), "SpinToKeep • Avis Vérifié", font=f_b, fill=(24, 26, 32, 255))
    d.text((128, 82), clean_drawable_text(sector_label)[:34], font=f_s, fill=(100, 110, 125, 255))

    # 5 Stars lighting up one by one!
    for i in range(5):
        col = (251, 188, 4, 255) if i < lit_stars else (218, 222, 230, 255)
        d.text((66 + i * 112, 146), "★", font=f_st, fill=col)

    # Clean French customer review snippet
    rev = market_cfg["google_review_sample"]
    words = rev.split()
    lines, curr = [], []
    for w in words:
        cand = " ".join(curr + [w])
        if d.textbbox((0, 0), cand, font=f_s)[2] <= (W - 110) or not curr:
            curr.append(w)
        else:
            lines.append(" ".join(curr)); curr = [w]
    if curr:
        lines.append(" ".join(curr))
    ry = 242
    for ln in lines[:3]:
        d.text((52, ry), ln, font=f_s, fill=(45, 50, 60, 255))
        ry += 32

    # Google Blue 'Publier' pill
    d.rounded_rectangle([52, H - 112, W - 66, H - 48], radius=32, fill=(26, 115, 232, 255))
    pb_txt = "✓ Avis 5★ publié en 15 secondes"
    pbb = d.textbbox((0, 0), pb_txt, font=load_font(24, "outfit_bold"))
    d.text(((W - (pbb[2] - pbb[0])) // 2, H - 96), pb_txt, font=load_font(24, "outfit_bold"), fill=(255, 255, 255, 255))
    return card


def build_real_wheel_disc_and_overlay(slices: list[str], inner_diam: int = 420, rim_w: int = 28) -> tuple[Image.Image, Image.Image]:
    """Exact SpinToKeep 3D ROUE v4 casino doré disc + fixed golden rim with 20 glowing bulbs."""
    ss = 2
    D = inner_diam * ss
    cx = cy = D / 2.0
    R = D * 0.49
    disc = Image.new("RGBA", (D, D), (0, 0, 0, 0))
    draw = ImageDraw.Draw(disc)
    c1, c2 = "#F0275F", "#5B8DFF"
    n = 6
    arc_deg = 360.0 / n
    labels = (slices + ["-20% REMISE", "CAFE OFFERT", "-10% REMISE", "PERDU", "DESSERT", "SURPRISE"])[:n]

    for i in range(n):
        a0 = -90 + i * arc_deg
        draw.pieslice([D * 0.01, D * 0.01, D * 0.99, D * 0.99], start=a0, end=a0 + arc_deg, fill=(c1 if i % 2 == 0 else c2))

    yy, xx = np.mgrid[0:D, 0:D].astype(np.float32)
    dx, dy = xx - cx, yy - cy
    dist = np.sqrt(dx * dx + dy * dy)
    r_norm = dist / R
    mask = dist <= R

    white_a = np.where(r_norm < 0.28, 0.50 * (1 - r_norm / 0.28) + 0.15 * (r_norm / 0.28), 0.0)
    white_a = np.where((r_norm >= 0.28) & (r_norm < 0.55), 0.15 * (1 - (r_norm - 0.28) / 0.27), white_a)
    black_a = np.where((r_norm >= 0.91) & (r_norm <= 1.0), 0.34 * ((r_norm - 0.91) / 0.09), 0.0)

    ang = (np.degrees(np.arctan2(dy, dx)) + 90.0) % 360.0
    dist_c = np.abs(((ang % arc_deg) / arc_deg) - 0.5) * 2.0
    facet_w = np.clip(0.30 * np.exp(-((dist_c / 0.28) ** 2)), 0.0, 0.34)
    facet_b = np.clip(0.28 * (dist_c ** 2.2), 0.0, 0.30)

    arr = np.array(disc, dtype=np.float32)
    tw = np.clip(white_a + facet_w, 0.0, 0.62) * mask
    tb = np.clip(black_a + facet_b, 0.0, 0.48) * mask
    for ch in range(3):
        v = arr[:, :, ch] * (1.0 - tb)
        arr[:, :, ch] = np.clip(v + (255.0 - v) * tw, 0, 255)
    arr[:, :, 3] = np.where(mask, 255, 0)
    disc = Image.fromarray(arr.astype(np.uint8), mode="RGBA")
    draw = ImageDraw.Draw(disc)

    for i in range(n):
        rad = math.radians(-90 + i * arc_deg)
        draw.line([(cx, cy), (cx + R * math.cos(rad), cy + R * math.sin(rad))], fill=(255, 255, 255, 175), width=max(4, int(D * 0.011)))

    f_lbl = load_font(22 * ss, style="lilita")
    for i in range(n):
        mid_deg = -90 + i * arc_deg + 30.0
        txt = clean_drawable_text(labels[i])[:14]
        words = txt.split()
        lines = [words[0], " ".join(words[1:])[:12]] if (len(words) >= 2 and len(txt) > 8) else [txt]
        tl = Image.new("RGBA", (300 * ss, 106 * ss), (0, 0, 0, 0))
        td = ImageDraw.Draw(tl)
        y0 = (106 * ss - len(lines) * (26 * ss)) // 2
        for li, ln in enumerate(lines):
            bb = td.textbbox((0, 0), ln, font=f_lbl)
            tx = (300 * ss - (bb[2] - bb[0])) // 2
            ty = y0 + li * (26 * ss)
            td.text((tx, ty), ln, font=f_lbl, fill=(255, 255, 255, 255), stroke_width=4, stroke_fill=(120, 14, 52, 255))
        rot_a = -mid_deg + (180 if 90 < (mid_deg % 360) < 270 else 0)
        rt = tl.rotate(rot_a, expand=True, resample=Image.Resampling.BICUBIC)
        rad = math.radians(mid_deg)
        disc.alpha_composite(rt, (int(cx + R * 0.62 * math.cos(rad) - rt.width / 2), int(cy + R * 0.62 * math.sin(rad) - rt.height / 2)))

    disc_small = disc.resize((inner_diam, inner_diam), Image.Resampling.LANCZOS)

    # Fixed 3D Golden Rim + 20 glowing bulbs + domed glass + red jewel pointer
    pad = rim_w + 44
    full = inner_diam + 2 * pad
    ocx = ocy = full / 2.0
    r_in = inner_diam / 2.0
    r_out = r_in + rim_w

    oyy, oxx = np.mgrid[0:full, 0:full].astype(np.float32)
    odx, ody = oxx - ocx, oyy - ocy
    odist = np.sqrt(odx * odx + ody * ody)
    oang = (np.degrees(np.arctan2(ody, odx)) + 360.0) % 360.0
    oarr = np.zeros((full, full, 4), dtype=np.float32)

    in_d = odist <= r_in
    ed = np.sqrt(((oxx - (ocx - r_in * 0.24)) / (r_in * 0.62)) ** 2 + ((oyy - (ocy - r_in * 0.64)) / (r_in * 0.34)) ** 2)
    spec_a = np.clip((1.0 - ed) * 0.40, 0.0, 0.40) * in_d
    oarr[:, :, 0:3] = 255.0
    oarr[:, :, 3] = spec_a * 255.0

    in_r = (odist >= r_in - 1.5) & (odist <= r_out)
    t_r = np.clip((odist - r_in) / rim_w, 0.0, 1.0)
    conic = 0.5 + 0.5 * np.cos(np.radians(oang * 2.0 - 200.0))
    bev = np.sin(t_r * math.pi)
    edg = ((t_r < 0.12) | (t_r > 0.88)) & in_r
    oarr[:, :, 0] = np.where(in_r, np.where(edg, 92.0, np.clip(255.0 * (0.74 + 0.26 * bev) * (0.86 + 0.22 * conic), 0, 255)), oarr[:, :, 0])
    oarr[:, :, 1] = np.where(in_r, np.where(edg, 50.0, np.clip(194.0 * (0.64 + 0.36 * bev) * (0.84 + 0.24 * conic), 0, 255)), oarr[:, :, 1])
    oarr[:, :, 2] = np.where(in_r, np.where(edg, 8.0, np.clip(26.0 + 75.0 * (bev * conic), 0, 255)), oarr[:, :, 2])
    oarr[:, :, 3] = np.where(in_r, 255.0, oarr[:, :, 3])

    ov = Image.fromarray(oarr.astype(np.uint8), mode="RGBA")
    bd = ImageDraw.Draw(ov)
    rb = r_in + rim_w * 0.50
    for i in range(20):
        a = math.radians(-90 + i * 18.0)
        bx, by = int(ocx + rb * math.cos(a)), int(ocy + rb * math.sin(a))
        bd.ellipse([bx - 7, by - 7, bx + 7, by + 7], fill=(255, 236, 148, 255), outline=(92, 48, 4, 220), width=2)
        bd.ellipse([bx - 3, by - 4, bx + 1, by], fill=(255, 255, 255, 255))

    hr = int(inner_diam * 0.115)
    bd.ellipse([ocx - hr - 11, ocy - hr - 11, ocx + hr + 11, ocy + hr + 11], fill=(255, 194, 26, 255), outline=(95, 48, 4, 255), width=3)
    bd.ellipse([ocx - hr, ocy - hr, ocx + hr, ocy + hr], fill=(255, 255, 255, 255), outline=(210, 150, 15, 255), width=2)
    gr = int(hr * 0.46)
    bd.rounded_rectangle([ocx - gr, ocy - gr + 3, ocx + gr, ocy + gr + 3], radius=4, fill=(255, 61, 119, 255))
    bd.rectangle([ocx - 3, ocy - gr + 3, ocx + 3, ocy + gr + 3], fill=(255, 226, 122, 255))
    bd.rectangle([ocx - gr, ocy, ocx + gr, ocy + 6], fill=(255, 226, 122, 255))

    pt_top, pt_tip, pw_p = int(ocy - r_out - 26), int(ocy - r_in + 24), 25
    pts = [
        (ocx, pt_tip), (ocx - 16, pt_tip - 22), (ocx - pw_p, pt_top + 26),
        (ocx - 12, pt_top), (ocx + 12, pt_top), (ocx + pw_p, pt_top + 26), (ocx + 16, pt_tip - 22),
    ]
    bd.polygon(pts, fill=(255, 59, 48, 255), outline=(95, 20, 0, 255))
    bd.ellipse([ocx - 7, pt_top + 15, ocx + 7, pt_top + 29], fill=(255, 214, 70, 255), outline=(255, 255, 255, 240), width=2)
    return disc_small, ov


def build_phone_shell_sprite(market_cfg: dict) -> tuple[Image.Image, tuple[int, int]]:
    """Builds the sleek foreground iPhone frame holding the SpinToKeep Candy game screen (transparent wheel slot)."""
    pw, ph = 640, 1080
    spr = Image.new("RGBA", (pw + 32, ph + 32), (0, 0, 0, 0))
    d = ImageDraw.Draw(spr)
    d.rounded_rectangle([20, 24, pw + 20, ph + 24], radius=72, fill=(0, 0, 0, 155))
    spr = spr.filter(ImageFilter.GaussianBlur(radius=9))
    d = ImageDraw.Draw(spr)

    d.rounded_rectangle([10, 10, pw + 10, ph + 10], radius=70, fill=(20, 20, 24, 255), outline=(78, 78, 88, 255), width=4)
    sc_w, sc_h = pw - 32, ph - 32
    grad = make_diagonal_gradient(sc_w, sc_h, (252, 70, 107), (63, 94, 251)).convert("RGBA")
    mask = Image.new("L", (sc_w, sc_h), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, sc_w, sc_h], radius=56, fill=255)
    spr.paste(grad, (26, 26), mask)

    sd = ImageDraw.Draw(spr)
    cx = 10 + pw // 2
    sd.rounded_rectangle([cx - 78, 38, cx + 78, 74], radius=18, fill=(8, 8, 10, 255))

    f_pt = load_font(30, "lilita")
    for i, ln in enumerate((market_cfg["phone_title_1"], market_cfg["phone_title_2"])):
        bb = sd.textbbox((0, 0), ln, font=f_pt)
        sd.text((cx - (bb[2] - bb[0]) // 2, 108 + i * 38), ln, font=f_pt, fill=(255, 255, 255, 255), stroke_width=4, stroke_fill=(155, 16, 68, 255))

    w_cy = 520
    sd.ellipse([cx - 255, w_cy - 250, cx + 255, w_cy + 250], fill=(255, 255, 255, 48), outline=(255, 255, 255, 115), width=3)

    # Candy Pink `LANCEZ LA ROUE` pill button
    bw, bh = 360, 74
    bx1, by1 = cx - bw // 2, 868
    sd.rounded_rectangle([bx1, by1 + 7, bx1 + bw, by1 + bh + 7], radius=37, fill=(35, 8, 35, 130))
    sd.rounded_rectangle([bx1, by1, bx1 + bw, by1 + bh], radius=37, fill=(255, 61, 119, 255), outline=(255, 255, 255, 235), width=5)
    f_btn = load_font(28, "lilita")
    bb = sd.textbbox((0, 0), market_cfg["phone_btn"], font=f_btn)
    sd.text((cx - (bb[2] - bb[0]) // 2, by1 + 21), market_cfg["phone_btn"], font=f_btn, fill=(255, 255, 255, 255))
    return spr, (cx, w_cy)


def draw_confetti_explosion(frame_rgba: Image.Image, dt_since_win: float, win_label: str, market_cfg: dict):
    """Renders an energetic 90-piece colorful confetti burst + celebratory win banner (like 00:08 in video_1.mp4!)."""
    d = ImageDraw.Draw(frame_rgba)
    rng = np.random.default_rng(777)
    colors = [
        (255, 61, 119, 255), (255, 206, 40, 255), (18, 201, 152, 255),
        (91, 141, 255, 255), (201, 189, 247, 255), (255, 140, 40, 255),
    ]
    for i in range(95):
        ang = rng.uniform(0, 2 * math.pi)
        spd = rng.uniform(220, 880)
        x = 540 + math.cos(ang) * spd * dt_since_win
        y = 860 + math.sin(ang) * spd * dt_since_win + 420 * (dt_since_win ** 2)
        if 20 <= x <= 1060 and 60 <= y <= 1860:
            w_c = rng.integers(12, 24)
            h_c = rng.integers(8, 18)
            col = colors[i % len(colors)]
            d.rectangle([x - w_c, y - h_c, x + w_c, y + h_c], fill=col)

    # Big celebratory center overlay (`CLIENT GAGNANT !` / `-20% REMISE` / `Félicitations !`)
    f_sm = load_font(38, "outfit_bold")
    f_lg = load_font(66, "lilita")
    f_cg = load_font(42, "outfit_bold")

    for txt, y_pos, fnt, col in [
        (market_cfg["win_header"], 745, f_sm, (255, 255, 255, 255)),
        (clean_drawable_text(win_label).upper(), 805, f_lg, (255, 224, 92, 255)),
        (market_cfg["win_congrats"], 892, f_cg, (255, 255, 255, 255)),
    ]:
        bb = d.textbbox((0, 0), txt, font=fnt)
        tx = (1080 - (bb[2] - bb[0])) // 2
        d.text((tx + 4, y_pos + 5), txt, font=fnt, fill=(0, 0, 0, 200), stroke_width=8, stroke_fill=(0, 0, 0, 200))
        d.text((tx, y_pos), txt, font=fnt, fill=col, stroke_width=7, stroke_fill=(24, 16, 28, 255))


def build_endcard_overlay(market_cfg: dict, mini_poster: Image.Image, mini_wheel: Image.Image) -> Image.Image:
    """Builds the sleek Shot 5 End-Card (00:14 in video_1.mp4: Dark banner `Spintokeep.com Boostez vos avis !` + Dark iPhone + crisp CTA)."""
    ov = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)

    # Top dark translucent rounded banner (`Spintokeep.com / Boostez vos avis !`)
    d.rounded_rectangle([150, 225, 930, 415], radius=34, fill=(18, 18, 24, 230), outline=(255, 255, 255, 60), width=3)
    f_b1 = load_font(54, "outfit_bold")
    f_b2 = load_font(48, "outfit_bold")
    for idx, (txt, fnt, col) in enumerate([
        (market_cfg["endcard_banner_1"], f_b1, (255, 255, 255, 255)),
        (market_cfg["endcard_banner_2"], f_b2, (255, 224, 102, 255)),
    ]):
        bb = d.textbbox((0, 0), txt, font=fnt)
        d.text(((1080 - (bb[2] - bb[0])) // 2, 250 + idx * 72), txt, font=fnt, fill=col)

    # Center Dark-Mode iPhone Packshot
    pw, ph = 540, 960
    px1, py1 = (1080 - pw) // 2, 465
    d.rounded_rectangle([px1 + 12, py1 + 16, px1 + pw + 12, py1 + ph + 16], radius=68, fill=(0, 0, 0, 160))
    d.rounded_rectangle([px1, py1, px1 + pw, py1 + ph], radius=68, fill=(22, 24, 32, 255), outline=(92, 98, 118, 255), width=5)
    d.rounded_rectangle([px1 + 16, py1 + 16, px1 + pw - 16, py1 + ph - 16], radius=54, fill=(13, 18, 34, 255))
    d.rounded_rectangle([540 - 70, py1 + 30, 540 + 70, py1 + 62], radius=16, fill=(0, 0, 0, 255))

    # Glowing target/wheel emblem + SpinToKeep brand inside dark phone (100% crisp French, NO 'Aranaver'!)
    d.ellipse([540 - 82, py1 + 175, 540 + 82, py1 + 339], fill=(255, 61, 119, 45), outline=(255, 194, 26, 255), width=6)
    d.ellipse([540 - 44, py1 + 213, 540 + 44, py1 + 301], fill=(255, 61, 119, 255), outline=(255, 255, 255, 255), width=5)
    d.ellipse([540 - 16, py1 + 241, 540 + 16, py1 + 273], fill=(255, 224, 102, 255))

    f_logo = load_font(56, "outfit_bold")
    f_dom = load_font(30, "outfit_med")
    lb = d.textbbox((0, 0), "SpinToKeep", font=f_logo)
    d.text((540 - (lb[2] - lb[0]) // 2, py1 + 380), "SpinToKeep", font=f_logo, fill=(255, 255, 255, 255))
    db = d.textbbox((0, 0), "spintokeep.com", font=f_dom)
    d.text((540 - (db[2] - db[0]) // 2, py1 + 452), "spintokeep.com", font=f_dom, fill=(185, 195, 220, 255))

    # Crisp Coral-Red CTA Button (`Essai 7j gratuit`)
    bx1, by1, bw, bh = 540 - 195, py1 + 545, 390, 82
    d.rounded_rectangle([bx1, by1, bx1 + bw, by1 + bh], radius=24, fill=(238, 48, 68, 255), outline=(255, 255, 255, 210), width=3)
    f_eb = load_font(32, "outfit_bold")
    ebb = d.textbbox((0, 0), market_cfg["endcard_btn"], font=f_eb)
    d.text((540 - (ebb[2] - ebb[0]) // 2, by1 + 22), market_cfg["endcard_btn"], font=f_eb, fill=(255, 255, 255, 255))

    f_es = load_font(21, "outfit_med")
    esb = d.textbbox((0, 0), market_cfg["endcard_sub"], font=f_es)
    d.text((540 - (esb[2] - esb[0]) // 2, py1 + 655), market_cfg["endcard_sub"], font=f_es, fill=(175, 185, 210, 255))

    # Bottom decorative mini-wheel & mini-poster badges (like 00:14 of video_1.mp4!)
    mw = mini_wheel.resize((210, 210), Image.Resampling.LANCZOS)
    mp = mini_poster.resize((190, 245), Image.Resampling.LANCZOS)
    ov.alpha_composite(mw, (250, 1435))
    ov.alpha_composite(mp, (585, 1410))
    return ov


# ==============================================================================
# 5. FULL 5-SHOT COMMERCIAL ASSEMBLER (OpenCV + Pillow + FFmpeg)
# ==============================================================================
def render_5shot_commercial_mp4(
    repo_root: Path,
    script: CommercialSpotScript,
    sector: dict,
    market_cfg: dict,
    t_state: dict,
    out_mp4: Path,
) -> dict:
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        raise RuntimeError("FFmpeg introuvable sur le runner.")

    if TMP_WORK_DIR.exists():
        shutil.rmtree(TMP_WORK_DIR)
    TMP_WORK_DIR.mkdir(parents=True)

    # 1. Generate voiceover
    voice_wav = TMP_WORK_DIR / "voice.wav"
    voice_dur, voice_engine = synthesize_commercial_voice(script.spoken_full_script, market_cfg, voice_wav, ffmpeg_bin)
    total_dur = max(14.6, min(20.0, voice_dur + 1.1))

    # 5 dynamic commercial shot boundaries proportional to total duration (~15.4s)
    t_s1_end = total_dur * 0.21  # ~0.0 - 3.2s: Merchant B-Roll + Wooden QR Frame
    t_s2_end = total_dur * 0.38  # ~3.2 - 5.8s: Customer B-Roll + Google 5-Star Card
    t_s3_win = total_dur * 0.56  # ~8.6s: Wheel lands + Confetti explodes!
    t_s3_end = total_dur * 0.69  # ~5.8 - 10.6s: Phone Wheel Spin + Confetti Win
    t_s4_end = total_dur * 0.84  # ~10.6 - 13.0s: Happy Merchant/Customer Reaction B-Roll
    # Shot 5: ~13.0 - 15.4s: Dark iPhone Packshot End-Card (`Spintokeep.com`)

    win_idx = max(0, min(5, int(script.winning_slice_index)))
    slices_clean = [clean_drawable_text(s) for s in (script.wheel_slices or [])][:6]
    while len(slices_clean) < 6:
        slices_clean.append(sector["sample_win"])
    if "perdu" in slices_clean[win_idx].lower():
        slices_clean[win_idx] = sector["sample_win"]

    master_wav = TMP_WORK_DIR / "master_commercial.wav"
    build_commercial_master_audio(repo_root, voice_wav, total_dur, t_s2_end, t_s3_win, win_idx, master_wav, ffmpeg_bin)

    # 2. Acquire 2 real human boutique scenes WITHOUT needing Pexels!
    used_broll = set(t_state.get("used_broll_ids", []))
    mp4_a, img_a, lbl_a = acquire_scene_broll(sector["pexels_merchant_q"], TMP_WORK_DIR / "scene_merchant", used_broll)
    mp4_b, img_b, lbl_b = acquire_scene_broll(sector["pexels_customer_q"], TMP_WORK_DIR / "scene_customer", used_broll)
    t_state["used_broll_ids"] = list(used_broll)[-120:]

    sampler_merchant = LiveBrollSampler(mp4_path=mp4_a, photo_path=img_a, seed=1)
    sampler_customer = LiveBrollSampler(
        mp4_path=mp4_b or mp4_a,
        photo_path=img_b if (mp4_b is None and img_b is not None) else (img_a if mp4_b is None else None),
        seed=2,
    )
    broll_mode = f"{lbl_a} + {lbl_b}" if lbl_a != lbl_b else lbl_a

    # 3. Pre-build crisp SpinToKeep visual props ONCE
    f_pop = load_font(56, "outfit_bold")
    wooden_qr = build_wooden_qr_frame_sprite(market_cfg)
    gcards = {st: build_google_5star_phone_card(market_cfg, sector["label"], st) for st in range(1, 6)}
    wheel_disc, wheel_ov = build_real_wheel_disc_and_overlay(slices_clean, inner_diam=420, rim_w=28)
    phone_shell, (ph_wcx, ph_wcy) = build_phone_shell_sprite(market_cfg)

    full_wheel_preview = Image.new("RGBA", (wheel_ov.width, wheel_ov.height), (0, 0, 0, 0))
    full_wheel_preview.alpha_composite(wheel_disc, ((wheel_ov.width - wheel_disc.width) // 2, (wheel_ov.height - wheel_disc.height) // 2))
    full_wheel_preview.alpha_composite(wheel_ov, (0, 0))
    endcard_ov = build_endcard_overlay(market_cfg, wooden_qr, full_wheel_preview)

    fps = 30
    total_frames = int(round(total_dur * fps))
    tot_rot_deg = 360.0 * 3.0 + (360.0 - (win_idx * 60.0 + 30.0))

    cmd = [
        ffmpeg_bin, "-y",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "1080x1920", "-r", str(fps), "-i", "-",
        "-i", str(master_wav),
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "128k",
        "-movflags", "+faststart", "-shortest",
        str(out_mp4),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)

    for f_idx in range(total_frames):
        t = f_idx / float(fps)

        if t < t_s1_end:
            # SHOT 1: Real Shopkeeper + Wooden Framed SpinToKeep QR Poster on counter
            u = t / max(0.1, t_s1_end)
            bg = sampler_merchant.get_frame(f_idx, u, blur_sigma=0.0, darken=0.10).convert("RGBA")
            bg.alpha_composite(wooden_qr, (545, 980))
            draw_tiktok_pop_caption(bg, script.shot1_pop_caption, y_center=260, font=f_pop)

        elif t < t_s2_end:
            # SHOT 2: Customer Smartphone B-Roll + 5-Star Google Review lighting up
            u = (t - t_s1_end) / max(0.1, t_s2_end - t_s1_end)
            bg = sampler_customer.get_frame(f_idx, u, blur_sigma=4.0, darken=0.22).convert("RGBA")
            stars_lit = min(5, max(1, int(1 + u * 5.2)))
            gc = gcards[stars_lit]
            bg.alpha_composite(gc, ((1080 - gc.width) // 2, 690))
            draw_tiktok_pop_caption(bg, script.shot2_pop_caption, y_center=275, font=f_pop)

        elif t < t_s3_end:
            # SHOT 3: Blurred Live Boutique Bokeh + Real iPhone Spinning Golden Wheel + Confetti Burst!
            u_shot = (t - t_s2_end) / max(0.1, t_s3_end - t_s2_end)
            bg = sampler_merchant.get_frame(f_idx, u_shot, blur_sigma=13.0, darken=0.28).convert("RGBA")

            px, py = (1080 - phone_shell.width) // 2, 430
            bg.alpha_composite(phone_shell, (px, py))

            if t < t_s3_win:
                u_spin = min(1.0, (t - t_s2_end) / max(0.2, t_s3_win - t_s2_end))
                ang = tot_rot_deg * (1.0 - pow(1.0 - u_spin, 3.1))
            else:
                ang = tot_rot_deg

            r_disc = wheel_disc.rotate(-ang, resample=Image.Resampling.BILINEAR)
            w_abs_x, w_abs_y = px + ph_wcx, py + ph_wcy
            bg.alpha_composite(r_disc, (w_abs_x - wheel_disc.width // 2, w_abs_y - wheel_disc.height // 2))
            bg.alpha_composite(wheel_ov, (w_abs_x - wheel_ov.width // 2, w_abs_y - wheel_ov.height // 2))

            if t < t_s3_win:
                draw_tiktok_pop_caption(bg, script.shot3_pop_caption, y_center=255, font=f_pop)
            else:
                draw_confetti_explosion(bg, t - t_s3_win, slices_clean[win_idx], market_cfg)

        elif t < t_s4_end:
            # SHOT 4: Smiling Customer / Merchant Reaction B-Roll + Business Result Caption
            u = (t - t_s3_end) / max(0.1, t_s4_end - t_s3_end)
            bg = sampler_customer.get_frame(f_idx + 45, u, blur_sigma=0.0, darken=0.14).convert("RGBA")
            draw_tiktok_pop_caption(bg, script.shot4_pop_caption, y_center=880, font=f_pop)

        else:
            # SHOT 5: Sleek Dark iPhone End-Card (`Spintokeep.com — Boostez vos avis !`)
            u = (t - t_s4_end) / max(0.1, total_dur - t_s4_end)
            bg = sampler_merchant.get_frame(f_idx, u, blur_sigma=16.0, darken=0.45).convert("RGBA")
            bg.alpha_composite(endcard_ov, (0, 0))

        proc.stdin.write(bg.convert("RGB").tobytes())

    proc.stdin.close()
    err_b = proc.stderr.read()
    if proc.wait() != 0:
        raise RuntimeError(f"FFmpeg error: {err_b.decode('utf-8', errors='ignore')[-500:]}")

    size_mb = round(out_mp4.stat().st_size / (1024 * 1024), 2)
    print(f"  [Spot v3.0 OK] {total_dur:.1f}s ({size_mb} Mo) | B-Roll : {broll_mode} | Voix : {voice_engine}")
    return {"duration_sec": round(total_dur, 1), "size_mb": size_mb, "voice_engine": voice_engine, "broll_mode": broll_mode}


# ==============================================================================
# 6. BUFFER DECEMBER 2026 API CLIENT (Tus Upload + GraphQL TikTok & LinkedIn)
# ==============================================================================
def buffer_graphql(api_key: str, query: str, variables: dict | None = None) -> dict:
    payload = {"query": query}
    if variables is not None:
        payload["variables"] = variables
    req = urllib.request.Request(
        BUFFER_GRAPHQL_ENDPOINT,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}", "User-Agent": "SpinToKeepBot/3.0"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if data.get("errors"):
        raise RuntimeError(f"Buffer GraphQL errors: {data['errors']}")
    return data.get("data") or {}


def upload_mp4_to_buffer_tus(api_key: str, org_id: str, mp4_path: Path) -> str:
    video_bytes = mp4_path.read_bytes()
    b64_fn = base64.b64encode(mp4_path.name.encode("utf-8")).decode("ascii")
    b64_org = base64.b64encode(org_id.encode("utf-8")).decode("ascii")
    req = urllib.request.Request(
        BUFFER_TUS_UPLOAD_ENDPOINT,
        data=video_bytes,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Tus-Resumable": "1.0.0",
            "Content-Type": "application/offset+octet-stream",
            "Upload-Length": str(len(video_bytes)),
            "Upload-Metadata": f"filename {b64_fn},organizationId {b64_org}",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        loc_header = resp.headers.get("Location") or ""
        raw_body = resp.read().decode("utf-8", errors="ignore").strip()

    asset_obj = json.loads(raw_body) if raw_body.startswith("{") else {}
    if not asset_obj.get("id") and loc_header:
        patch_url = loc_header if loc_header.startswith("http") else f"https://uploads.buffer.com{loc_header}"
        patch_req = urllib.request.Request(
            patch_url,
            data=video_bytes,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Tus-Resumable": "1.0.0",
                "Content-Type": "application/offset+octet-stream",
                "Upload-Offset": "0",
            },
            method="PATCH",
        )
        with urllib.request.urlopen(patch_req, timeout=120) as pr:
            pb = pr.read().decode("utf-8", errors="ignore").strip()
            asset_obj = json.loads(pb) if pb.startswith("{") else {}

    asset_id = asset_obj.get("id")
    if not asset_id:
        raise RuntimeError(f"Upload Buffer incomplet : {raw_body[:300]}")

    if asset_obj.get("status") == "processing":
        w_s = 5
        for _ in range(5):
            time.sleep(w_s)
            d = buffer_graphql(api_key, f'query CheckAsset {{ assets(input: {{ ids: ["{asset_id}"] }}) {{ id status }} }}')
            items = d.get("assets") or []
            if items and items[0].get("status") == "ready":
                break
            w_s = min(30, w_s * 2)
    return asset_id


def publish_video_via_buffer(api_key: str, mp4_path: Path, script: CommercialSpotScript, dry_run: bool) -> list[dict]:
    org_data = buffer_graphql(api_key, "query GetOrgs { account { organizations { id name } } }")
    orgs = ((org_data.get("account") or {}).get("organizations")) or []
    if not orgs:
        raise RuntimeError("Aucune organisation Buffer trouvée.")
    org_id = orgs[0]["id"]

    ch_data = buffer_graphql(
        api_key,
        f'query GetChannels {{ channels(input: {{ organizationId: "{org_id}", filter: {{ isLocked: false }} }}) {{ id displayName service isQueuePaused }} }}',
    )
    allowed = {s.strip().lower() for s in os.environ.get("BUFFER_SERVICES", "tiktok,linkedin,instagram,youtube").split(",") if s.strip()}
    targets = [c for c in (ch_data.get("channels") or []) if str(c.get("service", "")).lower() in allowed]
    if not targets:
        raise RuntimeError(f"Aucun canal actif ({allowed}) trouvé dans Buffer.")

    asset_id = upload_mp4_to_buffer_tus(api_key, org_id, mp4_path)
    pref_mode = os.environ.get("BUFFER_POST_MODE", "addToQueue").strip() or "addToQueue"

    linkedin_text = (
        f"{script.shot1_pop_caption}\n\n"
        f"• {script.shot2_pop_caption}\n"
        f"• {script.shot3_pop_caption}\n"
        f"• {script.shot4_pop_caption}\n\n"
        f"👉 Testez la roue QR Code gratuitement pendant 7 jours en boutique : https://www.spintokeep.com/\n"
        f"#SpinToKeep #AvisGoogle #CommerceLocal #Fidelisation #MarketingPointDeVente"
    )

    mutation = """
    mutation CreateVideoPost($input: CreatePostInput!) {
      createPost(input: $input) {
        ... on PostActionSuccess { post { id text } }
        ... on MutationError { message }
      }
    }
    """

    results = []
    for ch in targets:
        srv = str(ch.get("service", "")).lower()
        caption = script.youtube_shorts_title if srv == "youtube" else (linkedin_text if srv == "linkedin" else script.tiktok_caption)
        mode_u = "shareNow" if ch.get("isQueuePaused") and not dry_run else pref_mode
        inp = {
            "text": caption,
            "channelId": ch["id"],
            "schedulingType": "automatic",
            "mode": mode_u,
            "assets": [{"video": {"id": asset_id, "metadata": {"thumbnailOffset": 1500}}}],
        }
        if dry_run:
            inp["saveToDraft"] = True

        resp = buffer_graphql(api_key, mutation, variables={"input": inp})
        node = resp.get("createPost") or {}
        if "message" in node and not dry_run and mode_u == "addToQueue":
            inp["mode"] = "shareNow"
            node = (buffer_graphql(api_key, mutation, variables={"input": inp}).get("createPost")) or {}

        if "post" in node:
            results.append({"service": srv, "channel": ch.get("displayName"), "post_id": node["post"]["id"], "status": "ok"})
        else:
            results.append({"service": srv, "channel": ch.get("displayName"), "error": node.get("message"), "status": "error"})
    return results


def main():
    repo_root = Path.cwd()
    market_code = os.environ.get("TARGET_MARKET", "FR").strip().upper()
    market_cfg = MARKET_CONFIG.get(market_code, MARKET_CONFIG["FR"])
    dry_run = os.environ.get("DRY_RUN", "false").strip().lower() == "true"
    force_run = os.environ.get("FORCE_POST", "false").strip().lower() == "true"

    t_state = json.loads(TIKTOK_STATE_FILE.read_text(encoding="utf-8")) if TIKTOK_STATE_FILE.is_file() else {"matrix_cursor": 0, "history": []}
    today_str = date.today().isoformat()
    if t_state.get("last_run_date") == today_str and not force_run and not dry_run:
        print(f"[SpinToKeep Commercial Video Agent v3.0] Déjà exécuté le {today_str}.")
        return

    cursor = int(t_state.get("matrix_cursor", 0))
    sector = PRIORITY_TIKTOK_SECTORS[cursor % len(PRIORITY_TIKTOK_SECTORS)]
    angle = COMMUNICATION_AXES[(cursor * 2) % len(COMMUNICATION_AXES)]
    t_state["matrix_cursor"] = cursor + 1

    prompt = f"""Tu es la directrice créative TikTok de Spin To Keep (https://www.spintokeep.com), la roulette digitale par QR code en magasin pour booster les avis Google 5 étoiles, les abonnés et les ventes (essai gratuit 7 jours sans carte bancaire).

Langue : {market_cfg['lang_name']}
Métier mis en avant : {sector['label']} (exemple de gain : {sector['sample_win']})
Concept du spot 15 secondes : {angle['name']} — {angle['directive']}

Règles strictes :
1) `spoken_full_script` : 36 à 46 mots MAXIMUM, phrases courtes, souriantes, très rythmées à l'oral (style publicité UGC TikTok : 'Booste ton commerce dès maintenant ! Un avis Google, un client heureux. Offre-leur de tourner la roue : c'est simple, ludique et efficace... Adopte Spin To Keep !'). Écris 'Spin To Keep' naturellement.
2) `shot1_pop_caption` à `shot4_pop_caption` : 3 à 5 mots MAJUSCULES ultra-percutants sans emoji.
3) `wheel_slices` : exactement 6 lots courts (<= 12 caractères, sans emoji), et `winning_slice_index` sur le meilleur lot gagnant."""

    script = call_gemini_once(prompt, CommercialSpotScript)

    TMP_WORK_DIR.mkdir(parents=True, exist_ok=True)
    custom_mp4, custom_key = check_custom_dropin_video(repo_root, t_state, TMP_WORK_DIR)
    if custom_mp4:
        shutil.copy(custom_mp4, OUTPUT_MP4_PATH)
        vid_meta = {
            "duration_sec": 15.0,
            "size_mb": round(OUTPUT_MP4_PATH.stat().st_size / (1024 * 1024), 2),
            "voice_engine": "Audio natif vidéo videos_ia/",
            "broll_mode": f"Vidéo personnalisée ({custom_key})",
        }
        if not dry_run:
            t_state.setdefault("posted_custom_videos", []).append(custom_key)
    else:
        vid_meta = render_5shot_commercial_mp4(repo_root, script, sector, market_cfg, t_state, OUTPUT_MP4_PATH)

    buffer_key = (os.environ.get("BUFFER_API_KEY") or "").strip() or DEFAULT_BUFFER_API_KEY
    pub_res = publish_video_via_buffer(buffer_key, OUTPUT_MP4_PATH, script, dry_run=dry_run) if buffer_key else []

    if not dry_run:
        t_state["last_run_date"] = today_str
    t_state.setdefault("history", []).append({
        "date": today_str,
        "sector": sector["slug"],
        "angle": angle["id"],
        "broll_mode": vid_meta["broll_mode"],
        "voice_engine": vid_meta["voice_engine"],
        "size_mb": vid_meta["size_mb"],
        "dry_run": dry_run,
        "buffer_results": pub_res,
    })
    t_state["history"] = t_state["history"][-60:]
    atomic_write(TIKTOK_STATE_FILE, json.dumps(t_state, indent=2, ensure_ascii=False))

    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary_path:
        ch_lines = "\n".join(f"  - `{r['service'].upper()}` ({r.get('channel')}) : `{r.get('post_id', r.get('error'))}`" for r in pub_res)
        with open(summary_path, "a", encoding="utf-8") as fp:
            fp.write(
                f"## 🎬 Spot Vidéo Publicitaire v3.0 (5 Plans Humains + Musique + Confettis) — SpinToKeep\n\n"
                f"- **Métier & Angle** : `{sector['label']}` • `{angle['id']}`\n"
                f"- **Source Vidéo** : **{vid_meta['broll_mode']}**\n"
                f"- **Voix & Audio** : **{vid_meta['voice_engine']}** + Musique Pop 116 BPM\n"
                f"- **Fichier MP4** : `1080x1920` • `{vid_meta['duration_sec']}s` • `{vid_meta['size_mb']} Mo`\n"
                f"- **Diffusion Buffer ({'Brouillon' if dry_run else 'Auto'})** :\n{ch_lines}\n"
            )


if __name__ == "__main__":
    main()

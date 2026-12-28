#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
SpinToKeep Autonomous TikTok, Reels & Shorts Video Agent (v1.0 — 0€ Stack)
Target repo: rushupgame/spintokeep (https://www.spintokeep.com)

What this agent does automatically (4x/week + manual 1-click run):
  1) Selects the next high-ROI B2B profession x Marketing Angle from a 12x5 matrix
     (prioritizing businesses whose owners actively scroll TikTok: Fast-Casual/Burgers,
     Barbers/Hair Salons, Beauty/Laser Clinics, Restaurants, Escape Games/Bowling, Gyms).
  2) Uses 1 single Gemini API call (Gemini 3.8 Flash + auto-discovery fallback) to write:
     - A 3-act spoken script (~15-18s: Scroll-Stopping Hook -> Margin/ROI Proof -> 7-Day Free Trial CTA)
     - 6 custom wheel slices matching that exact profession
     - Platform-native captions & hashtags for TikTok, Instagram Reels & YouTube Shorts.
  3) Synthesizes a natural neural voiceover (`edge-tts` free Microsoft Neural voice) +
     tactile wheel-spin click sound effects in pure Python `wave` (100% royalty-free, zero copyright strike).
  4) Renders a 1080x1920 (9:16) 30 FPS vertical MP4 video in `/tmp/spintokeep_tiktok.mp4`
     featuring an animated spinning prize wheel with cubic deceleration, dynamic safe-zone
     subtitles, and a winning-prize reveal popup — ZERO `.mp4` bytes committed to Git!
  5) Uploads the MP4 directly to Buffer's December 2026 Tus Upload API (`https://uploads.buffer.com/uploads`)
     and schedules/publishes it via Buffer's GraphQL API (`https://api.buffer.com`) across
     TikTok Business (and automatically Instagram Reels / YouTube Shorts if connected on Buffer Free).
"""

import os
import re
import sys
import math
import time
import json
import wave
import struct
import base64
import shutil
import asyncio
import subprocess
import urllib.request
import urllib.error
from pathlib import Path
from datetime import date
from pydantic import BaseModel, Field
from PIL import Image, ImageDraw, ImageFont

DEFAULT_HOST = "www.spintokeep.com"
SEO_STATE_FILE = Path("generated_state.json")
TIKTOK_STATE_FILE = Path("tiktok_state.json")
TMP_WORK_DIR = Path("/tmp/stk_tiktok_build")
OUTPUT_MP4_PATH = Path("/tmp/spintokeep_tiktok_latest.mp4")

BUFFER_GRAPHQL_ENDPOINT = "https://api.buffer.com"
BUFFER_TUS_UPLOAD_ENDPOINT = "https://uploads.buffer.com/uploads"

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

# Market & Neural Voice Configuration (Phase 1 = FR; ready for PT, EN, ES dedicated accounts)
MARKET_CONFIG = {
    "FR": {
        "lang_name": "Français",
        "voice_primary": "fr-FR-RemyMultilingualNeural",
        "voice_backup": "fr-FR-HenriNeural",
        "base_path": "/metiers",
        "home_path": "/",
        "cta_domain_badge": "Essai gratuit 7j • spintokeep.com",
        "win_popup_title": "GAIN VALABLE AU 2e PASSAGE !",
    },
    "PT": {
        "lang_name": "Português (Brasil/Portugal)",
        "voice_primary": "pt-BR-AntonioNeural",
        "voice_backup": "pt-PT-DuarteNeural",
        "base_path": "/pt/segmentos",
        "home_path": "/pt/",
        "cta_domain_badge": "Teste grátis 7 dias • spintokeep.com/pt",
        "win_popup_title": "PRÊMIO NA PRÓXIMA VISITA!",
    },
    "EN": {
        "lang_name": "English",
        "voice_primary": "en-US-AndrewMultilingualNeural",
        "voice_backup": "en-GB-RyanNeural",
        "base_path": "/en/industries",
        "home_path": "/en/",
        "cta_domain_badge": "7-Day Free Trial • spintokeep.com/en",
        "win_popup_title": "UNLOCKED FOR NEXT VISIT!",
    },
    "ES": {
        "lang_name": "Español",
        "voice_primary": "es-ES-AlvaroNeural",
        "voice_backup": "es-MX-JorgeNeural",
        "base_path": "/es",
        "home_path": "/es/",
        "cta_domain_badge": "Prueba gratis 7 días • spintokeep.com/es",
        "win_popup_title": "¡PREMIO EN SU PRÓXIMA VISITA!",
    },
}

# Top 12 High-ROI TikTok-Active Merchant Verticals
PRIORITY_TIKTOK_SECTORS = [
    {"slug": "restaurant", "label": "Restaurateurs & Brasseries", "eyebrow": "ASTUCE RESTAURATEUR", "sample_win": "Café gourmand offert"},
    {"slug": "coiffeur", "label": "Salons de Coiffure & Barbiers", "eyebrow": "SPÉCIAL COIFFEUR & BARBER", "sample_win": "Soin au bac offert"},
    {"slug": "institut-de-beaute", "label": "Instituts de Beauté & Laser", "eyebrow": "BEAUTÉ & ESTHÉTIQUE", "sample_win": "-15% prochain soin"},
    {"slug": "pizzeria-a-emporter", "label": "Pizzerias, Burgers & Street-Food", "eyebrow": "SNACKING & FAST-CASUAL", "sample_win": "Boisson ou dessert offert"},
    {"slug": "boulangerie", "label": "Boulangeries & Coffee Shops", "eyebrow": "BOULANGERIE & COFFEE", "sample_win": "Viennoiserie offerte"},
    {"slug": "escape-game", "label": "Escape Games & Loisirs Indoor", "eyebrow": "LOISIRS & ESCAPE GAME", "sample_win": "-10% prochaine mission"},
    {"slug": "bowling", "label": "Bowlings, Kartings & Laser Games", "eyebrow": "COMPLEXES DE LOISIRS", "sample_win": "1 partie offerte au retour"},
    {"slug": "salle-de-sport", "label": "Salles de Sport & Studios Fitness", "eyebrow": "FITNESS & COACHING", "sample_win": "1 séance ami offerte"},
    {"slug": "bar-a-ongles", "label": "Bars à Ongles & Prothésistes", "eyebrow": "PROTHÉSISTE ONGULAIRE", "sample_win": "Nail art offert au retour"},
    {"slug": "garage-automobile", "label": "Centres Auto, Lavage & Garages", "eyebrow": "CENTRE AUTO & GARAGE", "sample_win": "Contrôle niveaux offert"},
    {"slug": "opticien", "label": "Opticiens & Boutiques Spécialisées", "eyebrow": "COMMERCE & OPTIQUE", "sample_win": "-15% paire solaire"},
    {"slug": "fleuriste", "label": "Fleuristes & Concept Stores", "eyebrow": "BOUTIQUE DE PROXIMITÉ", "sample_win": "Tige de saison offerte"},
]

# 5 High-Retention TikTok B2B Communication Angles
COMMUNICATION_AXES = [
    {
        "id": "STOP_QR_MORT",
        "name": "Pourquoi personne ne scanne une plaque Avis Google classique",
        "directive": "Montre pourquoi un chevalet 'Laissez-nous un avis' classique est ignoré par 95% des clients pressés, alors qu'une roue interactive en 15 secondes déclenche une file de sourires et d'avis 5 étoiles en caisse.",
    },
    {
        "id": "LOT_2E_VISITE_MARGE",
        "name": "L'astuce du cadeau à 0€ de perte sur l'addition du jour",
        "directive": "Explique le secret financier : le lot gagné sur la roue n'est valable que lors de la PROCHAINE visite. Résultat : 0€ de remise sur le ticket du jour, un avis Google 5 étoiles immédiat, et un client qui revient dépenser une 2e fois.",
    },
    {
        "id": "TOP3_GOOGLE_MAPS",
        "name": "Passer devant le concurrent d'en face sur Google Maps",
        "directive": "Parle de la bataille locale sur Google Maps : ce n'est pas toujours le meilleur artisan qui rafle les nouveaux passants, c'est celui qui récolte des avis frais chaque semaine en pilote automatique.",
    },
    {
        "id": "ANTI_COMMISSION_PLATEFORMES",
        "name": "Réduire la dépendance aux plateformes à commission (TheFork, UberEats, Planity)",
        "directive": "Montre comment convertir un client venu une fois via une plateforme en abonné Instagram/TikTok fidèle et en avis Google 5 étoiles en 15 secondes sur place, pour qu'il réserve en direct la fois suivante.",
    },
    {
        "id": "DEMO_15_SECONDES_CAISSE",
        "name": "POV : Les 15 secondes d'attente au comptoir qui doublent vos avis",
        "directive": "Fais vivre la scène concrète côté client pendant qu'il attend sa commande ou l'addition : scan du QR code sans appli -> avis Google / follow -> la roue tourne -> il repart avec son bon cadeau pour revenir.",
    },
]


class TikTokVideoScript(BaseModel):
    visual_eyebrow: str = Field(description="Short uppercase badge (2-4 words max, no emoji, e.g. 'ASTUCE RESTAURATEUR')")
    top_headline: str = Field(description="Big punchy poster title at top of 9:16 screen (6-10 words max, no emoji)")
    act1_hook_spoken: str = Field(description="Spoken sentence 1 (0-4s): direct scroll-stopping hook calling out the merchant profession (12-20 words)")
    act1_subtitle: str = Field(description="Short punchy on-screen subtitle for Act 1 (6-11 words max)")
    act2_proof_spoken: str = Field(description="Spoken sentence 2 (4-12s): concrete 15-second QR wheel mechanism + next-visit margin trick (22-34 words)")
    act2_subtitle: str = Field(description="Short punchy on-screen subtitle for Act 2 (8-14 words max)")
    act3_cta_spoken: str = Field(description="Spoken sentence 3 (12-16s): direct call to test free for 7 days on spintokeep point com (10-16 words)")
    act3_subtitle: str = Field(description="Short punchy on-screen subtitle for Act 3 (6-10 words max)")
    wheel_slices: list[str] = Field(description="Exactly 6 ultra-short prize labels for the wheel segments (2-3 words max each, 12-16 chars max, e.g. 'Cafe offert', '-10% retour', 'Dessert offert', 'Soin offert', 'Boisson offerte', 'Surprise VIP')")
    winning_slice_index: int = Field(description="Index from 0 to 5 of the best margin-safe prize slice to land on")
    tiktok_caption: str = Field(description="Engaging TikTok & Reels caption (45-85 words) ending with link-in-bio / spintokeep.com mention and 5 targeted hashtags (#commercant #avisgoogle etc.)")
    youtube_shorts_title: str = Field(description="SEO YouTube Shorts title under 70 chars ending with #Shorts")


def clean_drawable_text(s: str) -> str:
    """Removes astral color emojis that render as boxes in Pillow Linux fonts while keeping French/PT/ES accents."""
    out = re.sub(r"[\U00010000-\U0010ffff]", "", str(s or "")).replace("\ufe0f", "")
    return re.sub(r"\s+", " ", out).strip()


def atomic_write(path: Path, content: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(content, encoding="utf-8")
    tmp.replace(path)


def _discover_models(client) -> list[str]:
    bad = ("embedding", "imagen", "veo", "tts", "audio", "live", "vision", "gemma", "1.0", "1.5")
    found = []
    try:
        for m in client.models.list():
            mid = (getattr(m, "name", "") or "").replace("models/", "").strip()
            if mid.lower().startswith("gemini-") and not any(b in mid.lower() for b in bad):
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
        raise RuntimeError("Secret GEMINI_API_KEY manquant dans GitHub Actions.")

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
                        temperature=0.6,
                    ),
                )
                _PINNED_MODEL = model_name
                print(f"  [Gemini] Script TikTok généré en 1 appel via {model_name}")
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
            for dm in _discover_models(client):
                if dm not in _DEAD_MODELS and dm not in candidates:
                    candidates.append(dm)
    raise RuntimeError(f"Échec Gemini sur tous les modèles : {last_err}")


def pick_next_sector_and_angle(t_state: dict) -> tuple[dict, dict]:
    cursor = int(t_state.get("matrix_cursor", 0))
    sector = PRIORITY_TIKTOK_SECTORS[cursor % len(PRIORITY_TIKTOK_SECTORS)]
    # Step by coprime offset so every sector gets paired with different angles across cycles
    angle = COMMUNICATION_AXES[(cursor * 2) % len(COMMUNICATION_AXES)]
    t_state["matrix_cursor"] = cursor + 1
    return sector, angle


# ==============================================================================
# AUDIO ENGINE: Neural Voiceover (`edge-tts` -> `gTTS` fallback) + Wheel Clicks
# ==============================================================================
async def _synth_edge_tts_segment(text: str, voice: str, out_mp3: Path):
    import edge_tts
    comm = edge_tts.Communicate(text=text, voice=voice, rate="+6%")
    await comm.save(str(out_mp3))


def synthesize_voice_segment(text: str, market_cfg: dict, out_wav: Path, ffmpeg_bin: str) -> float:
    """Synthesizes 1 spoken act to mono 44.1kHz WAV and returns its exact duration in seconds."""
    mp3_tmp = out_wav.with_suffix(".mp3")
    succeeded = False

    for voice_name in (market_cfg["voice_primary"], market_cfg["voice_backup"]):
        try:
            asyncio.run(_synth_edge_tts_segment(text, voice_name, mp3_tmp))
            if mp3_tmp.is_file() and mp3_tmp.stat().st_size > 800:
                succeeded = True
                break
        except Exception as exc:
            print(f"  [TTS] Info edge-tts ({voice_name}): {exc}")

    if not succeeded:
        try:
            from gtts import gTTS
            lang_short = market_cfg["voice_primary"].split("-")[0]
            gTTS(text=text, lang=lang_short).save(str(mp3_tmp))
            succeeded = mp3_tmp.is_file() and mp3_tmp.stat().st_size > 500
        except Exception as exc:
            print(f"  [TTS] Info gTTS fallback: {exc}")

    if succeeded and ffmpeg_bin:
        subprocess.run(
            [
                ffmpeg_bin, "-y", "-i", str(mp3_tmp),
                "-af", "silenceremove=start_periods=1:start_silence=0.05:start_threshold=-45dB,apad=pad_dur=0.22",
                "-ar", "44100", "-ac", "1", str(out_wav),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    else:
        # Safe silent WAV fallback (4.5s) so video assembly never crashes
        sr = 44100
        n_samples = int(4.5 * sr)
        with wave.open(str(out_wav), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sr)
            wf.writeframes(b"\x00\x00" * n_samples)

    with wave.open(str(out_wav), "rb") as wf:
        return wf.getnframes() / float(wf.getframerate())


def build_master_soundtrack(
    seg_wavs: list[Path],
    total_duration: float,
    spin_end_sec: float,
    win_Idx: int,
    out_master_wav: Path,
):
    """Combines the 3 voiceover WAVs + tactile mechanical wheel-tick clicks + win chime (100% royalty-free)."""
    sr = 44100
    total_samples = int(math.ceil(total_duration * sr))
    pcm = [0.0] * total_samples

    # 1. Lay down voice segments sequentially
    cursor_sample = int(0.15 * sr)
    act_windows: list[tuple[float, float]] = []
    for w_path in seg_wavs:
        with wave.open(str(w_path), "rb") as wf:
            raw = wf.readframes(wf.getnframes())
            samples = struct.unpack(f"<{len(raw)//2}h", raw)
        start_t = cursor_sample / sr
        for i, val in enumerate(samples):
            pos = cursor_sample + i
            if pos < total_samples:
                pcm[pos] += val / 32768.0
        cursor_sample += len(samples) + int(0.12 * sr)
        end_t = min(total_duration, cursor_sample / sr)
        act_windows.append((start_t, end_t))

    # 2. Add subtle wooden/mechanical wheel ticks synchronized with wheel rotation
    total_rot_deg = 360.0 * 4.0 + (360.0 - (win_Idx * 60.0 + 30.0))
    prev_pegs = 0
    dt = 0.01
    t = 0.1
    while t < spin_end_sec:
        u = min(1.0, t / spin_end_sec)
        eased = 1.0 - pow(1.0 - u, 3.4)
        ang = total_rot_deg * eased
        pegs = int(ang // 60.0)
        if pegs > prev_pegs:
            prev_pegs = pegs
            click_pos = int(t * sr)
            click_len = int(0.018 * sr)
            for k in range(click_len):
                if click_pos + k < total_samples:
                    env = math.exp(-k / (0.004 * sr))
                    pcm[click_pos + k] += 0.16 * env * math.sin(2.0 * math.pi * 1150.0 * (k / sr))
        t += dt

    # 3. Pleasant 2-note celebratory win chime right when wheel lands
    chime_start = int(spin_end_sec * sr)
    for note_offset_s, freq in ((0.0, 587.33), (0.09, 880.0)):
        p0 = chime_start + int(note_offset_s * sr)
        n_len = int(0.28 * sr)
        for k in range(n_len):
            if p0 + k < total_samples:
                env = math.exp(-k / (0.08 * sr))
                pcm[p0 + k] += 0.15 * env * math.sin(2.0 * math.pi * freq * (k / sr))

    # Normalize & export 16-bit WAV
    packed = bytearray(total_samples * 2)
    for i, v in enumerate(pcm):
        clamped = max(-0.97, min(0.97, v))
        struct.pack_into("<h", packed, i * 2, int(clamped * 32767))

    with wave.open(str(out_master_wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(bytes(packed))

    return act_windows


# ==============================================================================
# VIDEO GRAPHICS ENGINE: 1080x1920 (9:16) Neo-Brutalist Animated Wheel + Captions
# ==============================================================================
def load_font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont:
    cache_dir = Path("/tmp/stk_fonts")
    cache_dir.mkdir(parents=True, exist_ok=True)
    ttf_name = "Outfit-ExtraBold.ttf" if bold else "Outfit-SemiBold.ttf"
    ttf_path = cache_dir / ttf_name
    if not ttf_path.is_file():
        url = (
            "https://github.com/Outfitio/Outfit-Fonts/raw/main/fonts/ttf/Outfit-ExtraBold.ttf"
            if bold
            else "https://github.com/Outfitio/Outfit-Fonts/raw/main/fonts/ttf/Outfit-Medium.ttf"
        )
        try:
            urllib.request.urlretrieve(url, str(ttf_path))
        except Exception:
            pass
    for fp in [
        str(ttf_path),
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]:
        if Path(fp).is_file():
            try:
                return ImageFont.truetype(fp, size=size)
            except Exception:
                continue
    return ImageFont.load_default()


def wrap_lines(draw: ImageDraw.ImageDraw, text: str, font, max_w: int) -> list[str]:
    words = clean_drawable_text(text).split()
    lines, curr = [], []
    for w in words:
        cand = " ".join(curr + [w])
        bb = draw.textbbox((0, 0), cand, font=font)
        if (bb[2] - bb[0]) <= max_w or not curr:
            curr.append(w)
        else:
            lines.append(" ".join(curr))
            curr = [w]
    if curr:
        lines.append(" ".join(curr))
    return lines


def build_wheel_sprite(slices: list[str], diameter: int = 700) -> Image.Image:
    """Pre-renders a high-res supersampled RGBA prize wheel sprite once so rotating 480 frames is ultra-fast."""
    ss = 2
    D = diameter * ss
    cx = cy = D // 2
    R = D // 2 - 12
    sprite = Image.new("RGBA", (D, D), (0, 0, 0, 0))
    draw = ImageDraw.Draw(sprite)

    palette = ["#5839C9", "#F8E4A3", "#FF4757", "#12C998", "#EDE8FF", "#F59E0B"]
    fg_cols = ["#FFFFFF", "#1E1F22", "#FFFFFF", "#1E1F22", "#1E1F22", "#1E1F22"]
    labels = (slices + ["Cafe offert", "-10% retour", "Avis 5★", "Dessert", "Boisson", "Surprise"])[:6]
    f_lbl = load_font(25 * ss, bold=True)

    # Outer rim
    draw.ellipse([4, 4, D - 4, D - 4], fill="#1E1F22")

    for i in range(6):
        # Place slice 0 starting at -90 deg (12 o'clock) clockwise
        a0 = -90 + i * 60
        a1 = a0 + 60
        draw.pieslice([18, 18, D - 18, D - 18], start=a0, end=a1, fill=palette[i], outline="#1E1F22", width=4 * ss)

        # Draw slice label rotated radially along bisector
        mid_deg = a0 + 30
        txt = clean_drawable_text(labels[i])[:15]
        txt_layer = Image.new("RGBA", (320 * ss, 70 * ss), (0, 0, 0, 0))
        td = ImageDraw.Draw(txt_layer)
        bb = td.textbbox((0, 0), txt, font=f_lbl)
        tw, th = bb[2] - bb[0], bb[3] - bb[1]
        td.text(((320 * ss - tw) // 2, (70 * ss - th) // 2), txt, font=f_lbl, fill=fg_cols[i])

        rot_angle = -(mid_deg)
        if 90 < (mid_deg % 360) < 270:
            rot_angle += 180
        rotated_txt = txt_layer.rotate(rot_angle, expand=True, resample=Image.Resampling.BICUBIC)

        rad = math.radians(mid_deg)
        r_mid = R * 0.60
        px = int(cx + r_mid * math.cos(rad) - rotated_txt.width / 2)
        py = int(cy + r_mid * math.sin(rad) - rotated_txt.height / 2)
        sprite.alpha_composite(rotated_txt, (px, py))

    # Rim pegs & center hub
    for i in range(12):
        ang = math.radians(-90 + i * 30)
        px = int(cx + (R - 6) * math.cos(ang))
        py = int(cy + (R - 6) * math.sin(ang))
        draw.ellipse([px - 10, py - 10, px + 10, py + 10], fill="#FFFFFF", outline="#1E1F22", width=4)

    hub_r = 66 * ss
    draw.ellipse([cx - hub_r, cy - hub_r, cx + hub_r, cy + hub_r], fill="#FFFFFF", outline="#1E1F22", width=5 * ss)
    draw.ellipse([cx - 26 * ss, cy - 26 * ss, cx + 26 * ss, cy + 26 * ss], fill="#FF4757", outline="#1E1F22", width=3 * ss)

    return sprite.resize((diameter, diameter), Image.Resampling.LANCZOS)


def render_tiktok_frame(
    base_bg: Image.Image,
    wheel_sprite: Image.Image,
    wheel_angle_deg: float,
    active_subtitle: str,
    act_index: int,
    show_win_popup: bool,
    winning_label: str,
    win_popup_title: str,
    fonts: dict,
) -> Image.Image:
    """Composites a single 1080x1920 frame in ~6ms."""
    frame = base_bg.copy()
    draw = ImageDraw.Draw(frame)

    # 1. Rotate & paste prize wheel centered at (540, 835)
    w_cx, w_cy = 540, 835
    rot_wheel = wheel_sprite.rotate(-wheel_angle_deg, resample=Image.Resampling.BILINEAR)
    # Hard Neo-Brutalist wheel drop shadow
    draw.ellipse(
        [w_cx - 350 + 12, w_cy - 350 + 14, w_cx + 350 + 12, w_cy + 350 + 14],
        fill="#1E1F22",
    )
    frame.paste(rot_wheel, (w_cx - 350, w_cy - 350), rot_wheel)

    # Top pointer arrow at 12 o'clock
    ptr_y = w_cy - 358
    draw.polygon(
        [(w_cx - 30, ptr_y - 26), (w_cx + 30, ptr_y - 26), (w_cx, ptr_y + 34)],
        fill="#FF4757",
        outline="#1E1F22",
    )
    draw.line([(w_cx - 30, ptr_y - 26), (w_cx + 30, ptr_y - 26), (w_cx, ptr_y + 34), (w_cx - 30, ptr_y - 26)], fill="#1E1F22", width=5)

    # 2. Winning prize celebratory popup banner during Act 3
    if show_win_popup:
        pop_w, pop_h = 760, 128
        px1, py1 = (1080 - pop_w) // 2, w_cy - 64
        draw.rounded_rectangle([px1 + 8, py1 + 8, px1 + pop_w + 8, py1 + pop_h + 8], radius=28, fill="#1E1F22")
        draw.rounded_rectangle([px1, py1, px1 + pop_w, py1 + pop_h], radius=28, fill="#12C998", outline="#1E1F22", width=5)

        t1 = clean_drawable_text(win_popup_title)
        b1 = draw.textbbox((0, 0), t1, font=fonts["pop_sm"])
        draw.text((540 - (b1[2] - b1[0]) // 2, py1 + 18), t1, font=fonts["pop_sm"], fill="#1E1F22")

        t2 = f"★ {clean_drawable_text(winning_label).upper()} ★"
        b2 = draw.textbbox((0, 0), t2, font=fonts["pop_lg"])
        draw.text((540 - (b2[2] - b2[0]) // 2, py1 + 56), t2, font=fonts["pop_lg"], fill="#FFFFFF")

    # 3. TikTok Safe-Zone Dynamic Subtitle Card (x: 72..935 avoids right-side icons; y: 1265..1525 avoids bottom caption)
    sub_x1, sub_x2 = 72, 948
    sub_y1 = 1268
    sub_lines = wrap_lines(draw, active_subtitle, fonts["sub"], (sub_x2 - sub_x1) - 56)[:3]
    line_h = 54
    box_h = max(130, 48 + len(sub_lines) * line_h)
    sub_bg = ["#FFFFFF", "#F8E4A3", "#EDE8FF"][act_index % 3]

    draw.rounded_rectangle([sub_x1 + 8, sub_y1 + 8, sub_x2 + 8, sub_y1 + box_h + 8], radius=28, fill="#1E1F22")
    draw.rounded_rectangle([sub_x1, sub_y1, sub_x2, sub_y1 + box_h], radius=28, fill=sub_bg, outline="#1E1F22", width=5)

    curr_y = sub_y1 + (box_h - len(sub_lines) * line_h) // 2 + 2
    for ln in sub_lines:
        bb = draw.textbbox((0, 0), ln, font=fonts["sub"])
        lx = sub_x1 + ((sub_x2 - sub_x1) - (bb[2] - bb[0])) // 2
        draw.text((lx, curr_y), ln, font=fonts["sub"], fill="#1E1F22")
        curr_y += line_h

    return frame


def build_static_background(script: TikTokVideoScript, market_cfg: dict, fonts: dict) -> Image.Image:
    """Builds the crisp 1080x1920 Neo-Brutalist SpinToKeep stage background once."""
    W, H = 1080, 1920
    bg = Image.new("RGB", (W, H), "#F7F6FC")
    draw = ImageDraw.Draw(bg)

    # Top header block (safe below TikTok status bar y=110)
    hl_lines = wrap_lines(draw, script.top_headline, fonts["h1"], W - 144)[:3]
    band_bottom = 225 + len(hl_lines) * 62 + 32
    draw.rectangle([0, 0, W, band_bottom], fill="#EDE8FF")
    draw.line([(0, band_bottom), (W, band_bottom)], fill="#1E1F22", width=5)

    # Eyebrow tag top-left (y=118)
    pad = 72
    eb_txt = clean_drawable_text(script.visual_eyebrow).upper()[:28]
    eb_bb = draw.textbbox((0, 0), eb_txt, font=fonts["tag"])
    eb_w = (eb_bb[2] - eb_bb[0]) + 44
    draw.rounded_rectangle([pad + 5, 118 + 5, pad + eb_w + 5, 174 + 5], radius=28, fill="#1E1F22")
    draw.rounded_rectangle([pad, 118, pad + eb_w, 174], radius=28, fill="#F8E4A3", outline="#1E1F22", width=4)
    draw.text((pad + 22, 131), eb_txt, font=fonts["tag"], fill="#1E1F22")

    # Brand pill top-right with vector target icon
    br_txt = "SpinToKeep"
    bb = draw.textbbox((0, 0), br_txt, font=fonts["tag"])
    bw = (bb[2] - bb[0]) + 70
    bx = W - pad - bw
    draw.rounded_rectangle([bx, 118, bx + bw, 174], radius=28, fill="#FFFFFF", outline="#1E1F22", width=4)
    draw.ellipse([bx + 16, 134, bx + 40, 158], fill="#FF4757", outline="#1E1F22", width=3)
    draw.ellipse([bx + 23, 141, bx + 33, 151], fill="#FFFFFF")
    draw.text((bx + 48, 131), br_txt, font=fonts["tag"], fill="#5839C9")

    # Top Headline
    hy = 204
    for ln in hl_lines:
        draw.text((pad, hy), ln, font=fonts["h1"], fill="#1E1F22")
        hy += 62

    # Bottom CTA Pill inside TikTok Safe Zone (y=1565..1655, well above TikTok bottom description overlay)
    cta_x1, cta_x2 = 72, 948
    cta_y1, cta_y2 = 1560, 1648
    draw.rounded_rectangle([cta_x1 + 7, cta_y1 + 7, cta_x2 + 7, cta_y2 + 7], radius=44, fill="#1E1F22")
    draw.rounded_rectangle([cta_x1, cta_y1, cta_x2, cta_y2], radius=44, fill="#5839C9", outline="#1E1F22", width=5)
    cta_str = f"▶ {clean_drawable_text(market_cfg['cta_domain_badge'])}"
    cb = draw.textbbox((0, 0), cta_str, font=fonts["cta"])
    draw.text((cta_x1 + ((cta_x2 - cta_x1) - (cb[2] - cb[0])) // 2, cta_y1 + 24), cta_str, font=fonts["cta"], fill="#FFFFFF")

    return bg


def render_full_mp4_video(script: TikTokVideoScript, market_cfg: dict, out_mp4: Path) -> dict:
    """Synthesizes voiceover + renders 30 FPS 1080x1920 H.264/AAC MP4 via FFmpeg stdin pipe."""
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        raise RuntimeError("FFmpeg introuvable sur le runner.")

    if TMP_WORK_DIR.exists():
        shutil.rmtree(TMP_WORK_DIR)
    TMP_WORK_DIR.mkdir(parents=True)

    # 1. Generate 3 spoken acts
    seg1 = TMP_WORK_DIR / "act1.wav"
    seg2 = TMP_WORK_DIR / "act2.wav"
    seg3 = TMP_WORK_DIR / "act3.wav"
    d1 = synthesize_voice_segment(script.act1_hook_spoken, market_cfg, seg1, ffmpeg_bin)
    d2 = synthesize_voice_segment(script.act2_proof_spoken, market_cfg, seg2, ffmpeg_bin)
    d3 = synthesize_voice_segment(script.act3_cta_spoken, market_cfg, seg3, ffmpeg_bin)

    total_dur = max(12.0, min(26.0, 0.15 + d1 + 0.12 + d2 + 0.12 + d3 + 0.75))
    spin_end_sec = 0.15 + d1 + 0.12 + d2  # Wheel lands right at the start of Act 3 CTA!
    win_idx = max(0, min(5, int(script.winning_slice_index)))

    master_wav = TMP_WORK_DIR / "master_audio.wav"
    act_windows = build_master_soundtrack([seg1, seg2, seg3], total_dur, spin_end_sec, win_idx, master_wav)

    # 2. Prepare graphics assets once
    fonts = {
        "tag": load_font(24, bold=True),
        "h1": load_font(48, bold=True),
        "sub": load_font(38, bold=True),
        "cta": load_font(31, bold=True),
        "pop_sm": load_font(23, bold=True),
        "pop_lg": load_font(36, bold=True),
    }
    base_bg = build_static_background(script, market_cfg, fonts)
    slices_clean = [clean_drawable_text(s) for s in (script.wheel_slices or [])][:6]
    while len(slices_clean) < 6:
        slices_clean.append("Cadeau VIP")
    wheel_sprite = build_wheel_sprite(slices_clean, diameter=700)

    # Target final angle so slice `win_idx` bisector (`-90 + win_idx*60 + 30`) lands under top pointer (-90 deg)
    total_rot_deg = 360.0 * 4.0 + (360.0 - (win_idx * 60.0 + 30.0))

    fps = 30
    total_frames = int(round(total_dur * fps))
    out_mp4.parent.mkdir(parents=True, exist_ok=True)

    cmd = [
        ffmpeg_bin, "-y",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "1080x1920", "-r", str(fps), "-i", "-",
        "-i", str(master_wav),
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "128k",
        "-movflags", "+faststart", "-shortest",
        str(out_mp4),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)

    subtitles = [script.act1_subtitle, script.act2_subtitle, script.act3_subtitle]
    t_act2_start = act_windows[1][0] if len(act_windows) > 1 else d1
    t_act3_start = act_windows[2][0] if len(act_windows) > 2 else (d1 + d2)

    for f_idx in range(total_frames):
        t = f_idx / float(fps)
        if t < spin_end_sec:
            u = min(1.0, t / spin_end_sec)
            ang = total_rot_deg * (1.0 - pow(1.0 - u, 3.4))
            show_win = False
        else:
            ang = total_rot_deg
            show_win = True

        if t < t_act2_start:
            act_i = 0
        elif t < t_act3_start:
            act_i = 1
        else:
            act_i = 2

        img = render_tiktok_frame(
            base_bg=base_bg,
            wheel_sprite=wheel_sprite,
            wheel_angle_deg=ang,
            active_subtitle=subtitles[act_i],
            act_index=act_i,
            show_win_popup=show_win,
            winning_label=slices_clean[win_idx],
            win_popup_title=market_cfg["win_popup_title"],
            fonts=fonts,
        )
        proc.stdin.write(img.tobytes())

    proc.stdin.close()
    stderr_bytes = proc.stderr.read()
    ret = proc.wait()
    if ret != 0:
        raise RuntimeError(f"Erreur FFmpeg ({ret}): {stderr_bytes.decode('utf-8', errors='ignore')[-600:]}")

    size_mb = round(out_mp4.stat().st_size / (1024 * 1024), 2)
    print(f"  [Video] MP4 1080x1920 généré : {out_mp4} ({total_dur:.1f}s, {total_frames} frames, {size_mb} Mo)")
    return {"duration_sec": round(total_dur, 1), "size_mb": size_mb}


# ==============================================================================
# BUFFER DECEMBER 2026 API CLIENT: Tus Upload + GraphQL Auto-Publishing
# ==============================================================================
def buffer_graphql(api_key: str, query: str, variables: dict | None = None) -> dict:
    payload = {"query": query}
    if variables is not None:
        payload["variables"] = variables
    req = urllib.request.Request(
        BUFFER_GRAPHQL_ENDPOINT,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
            "User-Agent": "SpinToKeep-TikTokAgent/1.0",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if data.get("errors"):
        raise RuntimeError(f"Buffer GraphQL errors: {data['errors']}")
    return data.get("data") or {}


def upload_mp4_to_buffer_tus(api_key: str, org_id: str, mp4_path: Path) -> str:
    """
    Uploads MP4 directly to Buffer's Tus upload service (`https://uploads.buffer.com/uploads`).
    Handles both single-request creation-with-upload (201/200 JSON) and 2-step Tus (POST -> Location -> PATCH).
    """
    video_bytes = mp4_path.read_bytes()
    b64_fn = base64.b64encode(mp4_path.name.encode("utf-8")).decode("ascii")
    b64_org = base64.b64encode(org_id.encode("utf-8")).decode("ascii")
    upload_meta = f"filename {b64_fn},organizationId {b64_org}"

    req = urllib.request.Request(
        BUFFER_TUS_UPLOAD_ENDPOINT,
        data=video_bytes,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Tus-Resumable": "1.0.0",
            "Content-Type": "application/offset+octet-stream",
            "Upload-Length": str(len(video_bytes)),
            "Upload-Metadata": upload_meta,
            "User-Agent": "SpinToKeep-TikTokAgent/1.0",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        status_code = resp.status
        loc_header = resp.headers.get("Location") or ""
        raw_body = resp.read().decode("utf-8", errors="ignore").strip()

    asset_obj = json.loads(raw_body) if raw_body.startswith("{") else {}

    # If server created an empty upload resource (201 with Location and no JSON body), send bytes via Tus PATCH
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
                "User-Agent": "SpinToKeep-TikTokAgent/1.0",
            },
            method="PATCH",
        )
        with urllib.request.urlopen(patch_req, timeout=120) as p_resp:
            p_body = p_resp.read().decode("utf-8", errors="ignore").strip()
            asset_obj = json.loads(p_body) if p_body.startswith("{") else {}

    asset_id = asset_obj.get("id")
    if not asset_id:
        raise RuntimeError(f"Upload Buffer Tus incomplet (HTTP {status_code}) : {raw_body[:300]}")

    # Wait if Buffer marks the video as 'processing'
    if asset_obj.get("status") == "processing":
        wait_s = 5
        for _ in range(5):
            time.sleep(wait_s)
            q = f'query CheckAsset {{ assets(input: {{ ids: ["{asset_id}"] }}) {{ id status }} }}'
            d = buffer_graphql(api_key, q)
            items = d.get("assets") or []
            if items and items[0].get("status") == "ready":
                break
            wait_s = min(30, wait_s * 2)

    print(f"  [Buffer Tus] Vidéo uploadée avec succès -> asset_id={asset_id}")
    return asset_id


def publish_video_via_buffer(api_key: str, mp4_path: Path, script: TikTokVideoScript, dry_run: bool) -> list[dict]:
    """Discovers Organization + active video channels (TikTok, IG Reels, YouTube Shorts) and schedules the video."""
    org_data = buffer_graphql(api_key, "query GetOrgs { account { organizations { id name } } }")
    orgs = ((org_data.get("account") or {}).get("organizations")) or []
    if not orgs:
        raise RuntimeError("Aucune organisation trouvée sur ce compte Buffer.")
    org_id = orgs[0]["id"]

    ch_query = f"""
    query GetChannels {{
      channels(input: {{ organizationId: "{org_id}", filter: {{ isLocked: false }} }}) {{
        id
        name
        displayName
        service
        isQueuePaused
      }}
    }}
    """
    ch_data = buffer_graphql(api_key, ch_query)
    all_channels = ch_data.get("channels") or []

    allowed_services = {
        s.strip().lower()
        for s in os.environ.get("BUFFER_SERVICES", "tiktok,linkedin,instagram,youtube").split(",")
        if s.strip()
    }
    target_channels = [c for c in all_channels if str(c.get("service", "")).lower() in allowed_services]
    if not target_channels:
        found_names = [f"{c.get('service')}:{c.get('displayName')}" for c in all_channels]
        raise RuntimeError(
            f"Aucun canal vidéo actif ({allowed_services}) connecté dans Buffer. Canaux trouvés : {found_names}"
        )

    # Upload video ONCE to Buffer, then reuse the same asset_id across TikTok + Reels + Shorts!
    asset_id = upload_mp4_to_buffer_tus(api_key, org_id, mp4_path)

    preferred_mode = os.environ.get("BUFFER_POST_MODE", "addToQueue").strip() or "addToQueue"
    results = []

    mutation = """
    mutation CreateVideoPost($input: CreatePostInput!) {
      createPost(input: $input) {
        ... on PostActionSuccess {
          post {
            id
            text
          }
        }
        ... on MutationError {
          message
        }
      }
    }
    """

    linkedin_post_text = (
        f"{script.top_headline}\n\n"
        f"• {script.act1_subtitle}\n"
        f"• {script.act2_subtitle}\n"
        f"• {script.act3_subtitle}\n\n"
        f"👉 Essai gratuit 7 jours (sans carte bancaire) : https://www.spintokeep.com/\n"
        f"#SpinToKeep #AvisGoogle #FidelisationClient #CommerceLocal #CRO"
    )

    for ch in target_channels:
        srv = str(ch.get("service", "")).lower()
        if srv == "youtube":
            caption = script.youtube_shorts_title
        elif srv == "linkedin":
            caption = linkedin_post_text
        else:
            caption = script.tiktok_caption
        mode_to_use = "shareNow" if ch.get("isQueuePaused") and not dry_run else preferred_mode

        post_input = {
            "text": caption,
            "channelId": ch["id"],
            "schedulingType": "automatic",
            "mode": mode_to_use,
            "assets": [
                {
                    "video": {
                        "id": asset_id,
                        "metadata": {"thumbnailOffset": 2000},
                    }
                }
            ],
        }
        if dry_run:
            post_input["saveToDraft"] = True

        resp = buffer_graphql(api_key, mutation, variables={"input": post_input})
        res_node = resp.get("createPost") or {}

        # Automatic fallback: if Buffer Free 10-post queue is full, publish immediately with shareNow!
        if "message" in res_node and not dry_run and mode_to_use == "addToQueue":
            print(f"  [Buffer] File pleine sur {srv} ({res_node['message']}), bascule automatique en shareNow...")
            post_input["mode"] = "shareNow"
            resp = buffer_graphql(api_key, mutation, variables={"input": post_input})
            res_node = resp.get("createPost") or {}

        if "post" in res_node:
            pid = res_node["post"]["id"]
            print(f"  [Buffer -> {srv.upper()}] Succès ({'BROUILLON' if dry_run else post_input['mode']}) : post_id={pid}")
            results.append({"service": srv, "channel": ch.get("displayName"), "post_id": pid, "status": "ok"})
        else:
            err_m = res_node.get("message", "Erreur inconnue")
            print(f"  [Buffer -> {srv.upper()}] Avertissement : {err_m}")
            results.append({"service": srv, "channel": ch.get("displayName"), "error": err_m, "status": "error"})

    return results


def main():
    repo_root = Path.cwd()
    market_code = os.environ.get("TARGET_MARKET", "FR").strip().upper()
    market_cfg = MARKET_CONFIG.get(market_code, MARKET_CONFIG["FR"])
    dry_run = os.environ.get("DRY_RUN", "false").strip().lower() == "true"
    force_run = os.environ.get("FORCE_POST", "false").strip().lower() == "true"

    t_state = (
        json.loads(TIKTOK_STATE_FILE.read_text(encoding="utf-8"))
        if TIKTOK_STATE_FILE.is_file()
        else {"matrix_cursor": 0, "history": []}
    )

    today_str = date.today().isoformat()
    if t_state.get("last_run_date") == today_str and not force_run and not dry_run:
        print(f"[SpinToKeep TikTok Agent] Vidéo du {today_str} déjà produite — protection des quotas Gemini & Buffer.")
        return

    sector, angle = pick_next_sector_and_angle(t_state)
    candidate_path = f"{market_cfg['base_path']}/{sector['slug']}/"
    if not (repo_root / candidate_path.strip("/") / "index.html").is_file():
        candidate_path = market_cfg["home_path"]
    target_url = f"https://{DEFAULT_HOST}{candidate_path}"

    print(f"[SpinToKeep TikTok Agent] Marché={market_code} | Cible={sector['label']} | Axe={angle['id']}")

    prompt = f"""Tu es un expert TikTok B2B et directeur commercial de Spin To Keep (https://www.spintokeep.com), la roulette digitale par QR code en point de vente qui aide les commerçants à récolter beaucoup plus d'avis Google 5 étoiles, d'abonnés Instagram/TikTok et à faire revenir leurs clients (essai gratuit 7 jours sans carte bancaire).

Langue obligatoire : {market_cfg['lang_name']}
Métier ciblé aujourd'hui : {sector['label']} (badge visuel suggéré : {sector['eyebrow']}, exemple de lot rentable : {sector['sample_win']})
Axe psychologique du jour : {angle['name']} — {angle['directive']}

Règles strictes pour une rétention TikTok maximale :
1) L'accroche parlée (act1_hook_spoken) doit interpeller directement le gérant de ce métier dès la 1re seconde avec un problème concret de son comptoir/salle (aucun bonjour mou, aucune intro générique).
2) Le coeur (act2_proof_spoken) explique le mécanisme concret en 15 secondes + l'astuce du lot valable uniquement à la prochaine visite pour protéger la marge.
3) L'appel à l'action (act3_cta_spoken) invite à tester gratuitement pendant 7 jours sur spintokeep point com (écris 'spintokeep point com' dans le texte parlé pour une prononciation vocale parfaite, et 'spintokeep.com' dans les sous-titres/légendes).
4) Les 6 cases de la roue (wheel_slices) doivent être ultra-courtes (2 mots max, <= 14 caractères, sans emoji) et adaptées à ce métier précis."""

    script = call_gemini_once(prompt, TikTokVideoScript)
    vid_meta = render_full_mp4_video(script, market_cfg, OUTPUT_MP4_PATH)

    buffer_key = (os.environ.get("BUFFER_API_KEY") or "dz0ZWpWz7aAXclFluuhZ6fonyTQFi5jF4mQgQxl2J3_").strip()
    publish_results = []
    if buffer_key:
        publish_results = publish_video_via_buffer(buffer_key, OUTPUT_MP4_PATH, script, dry_run=dry_run)
    else:
        print("  [Mode Aperçu] Secret BUFFER_API_KEY non renseigné : la vidéo MP4 est disponible en téléchargement dans les Artifacts GitHub Actions.")

    # Save lightweight text log ONLY (0 bytes of MP4 video committed to Git!)
    if not dry_run:
        t_state["last_run_date"] = today_str
    t_state.setdefault("history", []).append({
        "date": today_str,
        "market": market_code,
        "sector": sector["slug"],
        "angle": angle["id"],
        "headline": script.top_headline,
        "target_url": target_url,
        "duration_sec": vid_meta["duration_sec"],
        "size_mb": vid_meta["size_mb"],
        "dry_run": dry_run,
        "buffer_results": publish_results,
    })
    t_state["history"] = t_state["history"][-60:]
    atomic_write(TIKTOK_STATE_FILE, json.dumps(t_state, indent=2, ensure_ascii=False))

    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary_path:
        ch_lines = "\n".join(
            f"  - `{r['service'].upper()}` ({r.get('channel')}) : `{r.get('post_id', r.get('error'))}`"
            for r in publish_results
        ) or "  - Aperçu MP4 généré dans l'Artifact du run (ajoute `BUFFER_API_KEY` pour l'envoi auto TikTok)."
        with open(summary_path, "a", encoding="utf-8") as fp:
            fp.write(
                f"## 🎬 Rapport Agent Vidéo TikTok / Reels / Shorts — SpinToKeep\n\n"
                f"- **Métier ciblé** : `{sector['label']}` (`{target_url}`)\n"
                f"- **Axe marketing** : `{angle['id']}` — *{angle['name']}*\n"
                f"- **Titre vidéo** : **{script.top_headline}**\n"
                f"- **Format MP4** : `1080x1920` (9:16, 30 FPS) • `{vid_meta['duration_sec']}s` • `{vid_meta['size_mb']} Mo` (`0 Mo` commité dans Git)\n"
                f"- **Diffusion Buffer ({'Brouillon Test' if dry_run else 'Automatique'})** :\n{ch_lines}\n"
            )


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
SpinToKeep Autonomous Commercial Video Agent (v4.1 — 2 Videos/Day Day-Specific Peak Hours + 30 Sectors + Vector UI)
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
from datetime import date, datetime, time as dtime, timezone, timedelta
from zoneinfo import ZoneInfo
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

# Isolation stricte des canaux Buffer SpinToKeep (empêche toute publication croisée sur Poulpy ou un autre projet)
KNOWN_SPINTOKEEP_CHANNEL_IDS = {
    "6b3239dcff36e1dda20f28fe",  # TikTok @spintokeep
    "6b32394cff36e1dda20f22d2",  # LinkedIn Spin To Keep
}
EXCLUDED_BUFFER_CHANNEL_IDS = {
    "6b33b013ff36e1dda228ec8f",  # TikTok @poulpytexplique
}
EXCLUDED_BUFFER_CHANNEL_KEYWORDS = ("poulpy",)
ALLOWED_SPINTOKEEP_NAME_KEYWORDS = ("spintokeep",)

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

# ==============================================================================
# 24 PRE-CALIBRATED B2B PROFESSIONS (+ AUTO-SYNC WITH `/metiers/<slug>/` SEO PAGES!)
# Concise 1-2 word Pixabay tag queries + strict thematic keywords (ZERO coffee-shop leak!)
# ==============================================================================
PRIORITY_TIKTOK_SECTORS = [
    {
        "slug": "restaurant", "label": "Restaurants & Brasseries",
        "pixabay_cat": "food", "allow_animals": False, "sample_win": "CAFE GOURMAND",
        "scene1_queries": ["restaurant waiter", "chef cooking", "restaurant kitchen", "bistro"],
        "scene2_queries": ["restaurant dining", "serving food", "dinner table", "restaurant"],
        "theme_tags": ["restaurant", "chef", "waiter", "dining", "food", "kitchen", "dish", "meal", "bistro", "plate"],
    },
    {
        "slug": "coiffeur", "label": "Salons de Coiffure & Barbiers",
        "pixabay_cat": "fashion", "allow_animals": False, "sample_win": "SOIN AU BAC",
        "scene1_queries": ["hairdresser", "barber", "haircut", "hair salon"],
        "scene2_queries": ["hair styling", "barbershop", "hairstyle", "comb hair"],
        "theme_tags": ["hair", "hairdresser", "barber", "barbershop", "haircut", "salon", "scissors", "stylist", "shave"],
    },
    {
        "slug": "boulangerie", "label": "Boulangeries & Pâtisseries",
        "pixabay_cat": "food", "allow_animals": False, "sample_win": "VIENNOISERIE",
        "scene1_queries": ["bakery", "baker bread", "croissant", "pastry chef"],
        "scene2_queries": ["bread", "pastry", "cake shop", "dough"],
        "theme_tags": ["bread", "bakery", "baker", "croissant", "pastry", "dough", "flour", "oven", "baguette", "cake"],
    },
    {
        "slug": "institut-de-beaute", "label": "Instituts de Beauté & Spa",
        "pixabay_cat": "health", "allow_animals": False, "sample_win": "-20% SOIN",
        "scene1_queries": ["facial spa", "skincare", "spa massage", "beauty salon"],
        "scene2_queries": ["cosmetics", "wellness spa", "makeup artist", "beauty"],
        "theme_tags": ["spa", "massage", "skincare", "facial", "cosmetics", "wellness", "beauty", "skin", "makeup", "relax"],
    },
    {
        "slug": "pizzeria-a-emporter", "label": "Pizzerias, Burgers & Street-Food",
        "pixabay_cat": "food", "allow_animals": False, "sample_win": "DESSERT OFFERT",
        "scene1_queries": ["pizza", "pizzeria", "burger", "fast food"],
        "scene2_queries": ["eating pizza", "french fries", "hamburger", "food truck"],
        "theme_tags": ["pizza", "pizzeria", "burger", "hamburger", "cheese", "fries", "snack", "fast food", "dough"],
    },
    {
        "slug": "garage-automobile", "label": "Garages & Centres Auto",
        "pixabay_cat": "transportation", "allow_animals": False, "sample_win": "BILAN OFFERT",
        "scene1_queries": ["car mechanic", "auto repair", "car service", "mechanic"],
        "scene2_queries": ["car workshop", "tire", "car engine", "automobile"],
        "theme_tags": ["mechanic", "car", "auto", "garage", "repair", "engine", "tire", "vehicle", "workshop", "wheel"],
    },
    {
        "slug": "fleuriste", "label": "Fleuristes & Boutiques Déco",
        "pixabay_cat": "places", "allow_animals": False, "sample_win": "-15% BOUQUET",
        "scene1_queries": ["florist", "flower shop", "bouquet", "arranging flowers"],
        "scene2_queries": ["roses bouquet", "flowers", "plant shop", "tulips"],
        "theme_tags": ["florist", "flower", "bouquet", "rose", "plant", "petal", "bloom", "floral", "vase"],
    },
    {
        "slug": "salle-de-sport", "label": "Salles de Sport & Studios Fitness",
        "pixabay_cat": "sports", "allow_animals": False, "sample_win": "SEANCE AMI",
        "scene1_queries": ["gym workout", "fitness", "dumbbells", "personal trainer"],
        "scene2_queries": ["treadmill", "crossfit", "yoga studio", "exercise"],
        "theme_tags": ["gym", "fitness", "workout", "sport", "exercise", "dumbbell", "training", "muscle", "athlete", "yoga"],
    },
    {
        "slug": "bar-a-ongles", "label": "Bars à Ongles & Prothésistes",
        "pixabay_cat": "fashion", "allow_animals": False, "sample_win": "-15% POSE",
        "scene1_queries": ["manicure", "nail polish", "nail salon", "nails"],
        "scene2_queries": ["hands manicure", "pedicure", "cosmetics", "beauty"],
        "theme_tags": ["manicure", "nail", "polish", "pedicure", "hand", "salon", "cosmetics", "beauty"],
    },
    {
        "slug": "opticien", "label": "Opticiens & Lunetiers",
        "pixabay_cat": "health", "allow_animals": False, "sample_win": "-20% SOLAIRE",
        "scene1_queries": ["eyeglasses", "optician", "glasses", "spectacles"],
        "scene2_queries": ["sunglasses", "eye exam", "wearing glasses", "eyewear"],
        "theme_tags": ["glasses", "eyeglasses", "optician", "sunglasses", "spectacles", "vision", "eye", "lens", "frame"],
    },
    {
        "slug": "cafe-coffee-shop", "label": "Cafés, Salons de Thé & Coffee Shops",
        "pixabay_cat": "food", "allow_animals": False, "sample_win": "COOKIE OFFERT",
        "scene1_queries": ["barista", "espresso", "coffee shop", "latte art"],
        "scene2_queries": ["drinking coffee", "cafe", "cappuccino", "tea cup"],
        "theme_tags": ["coffee", "barista", "cafe", "espresso", "latte", "cappuccino", "cup", "beans", "tea"],
    },
    {
        "slug": "bowling", "label": "Bowlings, Kartings & Complexes Loisirs",
        "pixabay_cat": "sports", "allow_animals": False, "sample_win": "1 PARTIE OFFERTE",
        "scene1_queries": ["bowling", "bowling alley", "arcade", "karting"],
        "scene2_queries": ["billiards", "amusement", "friends game", "neon"],
        "theme_tags": ["bowling", "ball", "pins", "arcade", "game", "kart", "billiards", "sport", "play", "leisure"],
    },
    {
        "slug": "escape-game", "label": "Escape Games & Laser Games",
        "pixabay_cat": "people", "allow_animals": False, "sample_win": "-15% MISSION",
        "scene1_queries": ["mystery", "padlock", "clockwork", "laser"],
        "scene2_queries": ["teamwork", "friends cheering", "puzzle", "neon"],
        "theme_tags": ["puzzle", "lock", "key", "mystery", "team", "game", "laser", "clock", "friends", "neon"],
    },
    {
        "slug": "boucherie-charcuterie", "label": "Boucheries, Charcuteries & Traiteurs",
        "pixabay_cat": "food", "allow_animals": False, "sample_win": "-10% COMMANDE",
        "scene1_queries": ["butcher", "steak meat", "cutting meat", "barbecue meat"],
        "scene2_queries": ["roast meat", "delicatessen", "sausage", "chef knife"],
        "theme_tags": ["meat", "butcher", "steak", "beef", "sausage", "knife", "grill", "food", "pork", "chef"],
    },
    {
        "slug": "chocolatier", "label": "Chocolatiers, Glaciers & Confiseurs",
        "pixabay_cat": "food", "allow_animals": False, "sample_win": "BALLOTIN OFFERT",
        "scene1_queries": ["chocolate", "praline", "ice cream", "dessert"],
        "scene2_queries": ["melting chocolate", "gelato", "candy shop", "pastry"],
        "theme_tags": ["chocolate", "cocoa", "praline", "sweet", "ice cream", "gelato", "dessert", "candy", "truffle"],
    },
    {
        "slug": "fromagerie", "label": "Fromageries & Épiceries Fines",
        "pixabay_cat": "food", "allow_animals": False, "sample_win": "DEGUSTATION",
        "scene1_queries": ["cheese", "cheese board", "gourmet food", "delicatessen"],
        "scene2_queries": ["wine cheese", "olive oil", "market stall", "grocery"],
        "theme_tags": ["cheese", "gourmet", "dairy", "delicatessen", "market", "food", "wine", "board", "artisan"],
    },
    {
        "slug": "primeur", "label": "Primeurs & Magasins Bio",
        "pixabay_cat": "food", "allow_animals": False, "sample_win": "PANIER FRUIT",
        "scene1_queries": ["fruit market", "vegetables", "grocery store", "fresh fruit"],
        "scene2_queries": ["apples", "strawberries", "farmers market", "organic food"],
        "theme_tags": ["fruit", "vegetable", "market", "organic", "fresh", "apple", "tomato", "grocery", "produce", "basket"],
    },
    {
        "slug": "caviste", "label": "Cavistes & Bars à Vin",
        "pixabay_cat": "food", "allow_animals": False, "sample_win": "-10% CUVEE",
        "scene1_queries": ["wine cellar", "pouring wine", "red wine", "sommelier"],
        "scene2_queries": ["wine glass", "wine bottles", "toast glasses", "vineyard"],
        "theme_tags": ["wine", "bottle", "glass", "cellar", "sommelier", "champagne", "drink", "grape", "bar", "toast"],
    },
    {
        "slug": "boutique-mode", "label": "Boutiques de Mode & Prêt-à-Porter",
        "pixabay_cat": "fashion", "allow_animals": False, "sample_win": "-15% COLLECTION",
        "scene1_queries": ["clothing store", "fashion boutique", "clothes rack", "shopping"],
        "scene2_queries": ["shopping bags", "dress", "fashion", "retail store"],
        "theme_tags": ["clothing", "fashion", "boutique", "clothes", "dress", "shopping", "shirt", "store", "retail", "style"],
    },
    {
        "slug": "bijouterie", "label": "Bijouteries & Horlogeries",
        "pixabay_cat": "fashion", "allow_animals": False, "sample_win": "NETTOYAGE OFFERT",
        "scene1_queries": ["jewelry", "gold ring", "diamond", "necklace"],
        "scene2_queries": ["wristwatch", "earrings", "luxury gift", "bracelet"],
        "theme_tags": ["jewelry", "ring", "gold", "diamond", "necklace", "watch", "bracelet", "luxury", "gem", "earring"],
    },
    {
        "slug": "pharmacie", "label": "Pharmacies & Parapharmacies",
        "pixabay_cat": "health", "allow_animals": False, "sample_win": "TROUSSE SOIN",
        "scene1_queries": ["pharmacist", "pharmacy", "medicine", "drugstore"],
        "scene2_queries": ["skincare cream", "vitamins", "healthcare", "laboratory"],
        "theme_tags": ["pharmacy", "pharmacist", "medicine", "health", "medical", "cream", "care", "pill", "clinic"],
    },
    {
        "slug": "hotel", "label": "Hôtels, Gîtes & Chambres d'Hôtes",
        "pixabay_cat": "travel", "allow_animals": False, "sample_win": "PETIT-DEJ OFFERT",
        "scene1_queries": ["hotel reception", "luxury hotel", "hotel room", "concierge"],
        "scene2_queries": ["hotel breakfast", "suitcase hotel", "resort pool", "hospitality"],
        "theme_tags": ["hotel", "room", "reception", "lobby", "resort", "bed", "breakfast", "luggage", "hospitality"],
    },
    {
        "slug": "animalerie", "label": "Toiletteurs & Animaleries",
        "pixabay_cat": "animals", "allow_animals": True, "sample_win": "FRIANDISE OFFERTE",
        "scene1_queries": ["dog grooming", "puppy", "pet shop", "cute dog"],
        "scene2_queries": ["cat", "golden retriever", "pet owner", "veterinarian"],
        "theme_tags": ["dog", "puppy", "cat", "pet", "grooming", "animal", "fur", "cute", "collar", "vet"],
    },
    {
        "slug": "agence-immobiliere", "label": "Agences Immobilières & Services",
        "pixabay_cat": "buildings", "allow_animals": False, "sample_win": "CARTE CADEAU",
        "scene1_queries": ["real estate", "house keys", "modern apartment", "handshake"],
        "scene2_queries": ["living room", "architect", "interior design", "office meeting"],
        "theme_tags": ["house", "home", "apartment", "keys", "interior", "office", "handshake", "modern", "living", "estate"],
    },
    {
        "slug": "dentiste-cabinet", "label": "Cabinets Dentaires & Esthétique",
        "pixabay_cat": "health", "allow_animals": False, "sample_win": "KIT SOURIRE",
        "scene1_queries": ["dentist", "dental clinic", "smile teeth", "medical clinic"],
        "scene2_queries": ["happy patient", "receptionist", "toothbrush", "healthcare"],
        "theme_tags": ["dentist", "dental", "smile", "teeth", "clinic", "doctor", "patient", "health", "care"],
    },
    {
        "slug": "pressing-laverie", "label": "Pressings, Retouches & Laveries",
        "pixabay_cat": "fashion", "allow_animals": False, "sample_win": "-15% PRESSING",
        "scene1_queries": ["laundry", "ironing clothes", "dry cleaning", "tailor"],
        "scene2_queries": ["clean shirts", "folded laundry", "sewing machine", "clothes"],
        "theme_tags": ["laundry", "ironing", "shirts", "clean", "clothes", "tailor", "fabric", "washing", "shop"],
    },
    {
        "slug": "librairie-cadeaux", "label": "Librairies & Boutiques Cadeaux",
        "pixabay_cat": "education", "allow_animals": False, "sample_win": "MARQUE-PAGE",
        "scene1_queries": ["bookstore", "bookshelf", "gift shop", "reading book"],
        "scene2_queries": ["wrapping gift", "notebook", "stationery", "library"],
        "theme_tags": ["book", "bookstore", "reading", "shelf", "gift", "paper", "shop", "library", "notebook"],
    },
    {
        "slug": "auto-ecole", "label": "Auto-Écoles & Centres Permis",
        "pixabay_cat": "transportation", "allow_animals": False, "sample_win": "1H CONDUITE",
        "scene1_queries": ["driving car", "steering wheel", "car interior", "driving lesson"],
        "scene2_queries": ["car keys", "young driver", "city driving", "automobile"],
        "theme_tags": ["driving", "car", "steering", "wheel", "driver", "road", "keys", "auto", "vehicle"],
    },
    {
        "slug": "magasin-velo", "label": "Magasins de Vélos & Mobilité",
        "pixabay_cat": "sports", "allow_animals": False, "sample_win": "RÉVISION VÉLO",
        "scene1_queries": ["bicycle shop", "bike repair", "cycling", "bicycle"],
        "scene2_queries": ["electric bike", "bicycle wheel", "helmet bike", "cyclist"],
        "theme_tags": ["bicycle", "bike", "cycling", "wheel", "repair", "cyclist", "helmet", "sport", "pedal"],
    },
    {
        "slug": "creperie-glacier", "label": "Crêperies, Glaciers & Gaufres",
        "pixabay_cat": "food", "allow_animals": False, "sample_win": "CRÊPE OFFERTE",
        "scene1_queries": ["pancakes", "waffles", "ice cream", "crepe"],
        "scene2_queries": ["gelato", "chocolate sauce", "dessert plate", "cafe"],
        "theme_tags": ["pancake", "waffle", "crepe", "ice cream", "gelato", "sweet", "dessert", "syrup", "food"],
    },
]

# 9 Distinct Marketing Discourse Axes (prevents repetitive messaging across months!)
COMMUNICATION_AXES = [
    {
        "id": "STOP_PLAQUE_IGNOREE",
        "name": "Le chevalet Avis Google classique ignoré vs le réflexe Roue",
        "directive": "Explique pourquoi 9 clients sur 10 ignorent une simple plaque 'Laissez un avis', alors qu'une roue interactive avec cadeau à la clé déclenche une pluie d'avis 5 étoiles en 15 secondes.",
    },
    {
        "id": "CADEAU_2E_VISITE_MARGE",
        "name": "L'astuce du gain valable au 2e passage : 0€ de marge perdue aujourd'hui",
        "directive": "Mets en avant le secret business : le cadeau gagné sur la roue est à utiliser lors de la PROCHAINE visite. Tu ne perds rien sur l'addition du jour, tu récoltes l'avis 5★ et le client revient dépenser.",
    },
    {
        "id": "TOP3_GOOGLE_MAPS",
        "name": "Dépasser les concurrents du quartier dans le Top 3 Google Maps",
        "directive": "Montre que sur Google Maps, ce sont les commerces avec des avis 5 étoiles frais chaque semaine qui raflent les nouveaux clients du quartier en pilote automatique.",
    },
    {
        "id": "ANTI_COMMISSION_PLATEFORMES",
        "name": "Reprendre ses clients en direct sans payer 20% de commission aux plateformes",
        "directive": "Montre comment convertir chaque client de passage en abonné fidèle et en avis Google 5 étoiles pour multiplier les réservations et visites en direct sans commission.",
    },
    {
        "id": "EXPERIENCE_ATTENTE_15S",
        "name": "Transformer les 15 secondes d'attente en caisse en moment fun",
        "directive": "Fais vivre l'effet wahou pendant l'encaissement ou l'attente : le client scanne sans installer d'appli, tourne la roue, sourit et laisse son 5 étoiles avant même de sortir.",
    },
    {
        "id": "FICHIER_CLIENT_VIP_RGPD",
        "name": "Bâtir automatiquement son fichier clients SMS/Email pour remplir les jours creux",
        "directive": "Rappelle qu'en plus de l'avis Google, chaque tour de roue collecte l'email et le téléphone avec consentement RGPD pour relancer ses clients lors des journées creuses ou des fêtes.",
    },
    {
        "id": "SOULAGER_EQUIPE_VENTE",
        "name": "Ne plus forcer son équipe à quémander maladroitement un avis Google",
        "directive": "Parle du soulagement pour le gérant et son équipe : fini la gêne de réclamer un avis à l'oral en caisse, le chevalet QR de la roue attire tout seul la curiosité des clients.",
    },
    {
        "id": "BOOST_ABONNES_RESEAUX",
        "name": "Convertir le trafic physique du magasin en abonnés Instagram & TikTok",
        "directive": "Explique qu'on peut alterner en 1 clic l'objectif du QR code entre Avis Google 5 étoiles et Abonnés Instagram/TikTok pour faire grandir sa communauté locale.",
    },
    {
        "id": "ROI_1_CLIENT_REMBOURSE",
        "name": "Rentabilité immédiate : 1 seul client revenu rembourse l'outil",
        "directive": "Argument financier direct : à moins d'un café par jour après les 7 jours d'essai gratuit, un seul client qui revient grâce à son gain rembourse largement tout le mois.",
    },
]

# 5 Distinct Spoken Hook Formulas written in simple, crystal-clear everyday French
HOOK_STYLES = [
    {
        "id": "QUESTION_SIMPLE",
        "instruction": "Commencez par une question toute simple et concrète sur les clients qui partent sans laisser d'avis Google.",
    },
    {
        "id": "SCENE_COMPTOIR",
        "instruction": "Commencez en montrant concrètement le client qui tourne la roue sur son téléphone au moment de payer.",
    },
    {
        "id": "PROMESSE_15_SECONDES",
        "instruction": "Commencez par l'idée toute simple qu'en quinze secondes, un client content peut laisser un avis cinq étoiles et gagner un cadeau.",
    },
    {
        "id": "ASTUCE_COMMERCANT",
        "instruction": "Commencez comme un conseil simple entre commerçants pour remplacer les plaques d'avis que personne ne scanne.",
    },
    {
        "id": "CADEAU_PROCHAINE_VISITE",
        "instruction": "Commencez par l'envie des clients de tourner une roue pour gagner une surprise valable à leur prochaine visite.",
    },
]

SPOKEN_PLACE_BY_SLUG = {
    "restaurant": "dans votre restaurant",
    "coiffeur": "dans votre salon de coiffure",
    "boulangerie": "dans votre boulangerie",
    "institut-de-beaute": "dans votre institut de beauté",
    "pizzeria-a-emporter": "dans votre pizzeria",
    "garage-automobile": "dans votre garage",
    "fleuriste": "dans votre boutique de fleurs",
    "salle-de-sport": "dans votre salle de sport",
    "bar-a-ongles": "dans votre salon de manucure",
    "opticien": "dans votre magasin d'optique",
    "cafe-coffee-shop": "dans votre café",
    "bowling": "dans votre salle de loisirs",
    "escape-game": "dans votre escape game",
    "boucherie-charcuterie": "dans votre boucherie",
    "chocolatier": "dans votre chocolaterie",
    "fromagerie": "dans votre fromagerie",
    "primeur": "dans votre magasin",
    "caviste": "dans votre cave à vin",
    "boutique-mode": "dans votre boutique",
    "bijouterie": "dans votre bijouterie",
    "pharmacie": "dans votre pharmacie",
    "hotel": "dans votre hôtel",
    "animalerie": "dans votre salon de toilettage",
    "agence-immobiliere": "dans votre agence",
    "dentiste-cabinet": "dans votre cabinet",
    "pressing-laverie": "dans votre pressing",
    "librairie-cadeaux": "dans votre librairie",
    "auto-ecole": "dans votre auto-école",
    "magasin-velo": "dans votre magasin de vélos",
    "creperie-glacier": "dans votre crêperie",
}

COVER_BADGE_BY_SLUG = {
    "restaurant": "RESTAURANT & BISTROT",
    "coiffeur": "COIFFEUR & BARBIER",
    "boulangerie": "BOULANGERIE & PÂTISSERIE",
    "institut-de-beaute": "INSTITUT & SPA",
    "pizzeria-a-emporter": "PIZZERIA & SNACK",
    "garage-automobile": "GARAGE & CENTRE AUTO",
    "fleuriste": "FLEURISTE & BOUTIQUE",
    "salle-de-sport": "SALLE DE SPORT & FITNESS",
    "bar-a-ongles": "BAR À ONGLES",
    "opticien": "OPTICIEN & LUNETIER",
    "cafe-coffee-shop": "CAFÉ & COFFEE SHOP",
    "bowling": "LOISIRS & BOWLING",
    "escape-game": "ESCAPE GAME & LOISIRS",
    "boucherie-charcuterie": "BOUCHERIE & TRAITEUR",
    "chocolatier": "CHOCOLATIER & GLACIER",
    "fromagerie": "FROMAGERIE & ÉPICERIE",
    "primeur": "PRIMEUR & MAGASIN BIO",
    "caviste": "CAVISTE & BAR À VIN",
    "boutique-mode": "BOUTIQUE PRÊT-À-PORTER",
    "bijouterie": "BIJOUTERIE & HORLOGERIE",
    "pharmacie": "PHARMACIE & SOIN",
    "hotel": "HÔTEL & CHAMBRE D'HÔTES",
    "animalerie": "TOILETTEUR & ANIMALERIE",
    "agence-immobiliere": "AGENCE IMMOBILIÈRE",
    "dentiste-cabinet": "CABINET & ESTHÉTIQUE",
    "pressing-laverie": "PRESSING & RETOUCHE",
    "librairie-cadeaux": "LIBRAIRIE & CADEAUX",
    "auto-ecole": "AUTO-ÉCOLE",
    "magasin-velo": "CYCLES & MOBILITÉ",
    "creperie-glacier": "CRÊPERIE & GLACIER",
}

MARKET_TIMEZONES = {
    "FR": "Europe/Paris",
    "ES": "Europe/Madrid",
    "PT": "America/Sao_Paulo",
    "EN": "Europe/London",
}

# Day-of-week 2x/Day Optimal TikTok Posting Schedule (Local Market Time — auto-adjusts for CET/CEST!):
# Calibrated on Buffer 2026 (7M posts), Sprout Social 2026 Retail/Hospitality & Swello France 2026 + merchant off-rush windows.
# Format: weekday (0=Monday .. 6=Sunday) -> {"SLOT_1": ("HH:MM", label), "SLOT_2": ("HH:MM", label)}
OPTIMAL_WEEKLY_SCHEDULE_LOCAL = {
    0: {  # Lundi
        "SLOT_1": ("11:15", "Lundi avant-midi (repos commerçants & pré-pic 13h)"),
        "SLOT_2": ("19:15", "Lundi soir (décompression après fermeture)"),
    },
    1: {  # Mardi
        "SLOT_1": ("08:30", "Mardi matin (brief avant ouverture boutique)"),
        "SLOT_2": ("18:45", "Mardi soir (sortie de caisse & pic soirée)"),
    },
    2: {  # Mercredi
        "SLOT_1": ("14:30", "Mercredi après-service (creux commerçants)"),
        "SLOT_2": ("21:00", "Mercredi soir (pic majeur 21h-22h)"),
    },
    3: {  # Jeudi
        "SLOT_1": ("12:15", "Jeudi midi (pré-pic 13h)"),
        "SLOT_2": ("19:30", "Jeudi soir (remontée pré-week-end)"),
    },
    4: {  # Vendredi
        "SLOT_1": ("11:45", "Vendredi avant-rush de midi"),
        "SLOT_2": ("18:00", "Vendredi 18h (pic n°1 de fin de semaine)"),
    },
    5: {  # Samedi
        "SLOT_1": ("10:30", "Samedi matin (avant l'affluence boutique)"),
        "SLOT_2": ("17:00", "Samedi 17h (pic n°1 du week-end)"),
    },
    6: {  # Dimanche
        "SLOT_1": ("09:15", "Dimanche matin au calme (meilleur créneau hebdo)"),
        "SLOT_2": ("18:30", "Dimanche soir (préparation de la semaine)"),
    },
}

# 6 Rotating High-Contrast Badge Palettes (bg_rgb, text_rgb, border_rgb) so adjacent feed tiles pop visually!
COVER_BADGE_PALETTES = [
    ((255, 61, 119),  (255, 255, 255), (255, 255, 255)),  # Rose SpinToKeep
    ((255, 194, 26),  (22, 22, 28),    (255, 255, 255)),  # Or Solaire
    ((16, 185, 129),  (255, 255, 255), (255, 255, 255)),  # Émeraude
    ((109, 77, 224),  (255, 255, 255), (255, 255, 255)),  # Violet SpinToKeep
    ((37, 99, 235),   (255, 255, 255), (255, 255, 255)),  # Bleu Royal
    ((249, 115, 22),  (255, 255, 255), (255, 255, 255)),  # Orange Vif
]

# 3 Distinct Royalty-Free Pop Commercial Musical Progressions (112, 116, 120 BPM)
MUSIC_MOODS = [
    {
        "id": "POP_SUNNY_116",
        "bpm": 116.0,
        "chords": [
            (130.81, [261.63, 329.63, 392.00, 523.25]),  # C
            (98.00,  [246.94, 293.66, 392.00, 587.33]),  # G
            (110.00, [261.63, 329.63, 440.00, 523.25]),  # Am
            (87.31,  [261.63, 349.23, 440.00, 523.25]),  # F
        ],
    },
    {
        "id": "GROOVE_WARM_112",
        "bpm": 112.0,
        "chords": [
            (87.31,  [261.63, 349.23, 440.00, 523.25]),  # F
            (130.81, [261.63, 329.63, 392.00, 523.25]),  # C
            (146.83, [293.66, 349.23, 440.00, 587.33]),  # Dm
            (116.54, [233.08, 293.66, 349.23, 466.16]),  # Bb
        ],
    },
    {
        "id": "UPBEAT_DRIVE_120",
        "bpm": 120.0,
        "chords": [
            (98.00,  [246.94, 293.66, 392.00, 587.33]),  # G
            (146.83, [293.66, 369.99, 440.00, 587.33]),  # D
            (82.41,  [246.94, 329.63, 392.00, 493.88]),  # Em
            (130.81, [261.63, 329.63, 392.00, 523.25]),  # C
        ],
    },
]

# Alternating Natural Voice Personas (Female UGC Creator <-> Male SaaS Founder)
VOICE_PERSONAS = {
    "FR": [
        {"id": "FEMME_UGC", "gemini_voice": "Aoede", "edge_voices": ["fr-FR-VivienneMultilingualNeural", "fr-FR-DeniseNeural"]},
        {"id": "HOMME_FONDATEUR", "gemini_voice": "Puck", "edge_voices": ["fr-FR-RemyMultilingualNeural", "fr-FR-HenriNeural"]},
    ],
    "PT": [
        {"id": "FEMME_UGC", "gemini_voice": "Aoede", "edge_voices": ["pt-BR-ThalitaMultilingualNeural", "pt-BR-FranciscaNeural"]},
        {"id": "HOMME_FONDATEUR", "gemini_voice": "Puck", "edge_voices": ["pt-BR-AntonioNeural", "pt-PT-DuarteNeural"]},
    ],
    "EN": [
        {"id": "FEMME_UGC", "gemini_voice": "Aoede", "edge_voices": ["en-US-AvaMultilingualNeural", "en-US-EmmaMultilingualNeural"]},
        {"id": "HOMME_FONDATEUR", "gemini_voice": "Puck", "edge_voices": ["en-US-AndrewMultilingualNeural", "en-GB-RyanNeural"]},
    ],
    "ES": [
        {"id": "FEMME_UGC", "gemini_voice": "Aoede", "edge_voices": ["es-ES-ArabellaMultilingualNeural", "es-MX-DaliaNeural"]},
        {"id": "HOMME_FONDATEUR", "gemini_voice": "Puck", "edge_voices": ["es-ES-AlvaroNeural", "es-MX-JorgeNeural"]},
    ],
}

OFFTOPIC_PIXABAY_BLACKLIST = {
    "drone", "aerial", "landscape", "mountain", "ocean", "sea", "beach", "forest",
    "sunset", "sunrise", "galaxy", "space", "planet", "wildlife", "bird", "insect",
    "spider", "snake", "war", "soldier", "explosion", "fireworks", "skeleton", "skull",
    "3d", "cartoon", "anime", "fractal", "abstract", "background loop", " cemetery",
}
ANIMAL_TAGS_BLACKLIST = {"dog", "puppy", "cat", "kitten", "horse", "cow", "sheep", "pig", "goat", "monkey"}
HUMAN_RETAIL_BONUS_TAGS = {
    "person", "woman", "man", "people", "customer", "client", "worker", "shop",
    "store", "indoor", "smiling", "happy", "portrait", "hands", "service", "business",
}


class CommercialSpotScript(BaseModel):
    cover_headline: str = Field(
        description=(
            "Titre d'accroche ultra-naturel pour la miniature du feed TikTok/LinkedIn en MAJUSCULES AVEC ACCENTS "
            "(4 à 7 mots courants qui parlent immédiatement à ce métier précis, SANS symbole étoile ★, "
            "ex: 'PLUS D\\'AVIS GOOGLE AU SALON', 'FAITES REVENIR VOS CLIENTS', 'FINI LES PLAQUES D\\'AVIS IGNORÉES')"
        )
    )
    spoken_full_script: str = Field(
        description=(
            "Texte parlé de 14 à 15 secondes (36 à 45 mots MAXIMUM) en français oral ultra-naturel, simple, posé et crédible, "
            "comme un fondateur français qui discute calmement avec un commerçant en face de lui (vouvoiement 'vous', "
            "3 vraies phrases complètes avec sujet + verbe). "
            "Structure naturelle : "
            "1) Le constat tout simple dans ce métier (les clients repartent contents mais oublient de laisser un avis Google), "
            "2) Le geste concret avec la roue QR code sur téléphone (en quinze secondes ils laissent un avis cinq étoiles et gagnent une attention pour leur prochaine visite), "
            "3) L'invitation simple à essayer gratuitement sept jours sur le site Spin To Keep. "
            "STRICTEMENT INTERDIT : clichés littéraires ou pubs radio ('les yeux écarquillés', 'bouche bée', 'magie', 'pluie d\\'avis', "
            "'zéro marge perdue', 'fidélité garantie', 'cadeau futur', 'garder vos fidèles', 'propulsez'), phrases sans verbe, et 'point com'."
        )
    )
    shot1_pop_caption: str = Field(
        description="Sous-titre choc Plan 1 (roue) en MAJUSCULES AVEC ACCENTS, français naturel (3 à 5 mots, SANS ★, ex: 'ILS JOUENT EN 15 SECONDES')"
    )
    shot2_pop_caption: str = Field(
        description="Sous-titre Plan 2 (chevalet QR comptoir) en MAJUSCULES AVEC ACCENTS, français naturel (3 à 5 mots, JAMAIS 'cadeau futur', ex: 'UN SIMPLE SCAN AU COMPTOIR')"
    )
    shot3_pop_caption: str = Field(
        description="Sous-titre Plan 3 (avis Google) en MAJUSCULES AVEC ACCENTS, SANS symbole ★ (écrire '5 ÉTOILES', ex: 'AVIS GOOGLE 5 ÉTOILES DIRECT')"
    )
    shot4_pop_caption: str = Field(
        description="Sous-titre Plan 4 (bénéfice client) en MAJUSCULES AVEC ACCENTS, français naturel (3 à 6 mots, ex: 'ILS REVIENNENT POUR LEUR CADEAU')"
    )
    wheel_slices: list[str] = Field(
        description="Exactement 6 lots courts réalistes avec accents français adaptés à ce métier (<= 12 caractères chacun, sans emoji ni ★, ex: 'CAFÉ OFFERT', '-10% REMISE', 'DESSERT', 'REJOUEZ', 'BOISSON', 'SURPRISE')"
    )
    winning_slice_index: int = Field(
        description="Index de 0 à 5 du meilleur lot gagnant sur la roue (JAMAIS 'PERDU' ni 'REJOUEZ')"
    )
    google_review_snippet: str = Field(
        description="Vrai avis Google 5 étoiles naturel en français de tous les jours (13 à 18 mots, sans emoji ni ★) laissé par un client de ce métier ravi d'avoir tourné la roue"
    )
    pixabay_queries_scene1: list[str] = Field(
        description="3 requêtes anglaises de 1 à 2 mots (noms concrets sans adjectif) montrant ce métier sur Pixabay (ex: ['hairdresser', 'barber', 'haircut'])"
    )
    pixabay_queries_scene2: list[str] = Field(
        description="3 requêtes anglaises de 1 à 2 mots montrant les produits, la salle ou les clients de ce métier sur Pixabay"
    )
    theme_keywords_en: list[str] = Field(
        description="6 mots-clés anglais simples d'un seul mot identifiant visuellement ce métier sur Pixabay"
    )
    tiktok_caption: str = Field(
        description="Légende TikTok & LinkedIn naturelle, humaine et concrète en français simple (45 à 75 mots) mentionnant l'essai gratuit 7 jours sur spintokeep.com + 5 hashtags"
    )
    youtube_shorts_title: str = Field(
        description="Titre YouTube Shorts naturel de moins de 70 caractères finissant par #Shorts"
    )


def clean_drawable_text(s: str) -> str:
    """
    Guarantees 100% clean Latin/French typography in Pillow (`Outfit` / `Lilita One`):
    converts `5★` / `5⭐` into `5 ÉTOILES` and strips missing-glyph dingbats (`★`, `☆`, `✓`, astral emojis)
    so ZERO `▯` tofu boxes can EVER appear on screen!
    """
    txt = str(s or "")
    # Convert `5★` or `5 ★` or `5*` into `5 ÉTOILES` (preserving case context cleanly)
    txt = re.sub(r"(\d)\s*[★☆⭐\*]+", r"\1 ÉTOILES", txt)
    # Remove any standalone dingbats/symbols absent from Outfit-ExtraBold.ttf
    txt = re.sub(r"[★☆⭐✓✔✕✖✦✧❖▶►•·]", " ", txt)
    txt = re.sub(r"[\U00010000-\U0010ffff]", "", txt).replace("\ufe0f", "")
    # Fix awkward literalisms if Gemini ever outputs them on captions
    txt = re.sub(r"\bCADEAU\s+FUTUR\b", "CADEAU AU RETOUR", txt, flags=re.IGNORECASE)
    txt = re.sub(r"\bEN\s+SALON\b", "AU SALON", txt, flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", txt).strip()


def polish_spoken_script_for_tts(raw_text: str, market_code: str = "FR") -> str:
    """
    Polishes the spoken voiceover script so it sounds 100% conversational, natural, and phonetically crisp:
      - Removes literary/AI ad clichés ('les yeux écarquillés', 'zéro marge perdue, fidélité garantie', 'garder vos fidèles')
      - Prevents the `/kip/ + /pwɛ̃/` consonant collision ('Spin To Keep point com' -> 'spinntokit.com')
        by pronouncing cleanly 'le site Spin To Keep' while `spintokeep.com` is shown large on screen!
    """
    s = str(raw_text or "")
    s = re.sub(r"[\U00010000-\U0010ffff]", "", s).replace("\ufe0f", "")
    if market_code == "FR":
        replacements = [
            # Eliminate theatrical / AI clichés spotted in real tests
            (r",?\s*les\s+yeux\s+[ée]carquill[ée]s\b", ""),
            (r",?\s*bouche\s+b[ée]e\b", ""),
            (r"\bz[ée]ro\s+mar[gc]he\s+perdue\s*,?\s*fid[ée]lit[ée]\s+garantie\s*[.!]?", "Le cadeau les fait revenir une deuxième fois chez vous."),
            (r"\bz[ée]ro\s+mar[gc]he\s+perdue\b", "sans rogner votre addition du jour"),
            (r"\bfid[ée]lit[ée]\s+garantie\b", "vos clients reviennent avec plaisir"),
            (r"\bcadeau\s+futur\b", "cadeau pour leur prochaine visite"),
            (r"\bgarder\s+vos\s+fid[èe]les\b", "faire revenir vos clients"),
            (r"\bgardez\s+vos\s+fid[èe]les\b", "faites revenir vos clients"),
            (r"\bgarder\s+ses\s+fid[èe]les\b", "faire revenir ses clients"),
            (r"\bvos\s+fid[èe]les\b", "vos clients"),
            (r"\bfid[ée]liser\s+vos\s+fid[èe]les\b", "faire revenir vos clients"),
            (r"\bun\s+scan\s+QR\s*,", "Il suffit de scanner le QR code,"),
            (r"\be-r[ée]putation\b", "visibilité sur Google"),
            (r"\bgamification\b", "roue cadeaux"),
            (r"\br[ée]tention\s+client\b", "retour de vos clients"),
            # Numbers & symbols in clear spoken French
            (r"5\s*[★☆⭐\*]", "cinq étoiles"),
            (r"\b5\s+[ée]toiles\b", "cinq étoiles"),
            (r"\b15\s*(?:s|sec|secondes)\b", "quinze secondes"),
            (r"\b7\s*(?:j|jours)\b", "sept jours"),
            (r"-\s*(\d+)\s*%", r"moins \1 pour cent"),
            (r"(\d+)\s*%", r"\1 pour cent"),
            (r"\b0\s*€", "zéro euro"),
            # Phonetic fix: avoid 'Keep point com' (/p-p/ collision -> 'spintokit.com')!
            (r"\bsur\s+(?:https?://)?(?:www\.)?spintokeep\s*(?:\.|point)\s*com\b", "sur le site Spin To Keep"),
            (r"\bsur\s+Spin\s*To\s*Keep\s+point\s+com\b", "sur le site Spin To Keep"),
            (r"(?:https?://)?(?:www\.)?spintokeep\s*(?:\.|point)\s*com\b", "le site Spin To Keep"),
            (r"\bSpin\s*To\s*Keep\s+point\s+com\b", "le site Spin To Keep"),
            (r"\bspintokeep\b", "Spin To Keep"),
        ]
        for pat, rep in replacements:
            s = re.sub(pat, rep, s, flags=re.IGNORECASE)
    s = re.sub(r"\s*([,;:.!?])\s*", r"\1 ", s)
    s = re.sub(r"\.{2,}", ". ", s)
    return re.sub(r"\s+", " ", s).strip()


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
    """
    Calls Gemini structured JSON generation via fast direct REST (`timeout=35s`, zero hidden multi-minute SDK retry loops),
    falling back across `MODEL_WATERFALL` + live model discovery.
    """
    global _PINNED_MODEL
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("Secret GEMINI_API_KEY manquant dans GitHub Actions.")

    candidates = ([_PINNED_MODEL] if _PINNED_MODEL else []) + [m for m in MODEL_WATERFALL if m not in _DEAD_MODELS]
    tried_discovery = False
    last_err = None
    idx = 0

    # Clean JSON schema for REST `generationConfig` (strip unsupported `$defs`/`title` metadata if needed, or prompt-enforce)
    raw_schema = schema_cls.model_json_schema()
    props_clean = {}
    for k, v in (raw_schema.get("properties") or {}).items():
        entry = {"type": v.get("type", "string")}
        if "description" in v:
            entry["description"] = v["description"]
        if entry["type"] == "array":
            items_t = (v.get("items") or {}).get("type", "string")
            entry["items"] = {"type": items_t}
        props_clean[k] = entry
    rest_schema = {
        "type": "object",
        "properties": props_clean,
        "required": list(props_clean.keys()),
    }

    while idx < len(candidates):
        model_name = candidates[idx]
        idx += 1
        if not model_name or model_name in _DEAD_MODELS:
            continue

        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={urllib.parse.quote(api_key)}"
        payload_bytes = json.dumps({
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "responseMimeType": "application/json",
                "responseSchema": rest_schema,
                "temperature": 0.65,
            },
        }).encode("utf-8")

        for attempt in range(2):
            req = urllib.request.Request(
                url,
                data=payload_bytes,
                headers={"Content-Type": "application/json", "User-Agent": "SpinToKeep-TikTokAgent/3.5"},
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=35) as resp:
                    body = json.loads(resp.read().decode("utf-8"))
                cands = body.get("candidates") or []
                txt = (((cands[0].get("content") or {}).get("parts") or [{}])[0].get("text") or "").strip()
                raw_json = re.sub(r"^```(?:json)?\s*|\s*```$", "", txt, flags=re.I).strip()
                parsed = schema_cls.model_validate(json.loads(raw_json))
                _PINNED_MODEL = model_name
                print(f"  [Gemini Script OK] Modèle={model_name}")
                return parsed
            except urllib.error.HTTPError as he:
                err_body = ""
                try:
                    err_body = he.read().decode("utf-8", errors="ignore")[:300]
                except Exception:
                    pass
                last_err = f"HTTP {he.code} on {model_name}: {err_body}"
                if he.code in (404, 400):
                    _DEAD_MODELS.add(model_name)
                    for sug in re.findall(r"models/(gemini-[a-zA-Z0-9._-]+)", err_body):
                        if sug not in _DEAD_MODELS and sug not in candidates:
                            candidates.insert(idx, sug)
                    break
                if he.code == 429:
                    # Immediately move to next model instead of sleeping for minutes!
                    print(f"  [Gemini {model_name}] Quota 429 atteint, bascule immédiate sur le modèle suivant...")
                    break
                if attempt == 0:
                    time.sleep(2)
            except Exception as exc:
                last_err = exc
                if attempt == 0:
                    time.sleep(2)

        if idx >= len(candidates) and not tried_discovery:
            tried_discovery = True
            try:
                list_url = f"https://generativelanguage.googleapis.com/v1beta/models?key={urllib.parse.quote(api_key)}"
                with urllib.request.urlopen(list_url, timeout=15) as lr:
                    m_list = json.loads(lr.read().decode("utf-8")).get("models") or []
                bad = ("embedding", "imagen", "veo", "tts", "audio", "live", "vision", "gemma", "1.0", "1.5")
                found = []
                for m_obj in m_list:
                    mid = str(m_obj.get("name") or "").replace("models/", "").strip()
                    if mid.lower().startswith("gemini-") and not any(b in mid.lower() for b in bad):
                        found.append(mid)
                for dm in sorted(set(found), reverse=True):
                    if dm not in _DEAD_MODELS and dm not in candidates:
                        candidates.append(dm)
            except Exception:
                pass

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
# 2. STRICT THEMATIC B-ROLL ENGINE v3.4 (Pixabay Tag Scorer + Profession-Pure Fallbacks)
# ==============================================================================
def score_pixabay_hit_for_sector(hit: dict, theme_tags: set[str], allow_animals: bool) -> tuple[int, int]:
    """
    Inspects Pixabay's `tags` on a video candidate and returns (matched_theme_count, total_score).
    Returns (-1, -999) if the video contains off-topic tags (drones, landscapes, cartoons, stray pets, etc.).
    """
    raw_tags = str(hit.get("tags") or "").lower()
    tag_tokens = {t.strip() for t in re.split(r"[,;/]+", raw_tags) if t.strip()}
    all_words = set(re.findall(r"[a-z0-9]+", raw_tags))

    for bad in OFFTOPIC_PIXABAY_BLACKLIST:
        if bad in raw_tags or bad in all_words:
            return -1, -999
    if not allow_animals and (all_words & ANIMAL_TAGS_BLACKLIST):
        return -1, -999

    dur = float(hit.get("duration") or 0)
    if dur < 3.0 or dur > 55.0:
        return -1, -999

    matched_theme = 0
    for kw in theme_tags:
        kw_clean = kw.strip().lower()
        if not kw_clean:
            continue
        if kw_clean in all_words or kw_clean in tag_tokens or (len(kw_clean) >= 4 and kw_clean in raw_tags):
            matched_theme += 1

    human_matches = len(all_words & HUMAN_RETAIL_BONUS_TAGS)
    med = ((hit.get("videos") or {}).get("medium")) or {}
    w, h_px = int(med.get("width") or 1280), int(med.get("height") or 720)
    is_portrait = 1 if h_px >= w else 0
    likes_bonus = min(18, int(hit.get("likes") or 0) // 15)

    total_score = (matched_theme * 42) + (human_matches * 12) + (is_portrait * 24) + likes_bonus
    return matched_theme, total_score


def _try_gemini_veo_video(prompt_en: str, out_mp4: Path) -> str | None:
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
        full_veo_prompt = (
            f"Vertical 9:16 cinematic commercial B-roll shot, warm authentic French store lighting, "
            f"photorealistic real human, NO text on screen: {prompt_en}"
        )
        for vm in veo_models:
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
                if "429" in str(exc) or "billing" in str(exc).lower() or "quota" in str(exc).lower():
                    break
    except Exception:
        pass
    return None


def _try_pixabay_thematic_video(
    queries: list[str],
    theme_tags: set[str],
    pixabay_cat: str,
    allow_animals: bool,
    out_mp4: Path,
    used_ids: set,
) -> str | None:
    """
    Searches Pixabay with concise 1-2 word profession queries, scores all hits by thematic tag relevance,
    and downloads the highest-scoring clip that genuinely depicts the target profession!
    """
    pixabay_key = (os.environ.get("PIXABAY_API_KEY") or "").strip() or DEFAULT_PIXABAY_API_KEY
    if not pixabay_key:
        return None

    clean_queries = []
    for q in queries:
        # Keep queries concise (max 2 words) so Pixabay's AND-tag search returns rich pools
        q_short = " ".join(re.findall(r"[a-zA-Z0-9]+", str(q or "").lower())[:2]).strip()
        if q_short and q_short not in clean_queries:
            clean_queries.append(q_short)

    scored_pool: list[tuple[int, int, str, dict]] = []
    seen_hit_ids: set[str] = set()

    for idx_q, q_clean in enumerate(clean_queries[:6]):
        # Try with category filter on first 2 queries if provided, plus open category
        cat_variants = [pixabay_cat, ""] if (pixabay_cat and idx_q < 2) else [""]
        for cat in cat_variants:
            try:
                cat_param = f"&category={urllib.parse.quote(cat)}" if cat else ""
                url = (
                    f"https://pixabay.com/api/videos/?key={urllib.parse.quote(pixabay_key)}"
                    f"&q={urllib.parse.quote(q_clean)}{cat_param}&video_type=film&per_page=20&safesearch=true"
                )
                req = urllib.request.Request(url, headers={"User-Agent": "SpinToKeepBot/3.4"})
                with urllib.request.urlopen(req, timeout=20) as resp:
                    hits = json.loads(resp.read().decode("utf-8")).get("hits") or []

                for h in hits:
                    vid_id = f"pixabay_{h.get('id')}"
                    if vid_id in used_ids or vid_id in seen_hit_ids:
                        continue
                    seen_hit_ids.add(vid_id)
                    m_cnt, tot_sc = score_pixabay_hit_for_sector(h, theme_tags, allow_animals)
                    if tot_sc > -500:
                        scored_pool.append((m_cnt, tot_sc, q_clean, h))
            except Exception as exc:
                print(f"  [Pixabay API] Info ('{q_clean}'): {exc}")

        # Early stop once we have at least 4 strongly thematic candidates (matched_theme >= 1)
        if sum(1 for item in scored_pool if item[0] >= 1) >= 4:
            break

    if not scored_pool:
        return None

    # Sort strictly by: (1) has at least 1 thematic tag match, (2) total thematic + portrait score
    scored_pool.sort(key=lambda x: (1 if x[0] >= 1 else 0, x[1]), reverse=True)

    for m_cnt, tot_sc, q_used, h in scored_pool[:6]:
        # Require at least 1 thematic keyword match so we never show an unrelated industry!
        if m_cnt < 1 and theme_tags:
            continue
        vid_id = f"pixabay_{h.get('id')}"
        vids = h.get("videos") or {}
        chosen = None
        for tier in ("large", "medium", "small"):
            cand = vids.get(tier) or {}
            sz = int(cand.get("size") or 0)
            if cand.get("url") and (sz == 0 or sz <= 26_000_000):
                chosen = cand["url"]
                break
        if not chosen:
            continue
        try:
            dl_req = urllib.request.Request(chosen, headers={"User-Agent": "SpinToKeepBot/3.4"})
            with urllib.request.urlopen(dl_req, timeout=45) as dl_r:
                out_mp4.write_bytes(dl_r.read())
            if out_mp4.is_file() and out_mp4.stat().st_size > 80_000:
                used_ids.add(vid_id)
                print(f"  [Pixabay Thématique OK] {vid_id} | requête='{q_used}' | score={tot_sc} | tags='{h.get('tags')}'")
                return f"Pixabay Thematic HD ({q_used})"
        except Exception:
            continue

    return None


def _try_pexels_legacy_video(queries: list[str], out_mp4: Path, used_ids: set) -> str | None:
    pexels_key = os.environ.get("PEXELS_API_KEY", "").strip()
    if not pexels_key:
        return None
    for q_try in queries[:3]:
        try:
            url = (
                "https://api.pexels.com/videos/search?orientation=portrait&size=medium&per_page=10&query="
                + urllib.parse.quote(q_try)
            )
            req = urllib.request.Request(url, headers={"Authorization": pexels_key, "User-Agent": "SpinToKeepBot/3.4"})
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
                with urllib.request.urlopen(urllib.request.Request(dl_link, headers={"User-Agent": "SpinToKeepBot/3.4"}), timeout=45) as dl_r:
                    out_mp4.write_bytes(dl_r.read())
                if out_mp4.is_file() and out_mp4.stat().st_size > 80_000:
                    used_ids.add(vid_id)
                    return f"Pexels Thematic HD ({q_try})"
        except Exception:
            continue
    return None


def _try_gemini_photoreal_scene(prompt_en: str, out_img: Path) -> str | None:
    """Fast direct REST call for Gemini Native Image fallback (timeout=22s, zero SDK retry hang)."""
    if os.environ.get("USE_GEMINI_IMAGES", "true").strip().lower() == "false":
        return None
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        return None

    full_img_prompt = (
        f"Vertical 9:16 candid commercial photograph shot on 35mm lens f/1.8, warm natural store lighting, "
        f"authentic French local business interior, photorealistic real professional at work, NO text, NO words, NO signs: {prompt_en}"
    )
    payload_bytes = json.dumps({
        "contents": [{"parts": [{"text": full_img_prompt}]}],
        "generationConfig": {"responseModalities": ["IMAGE", "TEXT"]},
    }).encode("utf-8")

    for im_name in ("gemini-2.5-flash-image-preview", "gemini-2.0-flash-preview-image-generation"):
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{im_name}:generateContent?key={urllib.parse.quote(api_key)}"
        req = urllib.request.Request(
            url,
            data=payload_bytes,
            headers={"Content-Type": "application/json", "User-Agent": "SpinToKeep-TikTokAgent/3.5"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=22) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            cands = data.get("candidates") or []
            parts = ((cands[0].get("content") or {}).get("parts")) or [] if cands else []
            for part in parts:
                inl = part.get("inlineData") or {}
                if inl.get("data"):
                    raw = base64.b64decode(inl["data"])
                    if len(raw) > 15_000:
                        out_img.write_bytes(raw)
                        return f"Gemini AI Thematic Scene ({im_name})"
        except Exception as exc:
            if "429" in str(exc):
                break
            continue
    return None


def _try_keyless_cc0_thematic_photo(queries: list[str], theme_tags: set[str], out_img: Path, used_ids: set) -> str | None:
    """Fetches real CC0/Public-Domain photography matching the profession's exact queries (no off-topic coffee fallback!)."""
    for q_try in queries[:4]:
        try:
            api_u = (
                "https://api.openverse.org/v1/images/?format=json&license=cc0,pdm&page_size=15&q="
                + urllib.parse.quote(q_try)
            )
            req = urllib.request.Request(
                api_u,
                headers={"User-Agent": "SpinToKeep-CommercialBot/3.4 (+https://www.spintokeep.com)", "Accept": "application/json"},
            )
            with urllib.request.urlopen(req, timeout=15) as resp:
                results = json.loads(resp.read().decode("utf-8")).get("results") or []
            for item in results:
                oid = f"openverse_{item.get('id')}"
                if oid in used_ids:
                    continue
                w, h = int(item.get("width") or 0), int(item.get("height") or 0)
                if w < 650 or h < 650:
                    continue
                title_tags = (str(item.get("title") or "") + " " + " ".join(
                    str(t.get("name") or "") for t in (item.get("tags") or []) if isinstance(t, dict)
                )).lower()
                if theme_tags and not any(kw in title_tags for kw in theme_tags):
                    continue
                img_u = item.get("url")
                if not img_u:
                    continue
                dl_req = urllib.request.Request(img_u, headers={"User-Agent": "Mozilla/5.0 SpinToKeepBot/3.4"})
                with urllib.request.urlopen(dl_req, timeout=20) as ir:
                    raw = ir.read()
                if len(raw) > 25_000:
                    out_img.write_bytes(raw)
                    test_im = cv2.imread(str(out_img))
                    if test_im is not None and test_im.shape[0] >= 400:
                        used_ids.add(oid)
                        return f"Openverse CC0 Thematic ({q_try})"
        except Exception:
            continue
    return None


def acquire_thematic_broll(
    queries: list[str],
    theme_tags: set[str],
    pixabay_cat: str,
    allow_animals: bool,
    sector_label_fr: str,
    base_stem: Path,
    used_ids: set,
) -> tuple[Path | None, Path | None, str]:
    mp4_out = base_stem.with_suffix(".mp4")
    img_out = base_stem.with_suffix(".jpg")
    rich_prompt = f"{queries[0] if queries else sector_label_fr} inside a busy modern {sector_label_fr}"

    lbl = _try_gemini_veo_video(rich_prompt, mp4_out)
    if lbl:
        return mp4_out, None, lbl

    lbl = _try_pixabay_thematic_video(queries, theme_tags, pixabay_cat, allow_animals, mp4_out, used_ids)
    if lbl:
        return mp4_out, None, lbl

    lbl = _try_pexels_legacy_video(queries, mp4_out, used_ids)
    if lbl:
        return mp4_out, None, lbl

    lbl = _try_gemini_photoreal_scene(rich_prompt, img_out)
    if lbl:
        return None, img_out, lbl

    lbl = _try_keyless_cc0_thematic_photo(queries, theme_tags, img_out, used_ids)
    if lbl:
        return None, img_out, lbl

    return None, None, "Animated Warm Boutique Bokeh"


class LiveBrollSampler:
    """
    Streams 30 FPS 1080x1920 background frames with two feed-cover quality upgrades:
      1) Auto-skips dark/fade-from-black or blurry opening frames on stock MP4s (streaming scan, zero extra RAM)
         so Frame 0 (used on the Feed Cover!) is bright, crisp, and sharp.
      2) Uses OpenCV Haar Face Detection + Sobel horizontal saliency to center-crop 16:9 clips
         directly onto the craftsperson/customer instead of slicing a blank wall.
    """

    _FACE_CASCADE = None

    @classmethod
    def _get_face_cascade(cls):
        if cls._FACE_CASCADE is None:
            try:
                cpath = Path(cv2.data.haarcascades) / "haarcascade_frontalface_default.xml"
                if cpath.is_file():
                    clf = cv2.CascadeClassifier(str(cpath))
                    cls._FACE_CASCADE = clf if not clf.empty() else False
                else:
                    cls._FACE_CASCADE = False
            except Exception:
                cls._FACE_CASCADE = False
        return cls._FACE_CASCADE if cls._FACE_CASCADE is not False else None

    @classmethod
    def _detect_subject_x_ratio(cls, rgb: np.ndarray) -> float:
        h, w, _ = rgb.shape
        if w <= h:
            return 0.5
        gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
        scale = min(1.0, 640.0 / float(w))
        small = cv2.resize(gray, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)

        clf = cls._get_face_cascade()
        if clf is not None:
            try:
                faces = clf.detectMultiScale(small, scaleFactor=1.15, minNeighbors=4, minSize=(28, 28))
                if len(faces) > 0:
                    fx, fy, fw, fh = max(faces, key=lambda b: b[2] * b[3])
                    return float(np.clip((fx + fw * 0.5) / float(small.shape[1]), 0.15, 0.85))
            except Exception:
                pass

        gx = cv2.Sobel(small, cv2.CV_32F, 1, 0, ksize=3)
        gy = cv2.Sobel(small, cv2.CV_32F, 0, 1, ksize=3)
        mag = np.abs(gx) + np.abs(gy)
        sh, sw = mag.shape
        col_energy = mag[int(sh * 0.15) : int(sh * 0.88), :].mean(axis=0)
        win = max(8, int(sw * (9.0 / 16.0) * (float(sh) / float(sw))))
        if win < sw:
            csum = np.convolve(col_energy, np.ones(win, dtype=np.float32), mode="valid")
            best_left = int(np.argmax(csum))
            return float(np.clip((best_left + win * 0.5) / float(sw), 0.18, 0.82))
        return 0.5

    def __init__(self, mp4_path: Path | None = None, photo_path: Path | None = None, seed: int = 0, max_frames: int = 150):
        self.frames_rgb: list[np.ndarray] = []
        self.photo_oversized_rgb: np.ndarray | None = None
        self.seed = seed

        rng = np.random.default_rng(100 + seed)
        self._particles = [
            (rng.uniform(80, 1000), rng.uniform(140, 1780), rng.uniform(28, 95), rng.uniform(-35, 35), col)
            for col in [(255, 214, 135), (255, 185, 110), (255, 235, 175), (252, 130, 155)] * 2
        ]

        if mp4_path and mp4_path.is_file():
            # Pass 1: ultra-light streaming scan of first 30 frames to skip dark fade-ins & find x_focus
            cap = cv2.VideoCapture(str(mp4_path))
            best_start = 0
            best_q = -1.0
            ref_bgr = None
            for idx_f in range(30):
                ok, bgr = cap.read()
                if not ok or bgr is None:
                    break
                small_g = cv2.resize(cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY), (160, 90))
                luma = float(small_g.mean())
                sharp = float(cv2.Laplacian(small_g, cv2.CV_32F).var())
                if 42.0 <= luma <= 228.0 and sharp >= 35.0:
                    best_start = idx_f
                    ref_bgr = bgr
                    break
                q = sharp * (1.0 if 35.0 <= luma <= 235.0 else 0.15)
                if q > best_q:
                    best_q = q
                    best_start = idx_f
                    ref_bgr = bgr
            cap.release()

            if ref_bgr is not None:
                x_focus = self._detect_subject_x_ratio(cv2.cvtColor(ref_bgr, cv2.COLOR_BGR2RGB))
                cap2 = cv2.VideoCapture(str(mp4_path))
                for _ in range(best_start):
                    cap2.grab()
                while len(self.frames_rgb) < max_frames:
                    ok, bgr = cap2.read()
                    if not ok or bgr is None:
                        break
                    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
                    self.frames_rgb.append(self._crop_resize_9_16(rgb, 1080, 1920, x_focus=x_focus))
                cap2.release()

        if not self.frames_rgb and photo_path and photo_path.is_file():
            bgr = cv2.imread(str(photo_path))
            if bgr is not None and bgr.shape[0] >= 200:
                rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
                x_focus = self._detect_subject_x_ratio(rgb)
                self.photo_oversized_rgb = self._crop_resize_9_16(rgb, 1260, 2240, x_focus=x_focus)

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
    def _crop_resize_9_16(rgb: np.ndarray, out_w: int, out_h: int, x_focus: float = 0.5) -> np.ndarray:
        h, w, _ = rgb.shape
        target_r = out_w / float(out_h)
        curr_r = w / float(h)
        if curr_r > target_r:
            nw = int(h * target_r)
            ideal_cx = int(w * x_focus)
            x0 = max(0, min(w - nw, ideal_cx - nw // 2))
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
            H_big, W_big, _ = self.photo_oversized_rgb.shape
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

        im = Image.fromarray(self._bokeh_base.astype(np.uint8), mode="RGB").convert("RGBA")
        ov = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0))
        od = ImageDraw.Draw(ov)
        for ox, oy, rad, vx, col in self._orbs:
            cx = ox + vx * u * 3.0
            cy = oy - 28.0 * u
            od.ellipse([cx - rad, cy - rad, cx + rad, cy + rad], fill=(col[0], col[1], col[2], 78))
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
    """Fast direct REST call to Gemini Native Flash TTS (timeout=22s, zero multi-minute SDK 429 backoff)."""
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        return None
    v_name = os.environ.get("GEMINI_TTS_VOICE", market_cfg["gemini_voice"]).strip() or "Aoede"
    payload_bytes = json.dumps({
        "contents": [{"parts": [{"text": f"{market_cfg['gemini_style']}\n\n{full_text}"}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {
                "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": v_name}}
            },
        },
    }).encode("utf-8")

    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"gemini-2.5-flash-preview-tts:generateContent?key={urllib.parse.quote(api_key)}"
    )
    req = urllib.request.Request(
        url,
        data=payload_bytes,
        headers={"Content-Type": "application/json", "User-Agent": "SpinToKeep-TikTokAgent/3.5"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=22) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        cands = data.get("candidates") or []
        parts = ((cands[0].get("content") or {}).get("parts")) or [] if cands else []
        for part in parts:
            inl = part.get("inlineData") or {}
            if inl.get("data"):
                raw = base64.b64decode(inl["data"])
                if len(raw) < 4000:
                    continue
                if raw[:4] == b"RIFF":
                    out_wav.write_bytes(raw)
                else:
                    mime = str(inl.get("mimeType") or "")
                    rm = re.search(r"rate=(\d+)", mime)
                    sr = int(rm.group(1)) if rm else 24000
                    with wave.open(str(out_wav), "wb") as wf:
                        wf.setnchannels(1)
                        wf.setsampwidth(2)
                        wf.setframerate(sr)
                        wf.writeframes(raw)
                return f"Gemini Expressive TTS (gemini-2.5-flash-preview-tts • {v_name})"
    except Exception as exc:
        print(f"  [Gemini TTS] Bascule immédiate sur Edge Neural HD ({exc})")
    return None


async def _edge_take(text: str, voice: str, out_mp3: Path):
    import edge_tts
    await edge_tts.Communicate(text=text, voice=voice, rate="+0%").save(str(out_mp3))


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


def synthesize_commercial_voice(spoken_text: str, market_cfg: dict, out_wav: Path, ffmpeg_bin: str, market_code: str = "FR") -> tuple[float, str]:
    clean_txt = polish_spoken_script_for_tts(spoken_text, market_code=market_code)
    print(f"  [Script Voix Off Nettoyé] {clean_txt}")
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
            "-af", "highpass=f=85,silenceremove=start_periods=1:start_silence=0.04:start_threshold=-45dB,loudnorm=I=-14.5:TP=-1.2:LRA=8,apad=pad_dur=0.40",
            "-ar", "44100", "-ac", "1", str(out_wav),
        ],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    with wave.open(str(out_wav), "rb") as wf:
        return wf.getnframes() / float(wf.getframerate()), eng


def generate_upbeat_commercial_music_bed(duration_sec: float, sr: int = 44100, mood_cfg: dict | None = None) -> np.ndarray:
    """Synthesizes a warm, upbeat royalty-free commercial pop backing track using the selected daily progression & BPM."""
    n = int(math.ceil(duration_sec * sr))
    bed = np.zeros(n, dtype=np.float32)
    mood = mood_cfg or MUSIC_MOODS[0]
    bpm = float(mood.get("bpm", 116.0))
    beat_s = 60.0 / bpm
    chords = mood.get("chords") or MUSIC_MOODS[0]["chords"]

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
    mood_cfg: dict | None = None,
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
        music_bed = generate_upbeat_commercial_music_bed(n_tot / float(sr), sr=sr, mood_cfg=mood_cfg)[:n_tot]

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
# 4. REALISTIC 19.5:9 iPHONE CHASSIS, 3D HERO CHEVALET & GOLDEN CASINO WHEEL (v3.3)
# ==============================================================================
PHONE_SCREEN_W = 492
PHONE_SCREEN_H = 1032  # Authentic 1:2.10 modern iPhone 19.5:9 display ratio!


_FAILED_FONT_URLS: set[str] = set()


def load_font(size: int, style: str = "outfit_bold") -> ImageFont.FreeTypeFont:
    cache = Path("/tmp/stk_fonts_v35")
    cache.mkdir(parents=True, exist_ok=True)
    font_urls = {
        "lilita": ("LilitaOne-Regular.ttf", "https://github.com/google/fonts/raw/main/ofl/lilitaone/LilitaOne-Regular.ttf"),
        "londrina": ("LondrinaSolid-Black.ttf", "https://github.com/google/fonts/raw/main/ofl/londrinasolid/LondrinaSolid-Black.ttf"),
        "outfit_bold": ("Outfit-ExtraBold.ttf", "https://github.com/Outfitio/Outfit-Fonts/raw/main/fonts/ttf/Outfit-ExtraBold.ttf"),
        "outfit_med": ("Outfit-Medium.ttf", "https://github.com/Outfitio/Outfit-Fonts/raw/main/fonts/ttf/Outfit-Medium.ttf"),
    }
    fname, url = font_urls.get(style, font_urls["outfit_bold"])
    fpath = cache / fname
    if not fpath.is_file() and url not in _FAILED_FONT_URLS:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "SpinToKeep-TikTokAgent/3.5"})
            with urllib.request.urlopen(req, timeout=10) as r:
                fpath.write_bytes(r.read())
        except Exception:
            _FAILED_FONT_URLS.add(url)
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


def draw_four_point_star(draw: ImageDraw.ImageDraw, cx: int, cy: int, r: int, fill=(255, 255, 255, 235)):
    k = max(2, int(r * 0.24))
    draw.polygon(
        [(cx, cy - r), (cx + k, cy - k), (cx + r, cy), (cx + k, cy + k), (cx, cy + r), (cx - k, cy + k), (cx - r, cy), (cx - k, cy - k)],
        fill=fill,
    )


def draw_five_point_star(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    outer_r: float,
    fill=(251, 188, 4, 255),
    inner_ratio: float = 0.42,
    outline=None,
):
    """Draws a razor-sharp geometric 5-pointed star polygon — 100% immune to missing font glyphs (`▯`)!"""
    pts = []
    inner_r = outer_r * inner_ratio
    for i in range(10):
        ang = math.radians(-90.0 + i * 36.0)
        r = outer_r if (i % 2 == 0) else inner_r
        pts.append((cx + r * math.cos(ang), cy + r * math.sin(ang)))
    draw.polygon(pts, fill=fill, outline=outline)


def draw_vector_checkmark(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    size: float,
    color=(255, 255, 255, 255),
    width: int = 4,
):
    """Draws a crisp anti-aliased vector checkmark (`✓`) without relying on font coverage."""
    p1 = (cx - size * 0.55, cy + size * 0.02)
    p2 = (cx - size * 0.12, cy + size * 0.45)
    p3 = (cx + size * 0.62, cy - size * 0.42)
    draw.line([p1, p2, p3], fill=color, width=width, joint="curve")


def wrap_iphone_chassis(
    screen_img: Image.Image,
    status_theme: str = "light",
    tilt_deg: float = 0.0,
) -> tuple[Image.Image, tuple[int, int]]:
    """
    Wraps a 492x1032 (19.5:9) screen inside a realistic tall iPhone 16 Pro hardware body (524x1064, ratio 1:2.03).
    Draws all status bar & glass sheen elements in `"RGBA"` blend mode onto an opaque `"RGB"` screen
    so ZERO transparent holes can EVER punch through the phone display!
    """
    sc_w, sc_h = PHONE_SCREEN_W, PHONE_SCREEN_H
    # Force opaque RGB base so inner screen alpha is mathematically guaranteed to be 255 everywhere!
    sc_rgb = screen_img.convert("RGB")
    if sc_rgb.size != (sc_w, sc_h):
        sc_rgb = sc_rgb.resize((sc_w, sc_h), Image.Resampling.LANCZOS)

    bezel = 16
    body_w, body_h = sc_w + 2 * bezel, sc_h + 2 * bezel
    pad = 28
    spr = Image.new("RGBA", (body_w + 2 * pad, body_h + 2 * pad), (0, 0, 0, 0))
    d = ImageDraw.Draw(spr)

    bx1, by1 = pad, pad
    bx2, by2 = bx1 + body_w, by1 + body_h

    # Outer drop shadow
    d.rounded_rectangle([bx1 + 10, by1 + 18, bx2 + 14, by2 + 20], radius=82, fill=(0, 0, 0, 160))
    spr = spr.filter(ImageFilter.GaussianBlur(radius=10))
    d = ImageDraw.Draw(spr)

    # Physical titanium side buttons
    btn_fill, btn_hi = (58, 58, 66, 255), (124, 124, 138, 255)
    for y_off, h_b in [(156, 36), (220, 74), (310, 74)]:
        d.rounded_rectangle([bx1 - 6, by1 + y_off, bx1 + 4, by1 + y_off + h_b], radius=4, fill=btn_fill, outline=btn_hi, width=1)
    d.rounded_rectangle([bx2 - 4, by1 + 246, bx2 + 6, by1 + 356], radius=4, fill=btn_fill, outline=btn_hi, width=1)

    # Titanium outer band + inner obsidian bezel
    d.rounded_rectangle([bx1, by1, bx2, by2], radius=78, fill=(44, 44, 52, 255), outline=(126, 126, 142, 255), width=3)
    d.rounded_rectangle([bx1 + 4, by1 + 4, bx2 - 4, by2 - 4], radius=74, fill=(10, 10, 13, 255), outline=(28, 28, 35, 255), width=2)

    # Blend iOS status bar + Dynamic Island + Home Bar + subtle glass sheen onto opaque RGB screen!
    sd = ImageDraw.Draw(sc_rgb, "RGBA")
    fg = (255, 255, 255, 245) if status_theme == "light" else (24, 26, 32, 238)
    fg_soft = (255, 255, 255, 210) if status_theme == "light" else (24, 26, 32, 175)

    sd.text((38, 20), "9:41", font=load_font(22, "outfit_bold"), fill=fg)

    isl_w, isl_h = 148, 38
    ix1, iy1 = (sc_w - isl_w) // 2, 14
    sd.rounded_rectangle([ix1, iy1, ix1 + isl_w, iy1 + isl_h], radius=19, fill=(5, 5, 7, 255))
    sd.ellipse([ix1 + isl_w - 32, iy1 + 11, ix1 + isl_w - 16, iy1 + 27], fill=(20, 26, 44, 255), outline=(42, 52, 78, 200), width=1)
    sd.ellipse([ix1 + isl_w - 27, iy1 + 15, ix1 + isl_w - 23, iy1 + 19], fill=(95, 135, 210, 185))

    bar_x0 = sc_w - 112
    for b_i in range(4):
        bh = 7 + b_i * 3
        sd.rounded_rectangle([bar_x0 + b_i * 7, 38 - bh, bar_x0 + b_i * 7 + 4, 38], radius=1, fill=fg)
    bat_x1, bat_y1, bat_w, bat_h = sc_w - 72, 22, 36, 17
    sd.rounded_rectangle([bat_x1, bat_y1, bat_x1 + bat_w, bat_y1 + bat_h], radius=5, outline=fg, width=2)
    sd.rounded_rectangle([bat_x1 + 3, bat_y1 + 3, bat_x1 + bat_w - 6, bat_y1 + bat_h - 3], radius=3, fill=fg)
    sd.rounded_rectangle([bat_x1 + bat_w + 2, bat_y1 + 5, bat_x1 + bat_w + 5, bat_y1 + bat_h - 5], radius=1, fill=fg_soft)

    hb_w = 168
    sd.rounded_rectangle([(sc_w - hb_w) // 2, sc_h - 19, (sc_w + hb_w) // 2, sc_h - 12], radius=4, fill=fg_soft)
    sd.polygon([(0, 0), (int(sc_w * 0.65), 0), (0, int(sc_h * 0.40))], fill=(255, 255, 255, 14))

    # Convert back to RGBA with 100% alpha=255 everywhere inside screen mask
    sc_opaque_rgba = sc_rgb.convert("RGBA")
    sx1, sy1 = bx1 + bezel, by1 + bezel
    mask_sc = Image.new("L", (sc_w, sc_h), 0)
    ImageDraw.Draw(mask_sc).rounded_rectangle([0, 0, sc_w, sc_h], radius=62, fill=255)
    spr.paste(sc_opaque_rgba, (sx1, sy1), mask_sc)

    if abs(tilt_deg) > 0.1:
        spr = spr.rotate(-tilt_deg, expand=True, resample=Image.Resampling.BICUBIC)

    return spr, (sx1, sy1)


def draw_tiktok_pop_caption(frame_rgba: Image.Image, text: str, y_center: int, font, highlight_second_line: bool = True):
    """Composites crisp uppercase TikTok captions (with French accents!) onto a transparent RGBA layer so shadows blend cleanly."""
    txt = clean_drawable_text(text).upper()
    if not txt:
        return
    txt_layer = Image.new("RGBA", frame_rgba.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(txt_layer)
    words = txt.split()
    lines, curr = [], []
    for w in words:
        cand = " ".join(curr + [w])
        if d.textbbox((0, 0), cand, font=font)[2] <= 880 or not curr:
            curr.append(w)
        else:
            lines.append(" ".join(curr))
            curr = [w]
    if curr:
        lines.append(" ".join(curr))
    lines = lines[:2]

    lh = 68
    y0 = y_center - (len(lines) * lh) // 2
    for idx, ln in enumerate(lines):
        bb = d.textbbox((0, 0), ln, font=font)
        tx = (1080 - (bb[2] - bb[0])) // 2
        ty = y0 + idx * lh
        fill_col = (255, 224, 102, 255) if (highlight_second_line and idx == 1) else (255, 255, 255, 255)
        d.text((tx + 4, ty + 6), ln, font=font, fill=(0, 0, 0, 185), stroke_width=8, stroke_fill=(0, 0, 0, 185))
        d.text((tx, ty), ln, font=font, fill=fill_col, stroke_width=7, stroke_fill=(18, 18, 22, 255))
    frame_rgba.alpha_composite(txt_layer)


def build_hero_chevalet_qr_sprite(market_cfg: dict) -> Image.Image:
    """
    Reproduces the 3D SpinToKeep Hero Chevalet (`.easel` + `.easel-poster` + `.easel-lip` acrylic stand).
    Draws onto an opaque `"RGB"` gradient with `"RGBA"` blend mode so ZERO transparent holes appear on the poster!
    """
    pw, ph = 390, 540
    canv = Image.new("RGBA", (pw + 48, ph + 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(canv)

    ox, oy = 24, 16
    d.ellipse([ox - 8, oy + ph - 8, ox + pw + 16, oy + ph + 36], fill=(20, 20, 55, 135))
    canv = canv.filter(ImageFilter.GaussianBlur(radius=8))
    d = ImageDraw.Draw(canv)

    d.rounded_rectangle([ox + 7, oy + 5, ox + pw + 7, oy + ph - 22 + 5], radius=24, fill=(32, 28, 86, 215))

    p_h_body = ph - 20
    # Keep gradient in opaque RGB and draw in RGBA blend mode -> 100% alpha=255, zero holes!
    grad_rgb = make_diagonal_gradient(pw, p_h_body, (252, 70, 107), (63, 94, 251))
    gd = ImageDraw.Draw(grad_rgb, "RGBA")

    draw_four_point_star(gd, 46, 108, 14)
    draw_four_point_star(gd, pw - 46, 128, 12)
    draw_four_point_star(gd, 38, p_h_body - 82, 11)

    gx, gy = pw // 2, 46
    gd.rounded_rectangle([gx - 21, gy - 13, gx + 21, gy + 23], radius=6, fill=(255, 196, 36, 255))
    gd.rounded_rectangle([gx - 24, gy - 19, gx + 24, gy - 8], radius=5, fill=(255, 214, 72, 255))
    gd.rectangle([gx - 5, gy - 19, gx + 5, gy + 23], fill=(238, 44, 72, 255))
    gd.ellipse([gx - 16, gy - 30, gx - 1, gy - 17], outline=(238, 44, 72, 255), width=4)
    gd.ellipse([gx + 1, gy - 30, gx + 16, gy - 17], outline=(238, 44, 72, 255), width=4)

    f_pt = load_font(34, "outfit_bold")
    f_psub = load_font(15, "outfit_med")
    t_words = market_cfg["poster_title"].split()
    t_lines = [t_words[0], " ".join(t_words[1:])] if len(t_words) >= 2 else [market_cfg["poster_title"]]
    for idx_t, tln in enumerate(t_lines[:2]):
        tb = gd.textbbox((0, 0), tln, font=f_pt)
        gd.text(((pw - (tb[2] - tb[0])) // 2, 74 + idx_t * 36), tln, font=f_pt, fill=(255, 255, 255, 255))

    for idx_s, sln in enumerate(("Laissez un avis pour débloquer", "la roue et tentez votre chance.")):
        sb = gd.textbbox((0, 0), sln, font=f_psub)
        gd.text(((pw - (sb[2] - sb[0])) // 2, 150 + idx_s * 18), sln, font=f_psub, fill=(255, 255, 255, 238))

    qw, qh = 228, 270
    qx1, qy1 = (pw - qw) // 2, 196
    gd.rounded_rectangle([qx1 + 3, qy1 + 6, qx1 + qw + 3, qy1 + qh + 6], radius=24, fill=(20, 14, 50, 70))
    gd.rounded_rectangle([qx1, qy1, qx1 + qw, qy1 + qh], radius=24, fill=(255, 255, 255, 255))

    rng = np.random.default_rng(2026)
    cell, grid_n = 8, 21
    gx0, gy0 = qx1 + (qw - grid_n * cell) // 2, qy1 + 18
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
                gd.rectangle([gx0 + c * cell, gy0 + r * cell, gx0 + (c + 1) * cell - 1, gy0 + (r + 1) * cell - 1], fill=(18, 18, 22, 255))

    bx1, by1, bw_b, bh_b = qx1 + 32, qy1 + 204, qw - 64, 46
    gd.rounded_rectangle([bx1, by1, bx1 + bw_b, by1 + bh_b], radius=23, fill=(255, 61, 119, 255))
    f_scan = load_font(20, "outfit_bold")
    scb = gd.textbbox((0, 0), market_cfg["poster_scan"], font=f_scan)
    gd.text((bx1 + (bw_b - (scb[2] - scb[0])) // 2, by1 + 10), market_cfg["poster_scan"], font=f_scan, fill=(255, 255, 255, 255))

    f_pf = load_font(13, "outfit_med")
    foot_clean = str(market_cfg["poster_foot"]).replace("•", "·")
    fb = gd.textbbox((0, 0), foot_clean, font=f_pf)
    gd.text(((pw - (fb[2] - fb[0])) // 2, p_h_body - 48), foot_clean, font=f_pf, fill=(255, 255, 255, 235))

    grad_opaque_rgba = grad_rgb.convert("RGBA")
    mask_p = Image.new("L", (pw, p_h_body), 0)
    ImageDraw.Draw(mask_p).rounded_rectangle([0, 0, pw, p_h_body], radius=24, fill=255)
    canv.paste(grad_opaque_rgba, (ox, oy), mask_p)
    d.rounded_rectangle([ox, oy, ox + pw, oy + p_h_body], radius=24, outline=(255, 255, 255, 165), width=2)

    lip_y1, lip_y2 = oy + p_h_body - 22, oy + ph + 8
    d.rounded_rectangle([ox - 12, lip_y1, ox + pw + 12, lip_y2], radius=16, fill=(224, 230, 242, 255), outline=(255, 255, 255, 245), width=2)
    d.rounded_rectangle([ox - 10, lip_y1 + 3, ox + pw + 10, lip_y1 + 14], radius=8, fill=(250, 252, 255, 255))
    d.rounded_rectangle([ox - 10, lip_y2 - 11, ox + pw + 10, lip_y2 - 2], radius=8, fill=(176, 184, 206, 255))

    return canv.rotate(2.2, expand=True, resample=Image.Resampling.BICUBIC)


def build_real_wheel_disc_and_overlay(slices: list[str], inner_diam: int = 348, rim_w: int = 24) -> tuple[Image.Image, Image.Image]:
    ss = 2
    D = inner_diam * ss
    cx = cy = D / 2.0
    R = D * 0.49
    disc = Image.new("RGBA", (D, D), (0, 0, 0, 0))
    draw = ImageDraw.Draw(disc)
    c1, c2 = "#F0275F", "#5B8DFF"
    n = 6
    arc_deg = 360.0 / n
    labels = (slices + ["-20% REMISE", "CAFÉ OFFERT", "-10% REMISE", "PERDU", "DESSERT", "SURPRISE"])[:n]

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

    f_lbl = load_font(19 * ss, style="lilita")
    for i in range(n):
        mid_deg = -90 + i * arc_deg + 30.0
        txt = clean_drawable_text(labels[i])[:14]
        words = txt.split()
        lines = [words[0], " ".join(words[1:])[:12]] if (len(words) >= 2 and len(txt) > 8) else [txt]
        tl = Image.new("RGBA", (260 * ss, 96 * ss), (0, 0, 0, 0))
        td = ImageDraw.Draw(tl)
        y0 = (96 * ss - len(lines) * (22 * ss)) // 2
        for li, ln in enumerate(lines):
            bb = td.textbbox((0, 0), ln, font=f_lbl)
            tx = (260 * ss - (bb[2] - bb[0])) // 2
            ty = y0 + li * (22 * ss)
            td.text((tx, ty), ln, font=f_lbl, fill=(255, 255, 255, 255), stroke_width=4, stroke_fill=(120, 14, 52, 255))
        rot_a = -mid_deg + (180 if 90 < (mid_deg % 360) < 270 else 0)
        rt = tl.rotate(rot_a, expand=True, resample=Image.Resampling.BICUBIC)
        rad = math.radians(mid_deg)
        disc.alpha_composite(rt, (int(cx + R * 0.62 * math.cos(rad) - rt.width / 2), int(cy + R * 0.62 * math.sin(rad) - rt.height / 2)))

    disc_small = disc.resize((inner_diam, inner_diam), Image.Resampling.LANCZOS)

    pad = rim_w + 40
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
        bd.ellipse([bx - 6, by - 6, bx + 6, by + 6], fill=(255, 236, 148, 255), outline=(92, 48, 4, 220), width=2)
        bd.ellipse([bx - 3, by - 3, bx + 1, by], fill=(255, 255, 255, 255))

    hr = int(inner_diam * 0.118)
    bd.ellipse([ocx - hr - 10, ocy - hr - 10, ocx + hr + 10, ocy + hr + 10], fill=(255, 194, 26, 255), outline=(95, 48, 4, 255), width=3)
    bd.ellipse([ocx - hr, ocy - hr, ocx + hr, ocy + hr], fill=(255, 255, 255, 255), outline=(210, 150, 15, 255), width=2)
    gr = int(hr * 0.46)
    bd.rounded_rectangle([ocx - gr, ocy - gr + 3, ocx + gr, ocy + gr + 3], radius=4, fill=(255, 61, 119, 255))
    bd.rectangle([ocx - 3, ocy - gr + 3, ocx + 3, ocy + gr + 3], fill=(255, 226, 122, 255))
    bd.rectangle([ocx - gr, ocy, ocx + gr, ocy + 5], fill=(255, 226, 122, 255))

    pt_top, pt_tip, pw_p = int(ocy - r_out - 24), int(ocy - r_in + 22), 23
    pts = [
        (ocx, pt_tip), (ocx - 15, pt_tip - 20), (ocx - pw_p, pt_top + 24),
        (ocx - 11, pt_top), (ocx + 11, pt_top), (ocx + pw_p, pt_top + 24), (ocx + 15, pt_tip - 20),
    ]
    bd.polygon(pts, fill=(255, 59, 48, 255), outline=(95, 20, 0, 255))
    bd.ellipse([ocx - 6, pt_top + 14, ocx + 6, pt_top + 26], fill=(255, 214, 70, 255), outline=(255, 255, 255, 240), width=2)
    return disc_small, ov


def build_wheel_iphone_shell(market_cfg: dict) -> tuple[Image.Image, tuple[int, int], tuple[int, int]]:
    """
    Builds the realistic 19.5:9 iPhone sprite on an opaque `"RGB"` canvas using `"RGBA"` blending:
      - Zero see-through corner bubbles!
      - True frosted white glass halo behind the wheel!
      - True candy-pink glossy highlight on the top half of `LANCEZ LA ROUE` (no dark grey hole)!
    """
    sc_w, sc_h = PHONE_SCREEN_W, PHONE_SCREEN_H
    sc_rgb = make_diagonal_gradient(sc_w, sc_h, (252, 70, 107), (63, 94, 251))
    sd = ImageDraw.Draw(sc_rgb, "RGBA")
    cx = sc_w // 2
    w_cy = 486

    # Frosted glass halo behind the wheel (blended cleanly onto RGB gradient, 100% opaque!)
    sd.ellipse([cx - 214, w_cy - 210, cx + 214, w_cy + 210], fill=(255, 255, 255, 44), outline=(255, 255, 255, 130), width=3)

    # Crisp 4-point twinkling stars around the wheel
    for sx, sy, sr in [
        (44, 268, 18), (sc_w - 44, 248, 16), (sc_w - 38, 655, 20),
        (44, 675, 15), (78, 790, 13), (sc_w - 78, 805, 16),
    ]:
        draw_four_point_star(sd, sx, sy, sr)

    f_pt = load_font(27, "lilita")
    for i, ln in enumerate((market_cfg["phone_title_1"], market_cfg["phone_title_2"])):
        bb = sd.textbbox((0, 0), ln, font=f_pt)
        sd.text((cx - (bb[2] - bb[0]) // 2, 98 + i * 35), ln, font=f_pt, fill=(255, 255, 255, 255), stroke_width=4, stroke_fill=(155, 16, 68, 255))

    # Candy-pink `LANCEZ LA ROUE` pill button with proper alpha-blended shadow & top gloss!
    bw, bh = 324, 68
    bx1, by1 = cx - bw // 2, 764
    sd.rounded_rectangle([bx1, by1 + 7, bx1 + bw, by1 + bh + 7], radius=34, fill=(28, 10, 48, 115))
    sd.rounded_rectangle([bx1, by1, bx1 + bw, by1 + bh], radius=34, fill=(255, 61, 119, 255), outline=(255, 255, 255, 240), width=4)
    sd.rounded_rectangle([bx1 + 14, by1 + 6, bx1 + bw - 14, by1 + bh // 2], radius=18, fill=(255, 255, 255, 55))
    f_btn = load_font(25, "lilita")
    bb = sd.textbbox((0, 0), market_cfg["phone_btn"], font=f_btn)
    sd.text((cx - (bb[2] - bb[0]) // 2, by1 + 19), market_cfg["phone_btn"], font=f_btn, fill=(255, 255, 255, 255))

    ph_spr, (sx_off, sy_off) = wrap_iphone_chassis(sc_rgb, status_theme="light", tilt_deg=0.0)
    return ph_spr, (sx_off + cx, sy_off + w_cy), (sx_off + cx, sy_off + 858)


def build_google_5star_iphone_sprite(market_cfg: dict, sector_label: str, lit_stars: int, custom_review: str = '') -> Image.Image:
    """
    Renders the Google 5-Star Review screen inside the realistic 19.5:9 iPhone chassis:
      - 5 true geometric vector stars (`draw_five_point_star` -> ZERO `▯` missing glyph boxes!)
      - Auto-fitted profession subtitle (never cuts 'Salons de Coiffure & Barbiers' mid-word into 'Barbi'!)
      - Vector emerald star + vector white checkmark on the bottom pills!
    """
    sc_w, sc_h = PHONE_SCREEN_W, PHONE_SCREEN_H
    sc_rgb = Image.new("RGB", (sc_w, sc_h), (246, 248, 252))
    d = ImageDraw.Draw(sc_rgb, "RGBA")

    d.rectangle([0, 0, sc_w, 215], fill=(232, 240, 254, 255))

    cx1, cy1, cx2, cy2 = 28, 138, sc_w - 28, sc_h - 96
    d.rounded_rectangle([cx1 + 3, cy1 + 6, cx2 + 3, cy2 + 6], radius=32, fill=(20, 30, 55, 24))
    d.rounded_rectangle([cx1, cy1, cx2, cy2], radius=32, fill=(255, 255, 255, 255), outline=(222, 228, 238, 255), width=2)

    d.ellipse([cx1 + 28, cy1 + 32, cx1 + 92, cy1 + 96], fill=(66, 133, 244, 255))
    f_g = load_font(36, "outfit_bold")
    gb = d.textbbox((0, 0), "G", font=f_g)
    d.text((cx1 + 60 - (gb[2] - gb[0]) // 2, cy1 + 41), "G", font=f_g, fill=(255, 255, 255, 255))

    d.text((cx1 + 108, cy1 + 32), "Avis Google", font=load_font(28, "outfit_bold"), fill=(24, 26, 32, 255))

    # Smart auto-fit subtitle so 'Salons de Coiffure & Barbiers' never truncates mid-word!
    sec_clean = clean_drawable_text(sector_label)
    max_sec_w = (cx2 - 22) - (cx1 + 108)
    f_sec = load_font(19, "outfit_med")
    for pt_try in (19, 17, 15, 14):
        f_sec = load_font(pt_try, "outfit_med")
        if d.textbbox((0, 0), sec_clean, font=f_sec)[2] <= max_sec_w:
            break
    if d.textbbox((0, 0), sec_clean, font=f_sec)[2] > max_sec_w and " " in sec_clean:
        # Clean word-boundary trim only if still wider at 14px
        w_parts = sec_clean.split()
        while len(w_parts) > 2 and d.textbbox((0, 0), " ".join(w_parts), font=f_sec)[2] > max_sec_w:
            w_parts.pop()
        sec_clean = " ".join(w_parts)
    d.text((cx1 + 108, cy1 + 70), sec_clean, font=f_sec, fill=(100, 110, 125, 255))

    # 5 True Geometric Vector 5-Pointed Stars (100% immune to `▯` tofu boxes!)
    star_y = cy1 + 172
    star_x0 = cx1 + 70
    star_step = 74
    for i in range(5):
        is_lit = i < lit_stars
        s_col = (251, 188, 4, 255) if is_lit else (220, 226, 236, 255)
        s_out = (230, 162, 0, 255) if is_lit else None
        draw_five_point_star(d, star_x0 + i * star_step, star_y, outer_r=26.0, fill=s_col, outline=s_out)

    d.rounded_rectangle([cx1 + 26, cy1 + 240, cx2 - 26, cy1 + 462], radius=20, fill=(248, 250, 253, 255), outline=(226, 232, 240, 255), width=2)
    f_rv = load_font(22, "outfit_med")
    rev_txt = clean_drawable_text(custom_review) if len(clean_drawable_text(custom_review)) >= 25 else clean_drawable_text(market_cfg["google_review_sample"])
    words = rev_txt.split()
    lines, curr = [], []
    for w in words:
        cand = " ".join(curr + [w])
        if d.textbbox((0, 0), cand, font=f_rv)[2] <= (cx2 - cx1 - 88) or not curr:
            curr.append(w)
        else:
            lines.append(" ".join(curr))
            curr = [w]
    if curr:
        lines.append(" ".join(curr))
    ry = cy1 + 268
    for ln in lines[:4]:
        d.text((cx1 + 44, ry), ln, font=f_rv, fill=(42, 48, 58, 255))
        ry += 34

    # Green Unlocked Pill with True Emerald Vector Star
    d.rounded_rectangle([cx1 + 26, cy1 + 496, cx2 - 26, cy1 + 570], radius=18, fill=(232, 250, 240, 255), outline=(165, 230, 195, 255), width=2)
    rw_txt = "Roue débloquée après votre avis !"
    f_rw = load_font(19, "outfit_bold")
    rwb = d.textbbox((0, 0), rw_txt, font=f_rw)
    rw_total_w = 28 + (rwb[2] - rwb[0])
    rw_x0 = (sc_w - rw_total_w) // 2
    draw_five_point_star(d, rw_x0 + 10, cy1 + 533, outer_r=11.0, fill=(16, 158, 82, 255))
    d.text((rw_x0 + 28, cy1 + 521), rw_txt, font=f_rw, fill=(15, 118, 62, 255))

    # Google Blue Published Button with True White Vector Checkmark + Clean Text (ZERO `★`, ZERO `✓` glyph risk!)
    d.rounded_rectangle([cx1 + 26, cy2 - 110, cx2 - 26, cy2 - 38], radius=36, fill=(26, 115, 232, 255))
    pb_txt = "Avis 5 étoiles publié"
    f_pb = load_font(24, "outfit_bold")
    pbb = d.textbbox((0, 0), pb_txt, font=f_pb)
    pb_total_w = 34 + (pbb[2] - pbb[0])
    pb_x0 = (sc_w - pb_total_w) // 2
    draw_vector_checkmark(d, pb_x0 + 11, cy2 - 74, size=18.0, color=(255, 255, 255, 255), width=4)
    d.text((pb_x0 + 34, cy2 - 88), pb_txt, font=f_pb, fill=(255, 255, 255, 255))

    ph_spr, _ = wrap_iphone_chassis(sc_rgb, status_theme="dark", tilt_deg=0.0)
    return ph_spr


def draw_confetti_and_phone_win_toast(
    frame_rgba: Image.Image,
    dt_since_win: float,
    win_label: str,
    market_cfg: dict,
    toast_cx: int,
    toast_y: int,
):
    """Draws the crisp white winning pill inside the iPhone (with a true golden vector star!) + rotated confetti ribbons."""
    fx_layer = Image.new("RGBA", frame_rgba.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(fx_layer)

    tw_box, th_box = 382, 62
    tx1, ty1 = toast_cx - tw_box // 2, toast_y
    d.rounded_rectangle([tx1 + 2, ty1 + 5, tx1 + tw_box + 2, ty1 + th_box + 5], radius=20, fill=(15, 8, 35, 95))
    d.rounded_rectangle([tx1, ty1, tx1 + tw_box, ty1 + th_box], radius=20, fill=(255, 255, 255, 252))

    f_tst = load_font(22, "outfit_bold")
    pill_str = f"Gagné : {clean_drawable_text(win_label)} !"[:28]
    pbb = d.textbbox((0, 0), pill_str, font=f_tst)
    tot_pw = 32 + (pbb[2] - pbb[0])
    px0 = toast_cx - tot_pw // 2
    draw_five_point_star(d, px0 + 11, ty1 + 31, outer_r=12.5, fill=(251, 188, 4, 255), outline=(215, 145, 0, 255))
    d.text((px0 + 30, ty1 + 17), pill_str, font=f_tst, fill=(10, 122, 58, 255))

    # Dynamic rotated confetti ribbons
    rng = np.random.default_rng(777)
    colors = [
        (255, 61, 119, 255), (255, 206, 40, 255), (18, 201, 152, 255),
        (91, 141, 255, 255), (201, 189, 247, 255), (255, 140, 40, 255),
    ]
    for i in range(88):
        ang = rng.uniform(0, 2 * math.pi)
        spd = rng.uniform(240, 880)
        x = 540 + math.cos(ang) * spd * dt_since_win
        y = 830 + math.sin(ang) * spd * dt_since_win + 420 * (dt_since_win ** 2)
        if 24 <= x <= 1056 and 80 <= y <= 1840:
            # Keep the win toast pill completely unobstructed!
            if (tx1 - 16) <= x <= (tx1 + tw_box + 16) and (ty1 - 16) <= y <= (ty1 + th_box + 16):
                continue
            w_c = float(rng.integers(10, 21))
            h_c = float(rng.integers(6, 13))
            rot = rng.uniform(0, math.pi) + dt_since_win * rng.uniform(-4.0, 4.0)
            ca, sa = math.cos(rot), math.sin(rot)
            corners = [
                (x + (-w_c * ca - -h_c * sa), y + (-w_c * sa + -h_c * ca)),
                (x + ( w_c * ca - -h_c * sa), y + ( w_c * sa + -h_c * ca)),
                (x + ( w_c * ca -  h_c * sa), y + ( w_c * sa +  h_c * ca)),
                (x + (-w_c * ca -  h_c * sa), y + (-w_c * sa +  h_c * ca)),
            ]
            d.polygon(corners, fill=colors[i % len(colors)])

    frame_rgba.alpha_composite(fx_layer)
    draw_tiktok_pop_caption(
        frame_rgba,
        f"{market_cfg['win_header']} {clean_drawable_text(win_label)}",
        y_center=282,
        font=load_font(54, "outfit_bold"),
    )


def _wrap_cover_lines(draw: ImageDraw.ImageDraw, text: str, font, max_w: int, max_lines: int = 3) -> list[str]:
    words = clean_drawable_text(text).split()
    lines, curr = [], []
    for w in words:
        cand = " ".join(curr + [w])
        if draw.textbbox((0, 0), cand, font=font)[2] <= max_w or not curr:
            curr.append(w)
        else:
            lines.append(" ".join(curr))
            curr = [w]
    if curr:
        lines.append(" ".join(curr))
    return lines[:max_lines]


def build_feed_cover_overlay(
    sector: dict,
    cover_headline: str,
    palette_idx: int = 0,
) -> Image.Image:
    """
    Builds the 0.00s-1.40s Full-Screen Profession Feed Cover Overlay with 4 ROTATING EDITORIAL LAYOUTS
    strictly positioned inside TikTok's 3:4 Profile Grid safe zone (`y = 650..1240`, `x = 88..992`):
      - Layout 0: Creator Pill Badge + Bold White/Gold Outlined Hook
      - Layout 1: Tilted (-1.6°) SpinToKeep Neo-Brutalist Butter/Lilac Poster Card (`#2B2D2F` border + hard shadow)
      - Layout 2: High-Impact Marker Highlight Strip behind the payoff line
      - Layout 3: Clean Frosted White Creator Speech Card with Colored Profession Tab
    Every consecutive post on `@spintokeep` gets a DIFFERENT profession HD video + DIFFERENT layout + DIFFERENT color!
    """
    ov = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0))
    bg_col, fg_col, brd_col = COVER_BADGE_PALETTES[palette_idx % len(COVER_BADGE_PALETTES)]
    layout_style = palette_idx % 4

    badge_txt = COVER_BADGE_BY_SLUG.get(
        sector.get("slug", ""),
        clean_drawable_text(sector.get("label", "COMMERCE LOCAL")).upper()[:26],
    )
    hl_clean = clean_drawable_text(cover_headline).upper() or "PLUS D'AVIS GOOGLE CHAQUE SEMAINE"

    if layout_style == 0:
        # --- LAYOUT 0: Creator Pill + Oversized White/Gold Outlined Hook (centered y=710..1150) ---
        vig = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0))
        ImageDraw.Draw(vig).ellipse([50, 620, 1030, 1230], fill=(10, 12, 20, 136))
        ov.alpha_composite(vig.filter(ImageFilter.GaussianBlur(radius=65)))

        d = ImageDraw.Draw(ov)
        f_badge = load_font(30, "outfit_bold")
        bb_b = d.textbbox((0, 0), badge_txt, font=f_badge)
        bw, bh = (bb_b[2] - bb_b[0]) + 64, 66
        bx1, by1 = (1080 - bw) // 2, 715
        d.rounded_rectangle([bx1 + 4, by1 + 6, bx1 + bw + 4, by1 + bh + 6], radius=33, fill=(0, 0, 0, 165))
        d.rounded_rectangle([bx1, by1, bx1 + bw, by1 + bh], radius=33, fill=(*bg_col, 255), outline=(*brd_col, 245), width=4)
        d.text((bx1 + (bw - (bb_b[2] - bb_b[0])) // 2, by1 + 15), badge_txt, font=f_badge, fill=(*fg_col, 255))

        f_cov = load_font(64, "outfit_bold")
        lines = _wrap_cover_lines(d, hl_clean, f_cov, max_w=880, max_lines=3)
        y_curr = 818
        for idx_l, ln in enumerate(lines):
            bb = d.textbbox((0, 0), ln, font=f_cov)
            tx = (1080 - (bb[2] - bb[0])) // 2
            fill_c = (255, 226, 98, 255) if (idx_l == len(lines) - 1 and len(lines) >= 2) else (255, 255, 255, 255)
            d.text((tx + 4, y_curr + 7), ln, font=f_cov, fill=(0, 0, 0, 210), stroke_width=10, stroke_fill=(0, 0, 0, 210))
            d.text((tx, y_curr), ln, font=f_cov, fill=fill_c, stroke_width=9, stroke_fill=(16, 16, 22, 255))
            y_curr += 78

    elif layout_style == 1:
        # --- LAYOUT 1: SpinToKeep Neo-Brutalist Tilted Sticker Card (-1.6°, Butter/Lilac + thick ink border) ---
        card_layer = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0))
        cd = ImageDraw.Draw(card_layer)
        f_cov = load_font(56, "outfit_bold")
        lines = _wrap_cover_lines(cd, hl_clean, f_cov, max_w=760, max_lines=3)
        card_w = 880
        card_h = 140 + len(lines) * 70
        cx1, cy1 = (1080 - card_w) // 2, 940 - card_h // 2
        sticker_bg = (248, 228, 163, 252) if (palette_idx % 2 == 0) else (231, 225, 253, 252)

        # Hard Neo-Brutalist offset ink shadow + card body
        cd.rounded_rectangle([cx1 + 12, cy1 + 14, cx1 + card_w + 12, cy1 + card_h + 14], radius=34, fill=(28, 29, 34, 240))
        cd.rounded_rectangle([cx1, cy1, cx1 + card_w, cy1 + card_h], radius=34, fill=sticker_bg, outline=(28, 29, 34, 255), width=6)

        # Top overlapping colored profession pill
        f_badge = load_font(28, "outfit_bold")
        bb_b = cd.textbbox((0, 0), badge_txt, font=f_badge)
        bw, bh = (bb_b[2] - bb_b[0]) + 56, 58
        bx1, by1 = (1080 - bw) // 2, cy1 - 29
        cd.rounded_rectangle([bx1 + 4, by1 + 5, bx1 + bw + 4, by1 + bh + 5], radius=29, fill=(28, 29, 34, 255))
        cd.rounded_rectangle([bx1, by1, bx1 + bw, by1 + bh], radius=29, fill=(*bg_col, 255), outline=(28, 29, 34, 255), width=5)
        cd.text((bx1 + (bw - (bb_b[2] - bb_b[0])) // 2, by1 + 13), badge_txt, font=f_badge, fill=(*fg_col, 255))

        y_curr = cy1 + 58
        for ln in lines:
            bb = cd.textbbox((0, 0), ln, font=f_cov)
            cd.text(((1080 - (bb[2] - bb[0])) // 2, y_curr), ln, font=f_cov, fill=(28, 29, 34, 255))
            y_curr += 70

        ov.alpha_composite(card_layer.rotate(1.6, resample=Image.Resampling.BICUBIC))

    elif layout_style == 2:
        # --- LAYOUT 2: Creator Highlight Marker Strip (White top lines + vibrant highlight box on final line) ---
        vig = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0))
        ImageDraw.Draw(vig).ellipse([40, 620, 1040, 1240], fill=(10, 12, 20, 145))
        ov.alpha_composite(vig.filter(ImageFilter.GaussianBlur(radius=65)))

        d = ImageDraw.Draw(ov)
        f_badge = load_font(27, "outfit_bold")
        bb_b = d.textbbox((0, 0), badge_txt, font=f_badge)
        bw, bh = (bb_b[2] - bb_b[0]) + 52, 54
        bx1, by1 = (1080 - bw) // 2, 710
        d.rounded_rectangle([bx1, by1, bx1 + bw, by1 + bh], radius=16, fill=(18, 20, 28, 225), outline=(*bg_col, 255), width=3)
        d.text((bx1 + (bw - (bb_b[2] - bb_b[0])) // 2, by1 + 11), badge_txt, font=f_badge, fill=(255, 255, 255, 255))

        f_cov = load_font(62, "outfit_bold")
        lines = _wrap_cover_lines(d, hl_clean, f_cov, max_w=860, max_lines=3)
        y_curr = 804
        for idx_l, ln in enumerate(lines):
            bb = d.textbbox((0, 0), ln, font=f_cov)
            tw_ln = bb[2] - bb[0]
            tx = (1080 - tw_ln) // 2
            if idx_l == len(lines) - 1:
                pad_x = 28
                d.rounded_rectangle(
                    [tx - pad_x + 4, y_curr - 6 + 6, tx + tw_ln + pad_x + 4, y_curr + 72 + 6],
                    radius=20, fill=(0, 0, 0, 175),
                )
                d.rounded_rectangle(
                    [tx - pad_x, y_curr - 6, tx + tw_ln + pad_x, y_curr + 72],
                    radius=20, fill=(*bg_col, 255), outline=(255, 255, 255, 235), width=4,
                )
                d.text((tx, y_curr), ln, font=f_cov, fill=(*fg_col, 255))
            else:
                d.text((tx + 4, y_curr + 6), ln, font=f_cov, fill=(0, 0, 0, 210), stroke_width=9, stroke_fill=(0, 0, 0, 210))
                d.text((tx, y_curr), ln, font=f_cov, fill=(255, 255, 255, 255), stroke_width=8, stroke_fill=(16, 16, 22, 255))
            y_curr += 84

    else:
        # --- LAYOUT 3: Clean Frosted White Creator Card with Colored Header Bar ---
        d = ImageDraw.Draw(ov)
        f_cov = load_font(54, "outfit_bold")
        lines = _wrap_cover_lines(d, hl_clean, f_cov, max_w=760, max_lines=3)
        card_w = 876
        card_h = 152 + len(lines) * 68
        cx1, cy1 = (1080 - card_w) // 2, 945 - card_h // 2

        d.rounded_rectangle([cx1 + 10, cy1 + 14, cx1 + card_w + 10, cy1 + card_h + 14], radius=36, fill=(15, 18, 28, 195))
        d.rounded_rectangle([cx1, cy1, cx1 + card_w, cy1 + card_h], radius=36, fill=(255, 255, 255, 248), outline=(24, 26, 34, 255), width=5)

        # Top colored banner bar inside card
        d.rounded_rectangle([cx1 + 22, cy1 + 20, cx1 + card_w - 22, cy1 + 80], radius=20, fill=(*bg_col, 255))
        f_badge = load_font(27, "outfit_bold")
        bb_b = d.textbbox((0, 0), badge_txt, font=f_badge)
        d.text(((1080 - (bb_b[2] - bb_b[0])) // 2, cy1 + 33), badge_txt, font=f_badge, fill=(*fg_col, 255))

        y_curr = cy1 + 104
        for ln in lines:
            bb = d.textbbox((0, 0), ln, font=f_cov)
            d.text(((1080 - (bb[2] - bb[0])) // 2, y_curr), ln, font=f_cov, fill=(22, 24, 32, 255))
            y_curr += 68

    return ov


def build_endcard_overlay(market_cfg: dict, hero_chevalet: Image.Image, full_wheel: Image.Image) -> Image.Image:
    ov = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)

    d.rounded_rectangle([130, 190, 950, 378], radius=34, fill=(16, 16, 22, 232), outline=(255, 255, 255, 68), width=3)
    f_b1 = load_font(54, "outfit_bold")
    f_b2 = load_font(46, "outfit_bold")
    for idx, (txt, fnt, col) in enumerate([
        (market_cfg["endcard_banner_1"], f_b1, (255, 255, 255, 255)),
        (market_cfg["endcard_banner_2"], f_b2, (255, 224, 102, 255)),
    ]):
        bb = d.textbbox((0, 0), txt, font=fnt)
        d.text(((1080 - (bb[2] - bb[0])) // 2, 214 + idx * 70), txt, font=fnt, fill=col)

    sc_w, sc_h = PHONE_SCREEN_W, PHONE_SCREEN_H
    sc = Image.new("RGBA", (sc_w, sc_h), (13, 17, 32, 255))
    cx = sc_w // 2
    mw_in = full_wheel.resize((250, 250), Image.Resampling.LANCZOS)
    sc.alpha_composite(mw_in, (cx - 125, 145))

    sc_rgb = sc.convert("RGB")
    sd = ImageDraw.Draw(sc_rgb, "RGBA")

    f_logo = load_font(54, "outfit_bold")
    f_dom = load_font(28, "outfit_med")
    lb = sd.textbbox((0, 0), "SpinToKeep", font=f_logo)
    sd.text((cx - (lb[2] - lb[0]) // 2, 430), "SpinToKeep", font=f_logo, fill=(255, 255, 255, 255))
    db = sd.textbbox((0, 0), "spintokeep.com", font=f_dom)
    sd.text((cx - (db[2] - db[0]) // 2, 502), "spintokeep.com", font=f_dom, fill=(185, 196, 222, 255))

    bw, bh = 376, 84
    bx1, by1 = cx - bw // 2, 602
    sd.rounded_rectangle([bx1, by1, bx1 + bw, by1 + bh], radius=26, fill=(238, 48, 68, 255), outline=(255, 255, 255, 225), width=3)
    f_eb = load_font(32, "outfit_bold")
    ebb = sd.textbbox((0, 0), market_cfg["endcard_btn"], font=f_eb)
    sd.text((cx - (ebb[2] - ebb[0]) // 2, by1 + 22), market_cfg["endcard_btn"], font=f_eb, fill=(255, 255, 255, 255))

    f_es = load_font(21, "outfit_med")
    esb = sd.textbbox((0, 0), market_cfg["endcard_sub"], font=f_es)
    sd.text((cx - (esb[2] - esb[0]) // 2, 716), market_cfg["endcard_sub"], font=f_es, fill=(175, 186, 214, 255))

    dark_iphone, _ = wrap_iphone_chassis(sc_rgb, status_theme="light", tilt_deg=3.5)
    ph_duo = dark_iphone.resize((int(dark_iphone.width * 0.88), int(dark_iphone.height * 0.88)), Image.Resampling.LANCZOS)
    chev_duo = hero_chevalet.resize((int(hero_chevalet.width * 0.72), int(hero_chevalet.height * 0.72)), Image.Resampling.LANCZOS)

    ov.alpha_composite(chev_duo, (96, 865))
    ov.alpha_composite(ph_duo, (395, 435))
    return ov


# ==============================================================================
# 5. FULL 5-SHOT COMMERCIAL ASSEMBLER — STARTS IMMEDIATELY WITH THE WHEEL @ 0.0s!
# ==============================================================================
def render_5shot_commercial_mp4(
    repo_root: Path,
    script: CommercialSpotScript,
    sector: dict,
    market_cfg: dict,
    t_state: dict,
    out_mp4: Path,
    mood_cfg: dict | None = None,
    market_code: str = 'FR',
) -> dict:
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        raise RuntimeError("FFmpeg introuvable sur le runner.")

    if TMP_WORK_DIR.exists():
        shutil.rmtree(TMP_WORK_DIR)
    TMP_WORK_DIR.mkdir(parents=True)

    voice_wav = TMP_WORK_DIR / "voice.wav"
    voice_dur, voice_engine = synthesize_commercial_voice(script.spoken_full_script, market_cfg, voice_wav, ffmpeg_bin, market_code=market_code)
    total_dur = max(14.6, min(17.8, voice_dur + 0.70))

    # PROFESSION-COVER + RAPID WHEEL POP-IN TIMELINE (v4.1):
    # - Plan 0 (0.00s -> 1.15s): Full-Screen Sharp Profession Cover (captured by Frame 0, 500ms & 1000ms thumbnails -> ZERO wheel on feed grid!)
    # - Plan 1 (1.15s -> 34% ~ 5.2s): Snappy 0.22s spring pop-in of the 19.5:9 iPhone + Spinning Golden Wheel -> Confetti Win @ ~3.75s!
    # - Plan 2 (34%   -> 53% ~ 8.1s): Real Shopkeeper HD Video + SpinToKeep 3D Chevalet QR on counter
    # - Plan 3 (53%   -> 71% ~ 10.9s): Customer B-Roll + Realistic 19.5:9 iPhone showing 5-Star Google Review
    # - Plan 4 (71%   -> 85% ~ 13.1s): Second Full-Screen Profession HD Video + Sales/Clients caption
    # - Plan 5 (85%   -> 100% ~ 15.4s): Hero Duo End-Card (3D Chevalet QR + Tilted 19.5:9 Dark iPhone `Spintokeep.com`)
    t_cover_end = 1.40
    t_s1_win = max(t_cover_end + 2.2, total_dur * 0.245)
    t_s1_end = max(t_s1_win + 1.3, total_dur * 0.34)
    t_s2_end = total_dur * 0.53
    t_s3_end = total_dur * 0.71
    t_s4_end = total_dur * 0.85

    win_idx = max(0, min(5, int(script.winning_slice_index)))
    slices_clean = [clean_drawable_text(s) for s in (script.wheel_slices or [])][:6]
    while len(slices_clean) < 6:
        slices_clean.append(sector["sample_win"])
    if any(bad_w in slices_clean[win_idx].lower() for bad_w in ("perdu", "rejou")):
        slices_clean[win_idx] = sector["sample_win"]

    master_wav = TMP_WORK_DIR / "master_commercial.wav"
    build_commercial_master_audio(repo_root, voice_wav, total_dur, t_cover_end, t_s1_win, win_idx, master_wav, ffmpeg_bin, mood_cfg=mood_cfg)

    s1_queries = list(sector.get("scene1_queries") or []) + list(script.pixabay_queries_scene1 or [])
    s2_queries = list(sector.get("scene2_queries") or []) + list(script.pixabay_queries_scene2 or [])
    theme_tags = {
        t.strip().lower()
        for t in (list(sector.get("theme_tags") or []) + list(script.theme_keywords_en or []))
        if t and len(t.strip()) >= 3
    }
    pix_cat = str(sector.get("pixabay_cat") or "")
    allow_anim = bool(sector.get("allow_animals", False))

    used_broll = set(t_state.get("used_broll_ids", []))
    mp4_a, img_a, lbl_a = acquire_thematic_broll(
        s1_queries, theme_tags, pix_cat, allow_anim, sector["label"], TMP_WORK_DIR / "scene_merchant", used_broll
    )
    mp4_b, img_b, lbl_b = acquire_thematic_broll(
        s2_queries + s1_queries, theme_tags, pix_cat, allow_anim, sector["label"], TMP_WORK_DIR / "scene_customer", used_broll
    )
    t_state["used_broll_ids"] = list(used_broll)[-180:]

    sampler_merchant = LiveBrollSampler(mp4_path=mp4_a, photo_path=img_a, seed=1)
    sampler_customer = LiveBrollSampler(
        mp4_path=mp4_b or mp4_a,
        photo_path=img_b if (mp4_b is None and img_b is not None) else (img_a if mp4_b is None else None),
        seed=2,
    )
    broll_mode = f"{lbl_a} + {lbl_b}" if lbl_a != lbl_b else lbl_a

    f_pop = load_font(56, "outfit_bold")
    palette_idx = int(t_state.get("matrix_cursor", 0))
    feed_cover_ov = build_feed_cover_overlay(sector, script.cover_headline or script.shot1_pop_caption, palette_idx=palette_idx)
    hero_chevalet = build_hero_chevalet_qr_sprite(market_cfg)
    wheel_disc, wheel_ov = build_real_wheel_disc_and_overlay(slices_clean, inner_diam=348, rim_w=24)
    wheel_iphone, (ph_wcx, ph_wcy), (ph_tcx, ph_ty) = build_wheel_iphone_shell(market_cfg)
    google_iphones = {
        st: build_google_5star_iphone_sprite(market_cfg, sector["label"], st, custom_review=script.google_review_snippet)
        for st in range(1, 6)
    }

    full_wheel_preview = Image.new("RGBA", (wheel_ov.width, wheel_ov.height), (0, 0, 0, 0))
    full_wheel_preview.alpha_composite(wheel_disc, ((wheel_ov.width - wheel_disc.width) // 2, (wheel_ov.height - wheel_disc.height) // 2))
    full_wheel_preview.alpha_composite(wheel_ov, (0, 0))
    endcard_ov = build_endcard_overlay(market_cfg, hero_chevalet, full_wheel_preview)

    fps = 30
    total_frames = int(round(total_dur * fps))
    tot_rot_deg = 360.0 * 3.0 + (360.0 - (win_idx * 60.0 + 30.0))

    cmd = [
        ffmpeg_bin, "-y",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "1080x1920", "-r", str(fps), "-i", "-",
        "-i", str(master_wav),
        "-c:v", "libx264", "-preset", "veryfast", "-g", "15", "-crf", "23", "-maxrate", "2300k", "-bufsize", "4600k", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "128k",
        "-movflags", "+faststart", "-shortest",
        str(out_mp4),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)

    for f_idx in range(total_frames):
        t = f_idx / float(fps)

        if t < t_cover_end:
            # PLAN 0 (0.00s - 1.15s): FULL-SCREEN SHARP PROFESSION COVER FOR FEED GRID (ZERO WHEEL!)
            u_cov = t / t_cover_end
            bg = sampler_merchant.get_frame(f_idx, u_cov * 0.35, blur_sigma=0.0, darken=0.08).convert("RGBA")
            bg.alpha_composite(feed_cover_ov, (0, 0))

        elif t < t_s1_end:
            # PLAN 1 (1.15s - 5.2s): DYNAMIC 0.22s POP-IN OF REALISTIC 19.5:9 iPHONE + SPINNING GOLDEN WHEEL + CONFETTI!
            dt_wheel = t - t_cover_end
            pop_u = min(1.0, dt_wheel / 0.22)
            blur_now = 12.5 * pop_u
            dark_now = 0.08 + 0.18 * pop_u
            u_shot = t / max(0.1, t_s1_end)
            bg = sampler_merchant.get_frame(f_idx, u_shot, blur_sigma=blur_now, darken=dark_now).convert("RGBA")

            if t < t_s1_win:
                u_spin = min(1.0, dt_wheel / max(0.3, t_s1_win - t_cover_end))
                ang = tot_rot_deg * (1.0 - pow(1.0 - u_spin, 3.1))
            else:
                ang = tot_rot_deg

            r_disc = wheel_disc.rotate(-ang, resample=Image.Resampling.BILINEAR)

            if pop_u < 0.999:
                phone_comp = wheel_iphone.copy()
                phone_comp.alpha_composite(r_disc, (ph_wcx - wheel_disc.width // 2, ph_wcy - wheel_disc.height // 2))
                phone_comp.alpha_composite(wheel_ov, (ph_wcx - wheel_ov.width // 2, ph_wcy - wheel_ov.height // 2))
                ease = 1.0 - pow(1.0 - pop_u, 3.0)
                sc_f = 0.84 + 0.16 * ease
                nw, nh = int(phone_comp.width * sc_f), int(phone_comp.height * sc_f)
                scaled_ph = phone_comp.resize((nw, nh), Image.Resampling.BILINEAR)
                px = (1080 - nw) // 2
                py = int(425 + (1.0 - ease) * 140)
                bg.alpha_composite(scaled_ph, (px, py))
            else:
                px, py = (1080 - wheel_iphone.width) // 2, 425
                bg.alpha_composite(wheel_iphone, (px, py))
                w_abs_x, w_abs_y = px + ph_wcx, py + ph_wcy
                bg.alpha_composite(r_disc, (w_abs_x - wheel_disc.width // 2, w_abs_y - wheel_disc.height // 2))
                bg.alpha_composite(wheel_ov, (w_abs_x - wheel_ov.width // 2, w_abs_y - wheel_ov.height // 2))

            if t < t_s1_win:
                draw_tiktok_pop_caption(bg, script.shot1_pop_caption, y_center=282, font=f_pop)
            else:
                px_final, py_final = (1080 - wheel_iphone.width) // 2, 425
                draw_confetti_and_phone_win_toast(
                    bg, t - t_s1_win, slices_clean[win_idx], market_cfg,
                    toast_cx=px_final + ph_tcx, toast_y=py_final + ph_ty,
                )

        elif t < t_s2_end:
            u = (t - t_s1_end) / max(0.1, t_s2_end - t_s1_end)
            bg = sampler_merchant.get_frame(f_idx + 35, u, blur_sigma=0.0, darken=0.10).convert("RGBA")
            bg.alpha_composite(hero_chevalet, (525, 935))
            draw_tiktok_pop_caption(bg, script.shot2_pop_caption, y_center=282, font=f_pop)

        elif t < t_s3_end:
            u = (t - t_s2_end) / max(0.1, t_s3_end - t_s2_end)
            bg = sampler_customer.get_frame(f_idx, u, blur_sigma=9.0, darken=0.24).convert("RGBA")
            stars_lit = min(5, max(1, int(1 + u * 5.3)))
            g_ph = google_iphones[stars_lit]
            bg.alpha_composite(g_ph, ((1080 - g_ph.width) // 2, 425))
            draw_tiktok_pop_caption(bg, script.shot3_pop_caption, y_center=282, font=f_pop)

        elif t < t_s4_end:
            u = (t - t_s3_end) / max(0.1, t_s4_end - t_s3_end)
            bg = sampler_customer.get_frame(f_idx + 50, u, blur_sigma=0.0, darken=0.14).convert("RGBA")
            draw_tiktok_pop_caption(bg, script.shot4_pop_caption, y_center=860, font=f_pop)

        else:
            u = (t - t_s4_end) / max(0.1, total_dur - t_s4_end)
            bg = sampler_merchant.get_frame(f_idx, u, blur_sigma=16.0, darken=0.45).convert("RGBA")
            bg.alpha_composite(endcard_ov, (0, 0))

        proc.stdin.write(bg.convert("RGB").tobytes())

    proc.stdin.close()
    err_b = proc.stderr.read()
    if proc.wait() != 0:
        raise RuntimeError(f"FFmpeg error: {err_b.decode('utf-8', errors='ignore')[-500:]}")

    size_mb = round(out_mp4.stat().st_size / (1024 * 1024), 2)
    print(f"  [Spot v4.1 OK] {total_dur:.1f}s ({size_mb} Mo) | B-Roll : {broll_mode} | Voix : {voice_engine}")
    return {"duration_sec": round(total_dur, 1), "size_mb": size_mb, "voice_engine": voice_engine, "broll_mode": broll_mode}


# ==============================================================================
# 6. BULLETPROOF BUFFER API CLIENT v4.1 (Chunked Tus 1.0.0 + Live 500 Auto-Recovery)
# ==============================================================================
def _read_http_error_detail(exc: Exception) -> str:
    if isinstance(exc, urllib.error.HTTPError):
        try:
            body = exc.read().decode("utf-8", errors="ignore").strip()
        except Exception:
            body = ""
        return f"HTTP {exc.code} ({exc.reason}) sur {exc.url} -> {body[:400]}"
    return str(exc)


def buffer_graphql(api_key: str, query: str, variables: dict | None = None, max_retries: int = 3) -> dict:
    payload = {"query": query}
    if variables is not None:
        payload["variables"] = variables
    body_bytes = json.dumps(payload).encode("utf-8")

    last_detail = ""
    for attempt in range(max_retries):
        req = urllib.request.Request(
            BUFFER_GRAPHQL_ENDPOINT,
            data=body_bytes,
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json",
                "Authorization": f"Bearer {api_key}",
                "User-Agent": "SpinToKeep-TikTokAgent/3.5",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=45) as resp:
                raw = resp.read().decode("utf-8", errors="ignore")
                data = json.loads(raw) if raw.strip().startswith("{") else {}
            if data.get("errors"):
                raise RuntimeError(f"Buffer GraphQL errors: {data['errors']}")
            return data.get("data") or {}
        except urllib.error.HTTPError as he:
            last_detail = _read_http_error_detail(he)
            print(f"  [Buffer GraphQL] Tentative {attempt + 1}/{max_retries} : {last_detail}")
            if he.code in (500, 502, 503, 504, 429) and attempt < max_retries - 1:
                time.sleep(4 * (attempt + 1))
                continue
            raise RuntimeError(last_detail) from he
        except Exception as exc:
            last_detail = str(exc)
            print(f"  [Buffer GraphQL] Tentative {attempt + 1}/{max_retries} erreur réseau : {last_detail}")
            if attempt < max_retries - 1:
                time.sleep(4 * (attempt + 1))
                continue
            raise RuntimeError(last_detail) from exc
    raise RuntimeError(last_detail)


def upload_mp4_to_buffer_tus(api_key: str, org_id: str, mp4_path: Path) -> str:
    """
    Uploads MP4 to Buffer's Tus service (`https://uploads.buffer.com/uploads`) with two resilient strategies:
      - Strategy A (Standard 2-Step Chunked Tus 1.0.0): 0-byte POST creation -> 2 MB PATCH chunks
      - Strategy B (Fallback Single-Request POST Creation-With-Upload): sends bytes directly in POST
    """
    video_bytes = mp4_path.read_bytes()
    total_len = len(video_bytes)
    b64_fn = base64.b64encode(mp4_path.name.encode("utf-8")).decode("ascii")
    b64_ft = base64.b64encode(b"video/mp4").decode("ascii")
    b64_org = base64.b64encode(org_id.encode("utf-8")).decode("ascii")
    upload_meta = f"filename {b64_fn},filetype {b64_ft},organizationId {b64_org}"

    asset_obj: dict = {}

    # --- Strategy A: Standard Tus 1.0.0 0-byte POST creation + 2 MB chunked PATCH ---
    try:
        create_req = urllib.request.Request(
            BUFFER_TUS_UPLOAD_ENDPOINT,
            data=b"",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Tus-Resumable": "1.0.0",
                "Upload-Length": str(total_len),
                "Upload-Metadata": upload_meta,
                "Content-Length": "0",
                "User-Agent": "SpinToKeep-TikTokAgent/3.5",
            },
            method="POST",
        )
        with urllib.request.urlopen(create_req, timeout=45) as c_resp:
            loc_header = c_resp.headers.get("Location") or ""
            c_body = c_resp.read().decode("utf-8", errors="ignore").strip()
            if c_body.startswith("{"):
                asset_obj = json.loads(c_body)

        if loc_header and not asset_obj.get("id"):
            patch_url = loc_header if loc_header.startswith("http") else f"https://uploads.buffer.com{loc_header}"
            chunk_size = 2 * 1024 * 1024
            offset = 0
            while offset < total_len:
                chunk = video_bytes[offset : offset + chunk_size]
                for p_try in range(3):
                    patch_req = urllib.request.Request(
                        patch_url,
                        data=chunk,
                        headers={
                            "Authorization": f"Bearer {api_key}",
                            "Tus-Resumable": "1.0.0",
                            "Content-Type": "application/offset+octet-stream",
                            "Upload-Offset": str(offset),
                            "Content-Length": str(len(chunk)),
                            "User-Agent": "SpinToKeep-TikTokAgent/3.5",
                        },
                        method="PATCH",
                    )
                    try:
                        with urllib.request.urlopen(patch_req, timeout=90) as pr:
                            new_off = pr.headers.get("Upload-Offset")
                            pb = pr.read().decode("utf-8", errors="ignore").strip()
                            if pb.startswith("{"):
                                asset_obj = json.loads(pb)
                            offset = int(new_off) if new_off is not None else (offset + len(chunk))
                            break
                    except urllib.error.HTTPError as he:
                        det = _read_http_error_detail(he)
                        print(f"  [Buffer Tus PATCH] Chunk offset={offset} tentative {p_try + 1}/3 : {det}")
                        if p_try < 2 and he.code in (500, 502, 503, 504, 429):
                            time.sleep(3 * (p_try + 1))
                            continue
                        raise
            if not asset_obj.get("id") and loc_header:
                tail_id = loc_header.rstrip("/").split("/")[-1].split("?")[0]
                if len(tail_id) >= 8:
                    asset_obj["id"] = tail_id
    except Exception as exc_a:
        print(f"  [Buffer Tus] Bascule Stratégie B (single POST) suite à : {_read_http_error_detail(exc_a)}")
        asset_obj = {}

    # --- Strategy B: Fallback Creation-With-Upload (Single POST with binary payload) ---
    if not asset_obj.get("id"):
        for b_try in range(3):
            req_b = urllib.request.Request(
                BUFFER_TUS_UPLOAD_ENDPOINT,
                data=video_bytes,
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Tus-Resumable": "1.0.0",
                    "Content-Type": "application/offset+octet-stream",
                    "Upload-Length": str(total_len),
                    "Upload-Metadata": f"filename {b64_fn},organizationId {b64_org}",
                    "User-Agent": "SpinToKeep-TikTokAgent/3.5",
                },
                method="POST",
            )
            try:
                with urllib.request.urlopen(req_b, timeout=120) as resp_b:
                    loc_b = resp_b.headers.get("Location") or ""
                    raw_b = resp_b.read().decode("utf-8", errors="ignore").strip()
                asset_obj = json.loads(raw_b) if raw_b.startswith("{") else {}
                if not asset_obj.get("id") and loc_b:
                    patch_url = loc_b if loc_b.startswith("http") else f"https://uploads.buffer.com{loc_b}"
                    p_req = urllib.request.Request(
                        patch_url,
                        data=video_bytes,
                        headers={
                            "Authorization": f"Bearer {api_key}",
                            "Tus-Resumable": "1.0.0",
                            "Content-Type": "application/offset+octet-stream",
                            "Upload-Offset": "0",
                            "User-Agent": "SpinToKeep-TikTokAgent/3.5",
                        },
                        method="PATCH",
                    )
                    with urllib.request.urlopen(p_req, timeout=120) as pr_b:
                        pb = pr_b.read().decode("utf-8", errors="ignore").strip()
                        asset_obj = json.loads(pb) if pb.startswith("{") else {}
                if not asset_obj.get("id") and loc_b:
                    tail_id = loc_b.rstrip("/").split("/")[-1].split("?")[0]
                    if len(tail_id) >= 8:
                        asset_obj["id"] = tail_id
                if asset_obj.get("id"):
                    break
            except Exception as exc_b:
                print(f"  [Buffer Tus Stratégie B] Tentative {b_try + 1}/3 : {_read_http_error_detail(exc_b)}")
                if b_try < 2:
                    time.sleep(4 * (b_try + 1))
                else:
                    raise RuntimeError(f"Échec upload vidéo Buffer Tus : {_read_http_error_detail(exc_b)}") from exc_b

    asset_id = str(asset_obj.get("id") or "").strip()
    if not asset_id:
        raise RuntimeError(f"Upload Buffer Tus sans asset_id retourné : {asset_obj}")

    print(f"  [Buffer Tus OK] asset_id={asset_id} ({total_len / (1024*1024):.2f} Mo) — attente transcodage Buffer...")
    time.sleep(6)
    for wait_s in (4, 6, 8):
        try:
            d = buffer_graphql(
                api_key,
                f'query CheckAsset {{ assets(input: {{ ids: ["{asset_id}"] }}) {{ id status }} }}',
                max_retries=1,
            )
            items = d.get("assets") or []
            st = str((items[0] if items else {}).get("status") or "").lower()
            if not st or st == "ready":
                break
            print(f"  [Buffer Transcoder] Statut={st}, attente {wait_s}s...")
            time.sleep(wait_s)
        except Exception:
            time.sleep(3)
            break

    return asset_id


def filter_spintokeep_buffer_channels(channels: list[dict], allowed_services: set[str]) -> list[dict]:
    """
    Filtre strictement les canaux Buffer pour ne cibler QUE SpinToKeep :
      1) Exclut systématiquement Poulpy (`6b33b013ff36e1dda228ec8f` / tout nom contenant `poulpy` ou `EXCLUDED_CHANNEL_IDS`).
      2) Si `SPINTOKEEP_CHANNEL_IDS` est défini, restreint exclusivement à cette liste d'IDs.
      3) Sinon, n'autorise que les canaux officiels SpinToKeep (IDs connus TikTok/LinkedIn, `CHANNEL_ID`,
         ou nom de canal contenant `spintokeep` / `Spin To Keep`), afin qu'aucun autre projet sur le même
         compte Buffer ne reçoive les vidéos SpinToKeep.
    """
    extra_excluded_ids = {
        x.strip()
        for x in os.environ.get("EXCLUDED_CHANNEL_IDS", "").split(",")
        if x.strip()
    }
    blocked_ids = EXCLUDED_BUFFER_CHANNEL_IDS | extra_excluded_ids

    strict_override_ids = {
        x.strip()
        for x in os.environ.get("SPINTOKEEP_CHANNEL_IDS", "").split(",")
        if x.strip()
    } - blocked_ids

    env_channel_ids = {
        x.strip()
        for x in os.environ.get("CHANNEL_ID", "").split(",")
        if x.strip()
    } - blocked_ids

    whitelist_ids = (KNOWN_SPINTOKEEP_CHANNEL_IDS | env_channel_ids) - blocked_ids

    kept: list[dict] = []
    for c in channels or []:
        cid = str(c.get("id") or "").strip()
        srv = str(c.get("service") or "").strip().lower()
        raw_name = str(c.get("displayName") or "").strip()
        compact_name = re.sub(r"[^a-z0-9]", "", raw_name.lower())

        if srv not in allowed_services:
            continue

        # 1. Blocage absolu de Poulpy et des IDs exclus
        if cid in blocked_ids or any(kw in compact_name for kw in EXCLUDED_BUFFER_CHANNEL_KEYWORDS):
            print(f"  [Buffer Filtre] Canal exclu (autre projet) : {raw_name or srv} (id={cid})")
            continue

        # 2. Mode liste stricte si SPINTOKEEP_CHANNEL_IDS est fourni
        if strict_override_ids:
            if cid in strict_override_ids:
                kept.append(c)
            else:
                print(f"  [Buffer Filtre] Canal ignoré (hors SPINTOKEEP_CHANNEL_IDS) : {raw_name or srv} (id={cid})")
            continue

        # 3. Validation d'appartenance à SpinToKeep (ID officiel/secret ou nom "SpinToKeep" / "Spin To Keep")
        is_stk_id = cid in whitelist_ids
        is_stk_name = any(kw in compact_name for kw in ALLOWED_SPINTOKEEP_NAME_KEYWORDS)
        if is_stk_id or is_stk_name:
            kept.append(c)
        else:
            print(f"  [Buffer Filtre] Canal ignoré (non-SpinToKeep) : {raw_name or srv} (id={cid})")

    return kept


def publish_video_via_buffer(
    api_key: str,
    mp4_path: Path,
    script: CommercialSpotScript,
    dry_run: bool,
    active_services: set[str] | None = None,
    target_due_at_iso: str | None = None,
) -> list[dict]:
    org_data = buffer_graphql(api_key, "query GetOrgs { account { organizations { id name } } }")
    orgs = ((org_data.get("account") or {}).get("organizations")) or []
    if not orgs:
        raise RuntimeError("Aucune organisation Buffer trouvée.")
    org_id = orgs[0]["id"]

    ch_data = buffer_graphql(
        api_key,
        f'query GetChannels {{ channels(input: {{ organizationId: "{org_id}", filter: {{ isLocked: false }} }}) {{ id displayName service isQueuePaused }} }}',
    )
    allowed = (
        active_services
        if active_services is not None
        else {s.strip().lower() for s in os.environ.get("BUFFER_SERVICES", "tiktok,linkedin,instagram,youtube").split(",") if s.strip()}
    )
    targets = filter_spintokeep_buffer_channels(ch_data.get("channels") or [], allowed)
    if not targets:
        raise RuntimeError(f"Aucun canal SpinToKeep actif ({allowed}) trouvé dans Buffer.")
    print("  [Buffer Cibles SpinToKeep] " + ", ".join(f"{c.get('service')}:{c.get('displayName')} ({c.get('id')})" for c in targets))

    pref_mode = os.environ.get("BUFFER_POST_MODE", "customScheduled").strip() or "customScheduled"

    linkedin_text = (
        f"{script.cover_headline}\n\n"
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

    shared_asset_id = upload_mp4_to_buffer_tus(api_key, org_id, mp4_path)
    shared_asset_used = False

    results = []
    for ch in targets:
        srv = str(ch.get("service", "")).lower()
        ch_name = ch.get("displayName") or srv
        caption = script.youtube_shorts_title if srv == "youtube" else (linkedin_text if srv == "linkedin" else script.tiktok_caption)

        if not dry_run and shared_asset_used:
            try:
                ch_asset_id = upload_mp4_to_buffer_tus(api_key, org_id, mp4_path)
            except Exception:
                ch_asset_id = shared_asset_id
        else:
            ch_asset_id = shared_asset_id
            shared_asset_used = True

        due_soon_iso = (datetime.now(timezone.utc) + timedelta(minutes=3)).strftime("%Y-%m-%dT%H:%M:%S.000Z")

        if dry_run:
            attempt_specs = [
                ("draft_with_thumb", {"mode": "addToQueue", "saveToDraft": True, "with_thumb": True, "sched": "automatic"}),
                ("draft_bare_video", {"mode": "addToQueue", "saveToDraft": True, "with_thumb": False, "sched": "automatic"}),
            ]
        elif pref_mode == "shareNow" or (not target_due_at_iso and ch.get("isQueuePaused")):
            attempt_specs = [
                ("shareNow", {"mode": "shareNow", "with_thumb": True, "sched": "automatic"}),
                ("shareNow_no_thumb", {"mode": "shareNow", "with_thumb": False, "sched": "automatic"}),
                ("customScheduled_+3min", {"mode": "customScheduled", "dueAt": due_soon_iso, "with_thumb": True, "sched": "automatic"}),
                ("customScheduled_+3min_no_thumb", {"mode": "customScheduled", "dueAt": due_soon_iso, "with_thumb": False, "sched": "automatic"}),
                ("addToQueue_fallback", {"mode": "addToQueue", "with_thumb": False, "sched": "automatic"}),
            ]
            if srv == "tiktok":
                attempt_specs.append(("tiktok_notification_fallback", {"mode": "addToQueue", "with_thumb": False, "sched": "notification"}))
            attempt_specs.append(("draft_safety_net", {"mode": "addToQueue", "saveToDraft": True, "with_thumb": False, "sched": "automatic"}))
        elif target_due_at_iso:
            # Exact Day-of-Week Peak Hour via Buffer `customScheduled` (`dueAt` works even when a channel's default queue is paused!)
            attempt_specs = [
                (f"scheduled_{target_due_at_iso}", {"mode": "customScheduled", "dueAt": target_due_at_iso, "with_thumb": True, "sched": "automatic"}),
                (f"scheduled_no_thumb_{target_due_at_iso}", {"mode": "customScheduled", "dueAt": target_due_at_iso, "with_thumb": False, "sched": "automatic"}),
            ]
            if srv == "tiktok":
                attempt_specs.append((f"tiktok_scheduled_notif_{target_due_at_iso}", {"mode": "customScheduled", "dueAt": target_due_at_iso, "with_thumb": False, "sched": "notification"}))
            attempt_specs.extend([
                ("addToQueue_fallback", {"mode": "addToQueue", "with_thumb": True, "sched": "automatic"}),
                ("shareNow_fallback", {"mode": "shareNow", "with_thumb": False, "sched": "automatic"}),
                ("draft_safety_net", {"mode": "addToQueue", "saveToDraft": True, "with_thumb": False, "sched": "automatic"}),
            ])
        else:
            attempt_specs = [
                ("addToQueue", {"mode": "addToQueue", "with_thumb": True, "sched": "automatic"}),
                ("addToQueue_no_thumb", {"mode": "addToQueue", "with_thumb": False, "sched": "automatic"}),
                ("customScheduled_+3min", {"mode": "customScheduled", "dueAt": due_soon_iso, "with_thumb": True, "sched": "automatic"}),
                ("shareNow_fallback", {"mode": "shareNow", "with_thumb": False, "sched": "automatic"}),
                ("draft_safety_net", {"mode": "addToQueue", "saveToDraft": True, "with_thumb": False, "sched": "automatic"}),
            ]

        posted_ok = False
        last_err_msg = ""

        for label_try, spec in attempt_specs:
            video_obj: dict = {"id": ch_asset_id}
            if spec.get("with_thumb"):
                video_obj["metadata"] = {"thumbnailOffset": 500}

            inp: dict = {
                "text": caption,
                "channelId": ch["id"],
                "schedulingType": spec["sched"],
                "mode": spec["mode"],
                "assets": [{"video": video_obj}],
            }
            if spec.get("dueAt"):
                inp["dueAt"] = spec["dueAt"]
            if spec.get("saveToDraft"):
                inp["saveToDraft"] = True

            try:
                resp = buffer_graphql(api_key, mutation, variables={"input": inp}, max_retries=2)
                node = resp.get("createPost") or {}
                if "post" in node and node["post"].get("id"):
                    pid = node["post"]["id"]
                    print(f"  [Buffer -> {srv.upper()}] Succès via `{label_try}` : post_id={pid}")
                    results.append({
                        "service": srv,
                        "channel": ch_name,
                        "mode": label_try,
                        "due_at": spec.get("dueAt") or "immediate/queue",
                        "post_id": pid,
                        "status": "ok",
                    })
                    posted_ok = True
                    break
                last_err_msg = str(node.get("message") or f"Réponse: {node}")
                print(f"  [Buffer -> {srv.upper()}] `{label_try}` refusé ({last_err_msg}), essai suivant...")
            except Exception as exc_post:
                last_err_msg = str(exc_post)
                print(f"  [Buffer -> {srv.upper()}] `{label_try}` erreur ({last_err_msg[:220]}), essai suivant...")
                time.sleep(3)

        if not posted_ok:
            results.append({"service": srv, "channel": ch_name, "error": last_err_msg[:240], "status": "error"})

    return results


# ==============================================================================
# 7. PRECISION 2-VIDEOS/DAY SCHEDULER & ANTI-REPETITION ENGINE (v4.1)
# ==============================================================================
def discover_all_sectors(repo_root: Path, market_cfg: dict) -> list[dict]:
    """
    Combines the 30 curated B2B sectors with any additional `/metiers/<slug>/` pages
    automatically generated by `agent_seo.py` so the video catalog grows as your SEO grows!
    """
    pool = list(PRIORITY_TIKTOK_SECTORS)
    known_slugs = {s["slug"] for s in pool}

    metiers_dir = repo_root / market_cfg["base_path"].strip("/")
    if metiers_dir.is_dir():
        for d in sorted(metiers_dir.iterdir()):
            if not d.is_dir() or d.name in known_slugs or not (d / "index.html").is_file():
                continue
            pretty = d.name.replace("-", " ").strip().capitalize()
            is_pet = any(tok in d.name for tok in ("animal", "chien", "chat", "toilett", "veterin"))
            pool.append({
                "slug": d.name,
                "label": pretty,
                "pixabay_cat": "animals" if is_pet else "",
                "allow_animals": is_pet,
                "sample_win": "-15% OFFERT",
                "scene1_queries": [],
                "scene2_queries": [],
                "theme_tags": [],
            })
            known_slugs.add(d.name)
    return pool


def resolve_today_slot_and_due_time(
    t_state: dict,
    market_code: str,
    force_run: bool,
    dry_run: bool,
    now_utc: datetime | None = None,
) -> dict:
    """
    Resolves which of today's 2 precision slots (`SLOT_1` or `SLOT_2`) to produce, the exact UTC `dueAt`
    timestamp matching that weekday's optimal local hour (`Europe/Paris`), and which channels to target:
      - TikTok (and Reels/Shorts if connected): 2 videos EVERY DAY (14/week) at day-specific peak hours!
      - LinkedIn B2B: 1 video per B2B weekday (`Monday..Friday` on `SLOT_1`) by default so evening/weekend
        posts never dilute LinkedIn B2B reach (override anytime with `LINKEDIN_ALL_SLOTS=true`).
    """
    tz_name = MARKET_TIMEZONES.get(market_code, "Europe/Paris")
    local_tz = ZoneInfo(tz_name)
    now_u = now_utc or datetime.now(timezone.utc)
    now_local = now_u.astimezone(local_tz)
    today_local = now_local.date()
    today_str = today_local.isoformat()
    weekday = today_local.weekday()  # 0=Monday .. 6=Sunday

    configured = {
        s.strip().lower()
        for s in os.environ.get("BUFFER_SERVICES", "tiktok,linkedin,instagram,youtube").split(",")
        if s.strip()
    }
    pref_mode = os.environ.get("BUFFER_POST_MODE", "customScheduled").strip() or "customScheduled"
    cadence_mode = os.environ.get("CADENCE_MODE", "2_per_day").strip().lower() or "2_per_day"
    linkedin_all_slots = os.environ.get("LINKEDIN_ALL_SLOTS", "false").strip().lower() == "true"

    day_slots = OPTIMAL_WEEKLY_SCHEDULE_LOCAL.get(weekday, OPTIMAL_WEEKLY_SCHEDULE_LOCAL[0])
    h1, m1 = map(int, day_slots["SLOT_1"][0].split(":"))
    h2, m2 = map(int, day_slots["SLOT_2"][0].split(":"))
    dt_slot1_local = datetime.combine(today_local, dtime(h1, m1), tzinfo=local_tz)
    dt_slot2_local = datetime.combine(today_local, dtime(h2, m2), tzinfo=local_tz)

    daily_tracker = t_state.get("daily_slots_done") or {}
    done_today: list[str] = list(daily_tracker.get("slots") or []) if daily_tracker.get("date") == today_str else []

    # Legacy 1/day mode support if explicitly requested via env
    if cadence_mode == "1_per_day" and len(done_today) >= 1 and not force_run and not dry_run:
        return {
            "should_run": False,
            "slot_id": "DONE",
            "active_services": set(),
            "due_at_iso": None,
            "schedule_note": f"Spot unique du {today_str} déjà programmé (CADENCE_MODE=1_per_day).",
            "today_str": today_str,
        }

    # Standard 2_per_day quota guard on automated cron runs
    if len(done_today) >= 2 and not force_run and not dry_run:
        return {
            "should_run": False,
            "slot_id": "DONE",
            "active_services": set(),
            "due_at_iso": None,
            "schedule_note": f"Les 2 spots du {today_str} ({', '.join(done_today)}) sont déjà programmés — protection quotas.",
            "today_str": today_str,
        }

    # Decide whether this run fills SLOT_1, SLOT_2, or an extra manual test
    if "SLOT_1" not in done_today:
        # If it's an automated afternoon cron (>= 13:15 local) and SLOT_1 was missed earlier today,
        # target SLOT_2 cleanly so the evening peak goes out on time!
        if not force_run and not dry_run and now_local >= (dt_slot1_local + timedelta(minutes=45)) and now_local.hour >= 13:
            chosen_slot = "SLOT_2"
            target_local_dt = dt_slot2_local
            slot_desc = day_slots["SLOT_2"][1]
        else:
            chosen_slot = "SLOT_1"
            target_local_dt = dt_slot1_local
            slot_desc = day_slots["SLOT_1"][1]
    elif "SLOT_2" not in done_today:
        chosen_slot = "SLOT_2"
        target_local_dt = dt_slot2_local
        slot_desc = day_slots["SLOT_2"][1]
    else:
        chosen_slot = f"EXTRA_{len(done_today) + 1}"
        target_local_dt = now_local + timedelta(minutes=3)
        slot_desc = "Spot supplémentaire forcé manuellement"

    if chosen_slot in done_today and not force_run and not dry_run:
        return {
            "should_run": False,
            "slot_id": chosen_slot,
            "active_services": set(),
            "due_at_iso": None,
            "schedule_note": f"Créneau {chosen_slot} du {today_str} déjà programmé.",
            "today_str": today_str,
        }

    # Compute exact Buffer `dueAt` UTC ISO-8601 string (or None = immediate `shareNow` if `publish_now=true` or target hour already passed!)
    if dry_run:
        due_at_iso = None
        timing_lbl = "Brouillon Buffer (dry_run)"
    elif pref_mode == "shareNow":
        due_at_iso = None
        timing_lbl = "Publication directe immédiate (shareNow)"
    elif target_local_dt > (now_local + timedelta(minutes=4)):
        due_at_utc = target_local_dt.astimezone(timezone.utc)
        due_at_iso = due_at_utc.strftime("%Y-%m-%dT%H:%M:00.000Z")
        timing_lbl = f"Programmé à l'heure optimale {target_local_dt.strftime('%Hh%M')} ({tz_name})"
    else:
        # Target slot hour already passed (e.g. manual catch-up run mid-morning): publish right away!
        due_at_iso = None
        timing_lbl = f"Rattrapage immédiat du créneau {target_local_dt.strftime('%Hh%M')} ({tz_name})"

    # Channel selection: TikTok gets 2/day 7/7; LinkedIn gets 1/weekday (SLOT_1 Mon..Fri) unless overridden or manual shareNow
    active_services = set(configured)
    if "linkedin" in active_services and not linkedin_all_slots and pref_mode != "shareNow" and not dry_run:
        if weekday >= 5 or chosen_slot != "SLOT_1":
            active_services.discard("linkedin")

    if not active_services:
        return {
            "should_run": False,
            "slot_id": chosen_slot,
            "active_services": set(),
            "due_at_iso": None,
            "schedule_note": f"Aucun canal ciblé sur {chosen_slot}.",
            "today_str": today_str,
        }

    ch_summary = "+".join(sorted(s.upper() for s in active_services))
    schedule_note = f"{chosen_slot} • {slot_desc} • {timing_lbl} [{ch_summary}]"
    return {
        "should_run": True,
        "slot_id": chosen_slot,
        "active_services": active_services,
        "due_at_iso": due_at_iso,
        "local_target_hm": target_local_dt.strftime("%Hh%M"),
        "schedule_note": schedule_note,
        "today_str": today_str,
    }


def pick_next_campaign_variation(repo_root: Path, market_code: str, market_cfg: dict, t_state: dict, dry_run: bool = False) -> dict:
    """
    Calibrated for 2 videos/day (~61 videos/month) with zero same-day or same-week repetition:
      1) Least-recently-used profession across all 30+ `/metiers/` pages (15+ days before any profession reappears!).
      2) Discourse axis (among 9) avoiding the last 5 videos globally AND unused on this sector (270+ unique pairs!).
      3) Spoken hook formula (among 5) avoiding the last 3 videos.
      4) Strict alternation of Voice Persona (Slot 1 Female UGC <-> Slot 2 Male Founder), 4 Cover Layouts & 3 Music Moods!
    """
    all_sectors = discover_all_sectors(repo_root, market_cfg)
    raw_hist = list(t_state.get("history") or [])
    history = raw_hist if dry_run else [h for h in raw_hist if not h.get("dry_run")]

    last_seen_sector: dict[str, int] = {}
    used_pairs: set[tuple[str, str]] = set()
    for idx, h in enumerate(history):
        s_slug = str(h.get("sector") or "")
        a_id = str(h.get("angle") or "")
        if s_slug:
            last_seen_sector[s_slug] = idx + 1
        if s_slug and a_id:
            used_pairs.add((s_slug, a_id))

    all_sectors_ranked = sorted(
        enumerate(all_sectors),
        key=lambda pair: (last_seen_sector.get(pair[1]["slug"], 0), pair[0]),
    )
    sector = all_sectors_ranked[0][1]

    # Widen recent_axes window to 5 so across 2.5 days of 2x/day posting, no marketing angle repeats!
    recent_axes = {str(h.get("angle") or "") for h in history[-5:]}
    axis_counts: dict[str, int] = {}
    for h in history:
        aid = str(h.get("angle") or "")
        axis_counts[aid] = axis_counts.get(aid, 0) + 1

    ranked_axes = sorted(
        enumerate(COMMUNICATION_AXES),
        key=lambda pair: (
            1 if pair[1]["id"] in recent_axes else 0,
            1 if (sector["slug"], pair[1]["id"]) in used_pairs else 0,
            axis_counts.get(pair[1]["id"], 0),
            pair[0],
        ),
    )
    angle = ranked_axes[0][1]

    recent_hooks = {str(h.get("hook_style") or "") for h in history[-3:]}
    hook_counts: dict[str, int] = {}
    for h in history:
        hid = str(h.get("hook_style") or "")
        hook_counts[hid] = hook_counts.get(hid, 0) + 1
    ranked_hooks = sorted(
        enumerate(HOOK_STYLES),
        key=lambda pair: (1 if pair[1]["id"] in recent_hooks else 0, hook_counts.get(pair[1]["id"], 0), pair[0]),
    )
    hook_style = ranked_hooks[0][1]

    run_number = int(t_state.get("matrix_cursor", len(raw_hist)))
    personas = VOICE_PERSONAS.get(market_code, VOICE_PERSONAS["FR"])
    persona = personas[run_number % len(personas)]
    mood = MUSIC_MOODS[run_number % len(MUSIC_MOODS)]

    recent_openings = [
        str(h.get("opening_line") or "").strip()
        for h in raw_hist[-6:]
        if h.get("opening_line")
    ]

    return {
        "sector": sector,
        "angle": angle,
        "hook_style": hook_style,
        "persona": persona,
        "mood": mood,
        "recent_openings": recent_openings,
        "pool_size": len(all_sectors),
    }


def main():
    print("=== [SpinToKeep Autonomous Video Agent v4.1 — 2 Videos/Jour Heures Optimales + 30 Métiers + Vector UI] ===")
    repo_root = Path.cwd()
    market_code = os.environ.get("TARGET_MARKET", "FR").strip().upper()
    market_cfg = dict(MARKET_CONFIG.get(market_code, MARKET_CONFIG["FR"]))
    dry_run = os.environ.get("DRY_RUN", "false").strip().lower() == "true"
    force_run = os.environ.get("FORCE_POST", "false").strip().lower() == "true"

    t_state = json.loads(TIKTOK_STATE_FILE.read_text(encoding="utf-8")) if TIKTOK_STATE_FILE.is_file() else {"matrix_cursor": 0, "history": []}

    slot_plan = resolve_today_slot_and_due_time(t_state, market_code, force_run=force_run, dry_run=dry_run)
    if not slot_plan["should_run"]:
        print(f"[SpinToKeep Video Agent v4.1] {slot_plan['schedule_note']} (0 quota Gemini/Pixabay/Buffer consommé).")
        return

    today_str = slot_plan["today_str"]
    active_services = slot_plan["active_services"]
    due_at_iso = slot_plan["due_at_iso"]
    schedule_note = slot_plan["schedule_note"]
    slot_id = slot_plan["slot_id"]

    variation = pick_next_campaign_variation(repo_root, market_code, market_cfg, t_state, dry_run=dry_run)
    sector = variation["sector"]
    angle = variation["angle"]
    hook_style = variation["hook_style"]
    persona = variation["persona"]
    mood = variation["mood"]

    market_cfg["gemini_voice"] = persona["gemini_voice"]
    market_cfg["edge_voices"] = persona["edge_voices"]

    avoid_block = ""
    if variation["recent_openings"]:
        joined_op = "\n".join(f"  - {op}" for op in variation["recent_openings"])
        avoid_block = f"\nINTERDICTION STRICTE de réutiliser la même première phrase ou tournure que ces vidéos récentes :\n{joined_op}\n"

    print(
        f"[SpinToKeep v4.1] {schedule_note} | Métier={sector['label']} (1/{variation['pool_size']}) | "
        f"Axe={angle['id']} | Hook={hook_style['id']} | Voix={persona['id']} | Musique={mood['id']}"
    )

    spoken_place = SPOKEN_PLACE_BY_SLUG.get(sector["slug"], f"dans votre {sector['label'].split('&')[0].strip().lower()}")

    prompt = f"""Tu es un entrepreneur français pragmatique qui crée des vidéos TikTok courtes, sincères et ultra-naturelles pour Spin To Keep (https://www.spintokeep.com), l'outil de roue cadeaux par QR code qui aide les commerçants de proximité à obtenir plus d'avis Google et à faire revenir leurs clients (7 jours d'essai gratuit sans carte bancaire).

Langue obligatoire : {market_cfg['lang_name']}
Métier du jour : {sector['label']} (lieu naturel à citer : « {spoken_place} », exemple de lot concret : {sector['sample_win']})
Angle business du jour : {angle['name']} — {angle['directive']}
Manière d'entrer dans le sujet : {hook_style['instruction']}{avoid_block}
RÈGLES D'OR POUR UN PARLÉ 100 % HUMAIN ET NATUREL (ZÉRO STYLE PUB IA) :
1) `spoken_full_script` (36 à 45 mots MAXIMUM, en 3 vraies phrases complètes et fluides avec Sujet + Verbe, en vouvoyant le commerçant avec « vous ») :
   - Parlez comme dans une vraie discussion entre commerçants, avec des mots simples de tous les jours.
   - Suivez naturellement le fil de la vidéo :
     * Phrase 1 : partez d'une réalité toute simple vécue « {spoken_place} » (par exemple : vos clients repartent contents mais oublient presque toujours de laisser un avis Google, ou demander un avis en caisse est souvent délicat).
     * Phrase 2 : expliquez simplement qu'avec ce QR code, le client tourne la roue sur son téléphone en quinze secondes, laisse son avis cinq étoiles et gagne un petit cadeau pour sa prochaine visite.
     * Phrase 3 : concluez sobrement en invitant à essayer gratuitement pendant sept jours « sur le site Spin To Keep » (n'écrivez JAMAIS « point com » dans le texte parlé pour que la voix reste nette ; le site `spintokeep.com` est affiché en grand à l'écran).
   - EXPRESSIONS STRICTEMENT BANNIES (sonnent fausses ou robotiques) : « les yeux écarquillés », « bouche bée », « magie », « tourbillon », « pluie d'avis », « zéro marge perdue », « fidélité garantie », « cadeau futur », « garder vos fidèles », « en salon », « propulsez », « explosez », ainsi que les phrases hachées sans verbe (« Un scan QR, son avis déposé... »).
   - Écrivez les nombres en toutes lettres (« cinq étoiles », « quinze secondes », « sept jours », « moins dix pour cent »).
   - Exemples du ton exact attendu (ne pas copier mot à mot, créer une variante naturelle pour « {spoken_place} » et l'angle du jour) :
     * Exemple A : « Quand un client sort ravi de votre salon de coiffure, il pense rarement à laisser un avis sur Google. Avec ce QR code au comptoir, il tourne la roue en quinze secondes, met cinq étoiles et gagne un soin pour sa prochaine coupe. Vous pouvez essayer gratuitement sept jours sur le site Spin To Keep. »
     * Exemple B : « Dans votre restaurant, réclamer un avis Google au moment de l'addition, ce n'est jamais très naturel. En posant simplement ce QR code sur la table, vos clients jouent sur leur téléphone, laissent leur avis et gagnent le café pour leur prochain repas. Testez-le gratuitement sept jours sur le site Spin To Keep. »
2) `cover_headline` (titre de la miniature du feed, 4 à 7 mots) et `shot1_pop_caption` à `shot4_pop_caption` (3 à 5 mots) :
   - Français naturel de tous les jours en MAJUSCULES AVEC ACCENTS (É, È, À), SANS aucun symbole `★` ni emoji (écrire « 5 ÉTOILES » en lettres si besoin).
   - Exemples naturels : « PLUS D'AVIS GOOGLE AU SALON », « ILS JOUENT EN 15 SECONDES », « UN SIMPLE SCAN AU COMPTOIR », « AVIS GOOGLE 5 ÉTOILES DIRECT », « ILS REVIENNENT POUR LEUR CADEAU ».
3) `wheel_slices` : exactement 6 lots courts réalistes (<= 12 caractères, AVEC accents français, sans emoji ni ★, ex: « CAFÉ OFFERT », « SOIN AU BAC », « -10% REMISE », « REJOUEZ ») adaptés à « {spoken_place} », et `winning_slice_index` sur le meilleur lot gagnant.
4) `google_review_snippet` : vrai avis client simple et crédible (13 à 18 mots, sans emoji ni ★) pour « {spoken_place} ».
5) `pixabay_queries_scene1`, `pixabay_queries_scene2` & `theme_keywords_en` : requêtes anglaises de 1 à 2 noms concrets sans adjectif montrant visuellement ce métier sur Pixabay."""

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
        vid_meta = render_5shot_commercial_mp4(
            repo_root, script, sector, market_cfg, t_state, OUTPUT_MP4_PATH, mood_cfg=mood, market_code=market_code
        )

    buffer_key = (os.environ.get("BUFFER_API_KEY") or "").strip() or DEFAULT_BUFFER_API_KEY
    pub_res = (
        publish_video_via_buffer(
            buffer_key,
            OUTPUT_MP4_PATH,
            script,
            dry_run=dry_run,
            active_services=active_services,
            target_due_at_iso=due_at_iso,
        )
        if buffer_key
        else []
    )

    any_ok = any(r.get("status") == "ok" for r in pub_res) or not buffer_key
    if not dry_run and any_ok:
        t_state["last_run_date"] = today_str
        if not t_state.get("first_live_date"):
            t_state["first_live_date"] = today_str
        prev_tracker = t_state.get("daily_slots_done") or {}
        slots_list = list(prev_tracker.get("slots") or []) if prev_tracker.get("date") == today_str else []
        if slot_id not in slots_list:
            slots_list.append(slot_id)
        t_state["daily_slots_done"] = {"date": today_str, "slots": slots_list}

    first_sentence = re.split(r"[.!?]", script.spoken_full_script.strip())[0].strip()[:110]
    t_state["matrix_cursor"] = int(t_state.get("matrix_cursor", 0)) + 1
    t_state.setdefault("history", []).append({
        "date": today_str,
        "slot": slot_id,
        "due_at_utc": due_at_iso or "immediate",
        "schedule_phase": schedule_note,
        "sector": sector["slug"],
        "angle": angle["id"],
        "hook_style": hook_style["id"],
        "voice_persona": persona["id"],
        "music_mood": mood["id"],
        "opening_line": first_sentence,
        "broll_mode": vid_meta["broll_mode"],
        "voice_engine": vid_meta["voice_engine"],
        "size_mb": vid_meta["size_mb"],
        "dry_run": dry_run,
        "buffer_results": pub_res,
    })
    t_state["history"] = t_state["history"][-120:]
    atomic_write(TIKTOK_STATE_FILE, json.dumps(t_state, indent=2, ensure_ascii=False))

    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary_path:
        ch_lines = "\n".join(
            f"  - `{r['service'].upper()}` ({r.get('channel')}) [{r.get('mode', r.get('status'))}] : `{r.get('post_id', r.get('error'))}`"
            for r in pub_res
        )
        with open(summary_path, "a", encoding="utf-8") as fp:
            fp.write(
                f"## 🎬 Spot Vidéo Thématique v4.1 (2 Vidéos/Jour) — SpinToKeep\n\n"
                f"- **Créneau & Horaire** : `{schedule_note}`\n"
                f"- **Métier ciblé** : `{sector['label']}` (`1 / {variation['pool_size']}` métiers dans la rotation)\n"
                f"- **Axe & Accroche** : `{angle['id']}` • `{hook_style['id']}`\n"
                f"- **B-Roll Métier** : **{vid_meta['broll_mode']}**\n"
                f"- **Voix & Musique** : `{persona['id']}` (**{vid_meta['voice_engine']}**) • `{mood['id']}`\n"
                f"- **Fichier MP4** : `1080x1920` • `{vid_meta['duration_sec']}s` • `{vid_meta['size_mb']} Mo`\n"
                f"- **Diffusion Buffer ({'Brouillon' if dry_run else 'Auto'})** :\n{ch_lines}\n"
            )


if __name__ == "__main__":
    main()

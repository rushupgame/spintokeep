import os
import re
import sys
import time
import json
import html
import shutil
import random
import subprocess
import urllib.parse
import urllib.request
import unicodedata
import email.utils
import xml.etree.ElementTree as ET
from pathlib import Path
from datetime import date, datetime, timezone
from pydantic import BaseModel, Field
from google import genai
from google.genai import types

MODEL_CANDIDATES = [
    "gemini-3.5-flash-lite",
    "gemini-3.5-flash",
    "gemini-2.5-flash",
]

BASE_URL = "https://www.spintokeep.com"
HOST = "www.spintokeep.com"
DEFAULT_OG_IMAGE = f"{BASE_URL}/og-image-fr.png"
WEBSUB_HUB = "https://pubsubhubbub.appspot.com/"

STATE_FILE = Path("generated_state.json")
SITEMAP_FILE = Path("sitemap.xml")
LLMS_FILE = Path("llms.txt")
LLMS_FULL_FILE = Path("llms-full.txt")
SMART_404_FILE = Path("404.html")
INDEXNOW_KEY = "spintokeep2026indexnowkey"
INDEXNOW_KEY_FILE = Path(f"{INDEXNOW_KEY}.txt")
TMP_INDEXNOW_QUEUE = Path("/tmp/spintokeep_indexnow_urls.json")
TMP_CHECKPOINT = Path("/tmp/spintokeep_cluster_checkpoint.json")

# Dossiers de langues et dossiers système protégés à la racine
PROTECTED_LANG_DIRS = {
    "ar", "bn", "de", "en", "es", "fr", "hi", "it", "ja", "ko",
    "nl", "pl", "pt", "pt-br", "ru", "tr", "uk", "vi", "zh",
}
PROTECTED_SYSTEM_DIRS = {
    "metiers", "blog", "test", "tests", "assets", "static", "images",
    "img", "css", "js", "fonts", "media", "legal", "app", "api",
    "admin", "dashboard", "configurateur", "scripts",
}
SITEMAP_EXCLUDED_ROOT_FILES = {
    "seo_template.html",
    "blog_template.html",
    "404.html",
    "benchmark.html",
    "flipper.html",
}
SITEMAP_EXCLUDED_DIRS = {"test", "tests", "tmp", "node_modules", "scripts"}

_GENAI_CLIENT = None


def get_client() -> genai.Client:
    global _GENAI_CLIENT
    if _GENAI_CLIENT is None:
        api_key = os.environ.get("GEMINI_API_KEY", "").strip()
        if not api_key:
            raise RuntimeError("GEMINI_API_KEY manquante dans l'environnement.")
        _GENAI_CLIENT = genai.Client(api_key=api_key)
    return _GENAI_CLIENT


# Liste complète des métiers triés par potentiel de conversion SaaS B2B
NICHES_FR = [
    "Boulangerie", "Restaurant", "Coiffeur", "Barbier", "Pizzeria a emporter",
    "Institut de beaute", "Bar a ongles", "Kebab et restauration rapide",
    "Salle de sport", "Garage automobile", "Fleuriste", "Boutique de Bubble Tea",
    "Salon de tatouage et piercing", "Centre d epilation laser", "Caviste",
    "Magasin de CBD", "Boutique de cigarette electronique", "Opticien",
    "Hotel et chambre d hotes", "Bijouterie", "Agence immobiliere", "Toiletteur canin",
    "Station de lavage auto", "Specialiste pneu", "Centre pare-brise",
    "Reparation de smartphone", "Escape game", "Bowling", "Laser game", "Trampoline park",
    "Fromagerie", "Boucherie Charcuterie", "Chocolatier", "Primeur", "Epicerie fine",
    "Cave a bieres", "Spa et Thalasso", "Studio de yoga et pilates", "Karting indoor",
    "Camping", "Auto ecole", "Animalerie", "Laverie automatique", "Cordonnier et cle minute",
    "Cuisiniste", "Pisciniste", "Magasin de meubles", "Paysagiste",
    "Installateur de climatisation", "Constructeur de maisons", "Concessionnaire moto",
    "Centre de controle technique", "Centre de cryotherapie", "Pharmacie",
    "Centre dentaire", "Osteopathe", "Kinesitherapeute", "Clinique veterinaire",
    "Laboratoire d analyses", "Centre d imagerie medicale",
]

PRETTY_FR_LABELS = {
    "boulangerie": "Boulangerie",
    "restaurant": "Restaurant",
    "coiffeur": "Coiffeur",
    "barbier": "Barbier",
    "pizzeria-a-emporter": "Pizzeria à emporter",
    "institut-de-beaute": "Institut de beauté",
    "bar-a-ongles": "Bar à ongles",
    "kebab-et-restauration-rapide": "Kebab et restauration rapide",
    "salle-de-sport": "Salle de sport",
    "garage-automobile": "Garage automobile",
    "fleuriste": "Fleuriste",
    "boutique-de-bubble-tea": "Boutique de Bubble Tea",
    "salon-de-tatouage-et-piercing": "Salon de tatouage et piercing",
    "centre-d-epilation-laser": "Centre d'épilation laser",
    "caviste": "Caviste",
    "magasin-de-cbd": "Magasin de CBD",
    "boutique-de-cigarette-electronique": "Boutique de cigarette électronique",
    "opticien": "Opticien",
    "hotel-et-chambre-d-hotes": "Hôtel et chambre d'hôtes",
    "bijouterie": "Bijouterie",
    "agence-immobiliere": "Agence immobilière",
    "toiletteur-canin": "Toiletteur canin",
    "station-de-lavage-auto": "Station de lavage auto",
    "specialiste-pneu": "Spécialiste pneu",
    "centre-pare-brise": "Centre pare-brise",
    "reparation-de-smartphone": "Réparation de smartphone",
    "escape-game": "Escape game",
    "bowling": "Bowling",
    "laser-game": "Laser game",
    "trampoline-park": "Trampoline park",
    "fromagerie": "Fromagerie",
    "boucherie-charcuterie": "Boucherie - Charcuterie",
    "chocolatier": "Chocolatier",
    "primeur": "Primeur",
    "epicerie-fine": "Épicerie fine",
    "cave-a-bieres": "Cave à bières",
    "spa-et-thalasso": "Spa et Thalasso",
    "studio-de-yoga-et-pilates": "Studio de yoga et pilates",
    "karting-indoor": "Karting indoor",
    "camping": "Camping",
    "auto-ecole": "Auto-école",
    "animalerie": "Animalerie",
    "laverie-automatique": "Laverie automatique",
    "cordonnier-et-cle-minute": "Cordonnier et clé minute",
    "cuisiniste": "Cuisiniste",
    "pisciniste": "Pisciniste",
    "magasin-de-meubles": "Magasin de meubles",
    "paysagiste": "Paysagiste",
    "installateur-de-climatisation": "Installateur de climatisation",
    "constructeur-de-maisons": "Constructeur de maisons",
    "concessionnaire-moto": "Concessionnaire moto",
    "centre-de-controle-technique": "Centre de contrôle technique",
    "centre-de-cryotherapie": "Centre de cryothérapie",
    "pharmacie": "Pharmacie",
    "centre-dentaire": "Centre dentaire",
    "osteopathe": "Ostéopathe",
    "kinesitherapeute": "Kinésithérapeute",
    "clinique-veterinaire": "Clinique vétérinaire",
    "laboratoire-d-analyses": "Laboratoire d'analyses",
    "centre-d-imagerie-medicale": "Centre d'imagerie médicale",
}

BLOG_ANGLES = [
    "7 idées de lots à moins de 1 € de coût matière et haute valeur perçue pour faire revenir le client sous 30 jours",
    "Où placer le QR code en point de vente (comptoir, miroir, table, sac à emporter, vitrine) pour maximiser le taux de scan",
    "Méthode et modèles de réponses aux avis Google (5 étoiles et avis négatifs) pour grimper dans le Pack Local Google Maps",
    "Constituer et relancer un fichier client CRM (Email, SMS, WhatsApp) conforme RGPD/LGPD pour remplir les heures creuses",
    "Plaque NFC / QR code statique vs Jeu concours QR code gamifié : comparatif chiffré pour obtenir plus d'avis Google",
    "Roue de la fortune, Ticket à gratter, Bandit manchot ou Plinko : quelle mécanique choisir selon votre clientèle",
    "Calendrier annuel d'animations commerciales saisonnières en boutique avec un jeu concours sans obligation d'achat",
    "Former son équipe en 5 minutes : les phrases naturelles en caisse qui déclenchent le scan sans paraître insistant",
    "Pourquoi un jeu instantané par QR code remplace avantageusement l'ancienne carte de fidélité papier à tampons",
    "Augmenter le panier moyen et la fréquence de visite sans brader ses prix grâce aux probabilités maîtrisées à 100 %",
    "Règlement légal, RGPD/LGPD et règles officielles Google Business Profile : animer un jeu concours boutique en toute conformité",
    "Transformer les clients de passage (touristes, livraison, heures de pointe) en abonnés Instagram/TikTok et clients directs",
]

PRODUCT_FACTS = """
FAITS PRODUIT SPIN TO KEEP OBLIGATOIRES (ZÉRO INVENTION HORS DE CETTE LISTE) :
- STYLE LINGUISTIQUE STRICT : Rédige dans une langue commerciale naturelle, fluide et irréprochable. INTERDICTION ABSOLUE d'inventer des mots, de faire des calembours/jeux de mots ou de découper un mot en syllabes avec des tirets (ex. interdit : "BO-UN-GLEZ"). Utilise des verbes réels et professionnels (ex. : Boostez, Développez, Multipliez, Fidélisez).
- 7 mécaniques de jeux interactifs incluses : Roue de la fortune, Bandit manchot digital, Ticket à gratter, Coffres mystères, Plinko, Bonneteau (gobelets) et Tirage au sort (loterie à date fixe avec suppléants).
- Mise en place en 1 minute dans le navigateur (aucune application à télécharger ni tablette dédiée coûteuse) : import du logo, couleurs sur mesure, probabilités réglables totalisant 100 %, aperçu direct.
- Kit terrain généré automatiquement : QR code haute définition, affiches prêtes à imprimer en PDF et PowerPoint (formats A4, A5, A6 et paysage) + règlement officiel du jeu en PDF prêt à compléter.
- 1 lien d'objectif par jeu (modifiable à tout moment) : fiche Google Business Profile (Google Maps), Instagram, TikTok, Facebook, TripAdvisor ou site web. Ne pas inventer de système de "chances supplémentaires en cumulant plusieurs réseaux sur un même lancer" : c'est 1 participation fluide par client.
- Conformité Google & Loi : jeu gratuit sans obligation d'achat ; laisser un avis Google reste facultatif et non filtré selon la note (pas de review gating).
- CRM & Tableau de bord : collecte prénom/nom, e-mail, téléphone (+ champs personnalisés) avec case de consentement opt-in explicite, contrôle anti-fraude des gains en caisse, statistiques de scans/clics et export CSV en 1 clic.
- Tarif unique transparent : 7 jours d'essai gratuit (0 € à l'inscription), puis 9,90 € TTC/mois sans engagement, résiliable en 1 clic.
"""

MARKETS = {
    "fr": {
        "html_lang": "fr",
        "hreflang": "fr",
        "og_locale": "fr_FR",
        "short_label": "FR",
        "home_url": f"{BASE_URL}/",
        "cta_base": f"{BASE_URL}/",
        "landing_base_dir": Path("metiers"),
        "landing_url_prefix": f"{BASE_URL}/metiers",
        "sectors_index_dir": Path("metiers"),
        "sectors_index_url": f"{BASE_URL}/metiers/",
        "sectors_hub_desc": "Découvrez nos solutions de jeux concours par QR code (roue de la fortune, grattage, bandit manchot) adaptées à chaque commerce pour booster vos avis Google Maps et votre fichier client CRM.",
        "blog_dir": Path("blog"),
        "blog_url_prefix": f"{BASE_URL}/blog",
        "blog_hub_title": "Blog Spin To Keep — Guides SEO Local, Avis Google & Fidélisation",
        "blog_hub_desc": "Guides pratiques et stratégies terrain pour commerçants : récolter plus d'avis Google Maps, choisir des lots rentables et fidéliser vos clients en boutique par QR code.",
        "feed_title": "Blog Spin To Keep — SEO Local, Avis Google & Fidélisation",
        "games_pills": ["🎡 Roue de la fortune", "🎰 Bandit manchot", "🎫 Ticket à gratter", "🎁 Coffres mystères", "⚪ Plinko", "🥤 Bonneteau", "🎟️ Tirage au sort"],
        "steps": [
            ("Personnalisez votre jeu (30 sec)", "Importez votre logo, choisissez parmi les 7 formats de jeux et calibrez vos lots selon vos marges à 100 %."),
            ("Imprimez l'affiche QR code (15 sec)", "Téléchargez votre chevalet PDF ou PowerPoint (A4, A5, A6) généré automatiquement avec règlement inclus."),
            ("Récoltez avis & contacts CRM", "Vos clients scannent en caisse sans application : suivez vos scans, validez les lots et exportez votre fichier CSV."),
        ],
        "persona": (
            "Tu es expert en SEO local, GEO (optimisation pour moteurs IA), UX retail et fidélisation point de vente en France. "
            "Rédige un contenu ultra-précis, concret, chiffré et adapté aux marges réelles du métier (zéro blabla générique, zéro jeu de mots inventé). "
            "Intègre naturellement le champ lexical recherché sur Google : avis Google Maps, Pack Local, roue de la fortune QR code, jeu concours en boutique, fidélisation client, panier moyen, heures creuses, fichier client SMS/email RGPD. "
            "Pour les professions de santé réglementées (dentiste, kiné, ostéo, pharmacie, labo, imagerie, vétérinaire), "
            "respecte strictement la déontologie : aucun rabais commercial sur un acte médical, parle d'animation salle d'attente, d'enquête satisfaction et d'attention bien-être neutre. "
            + PRODUCT_FACTS
        ),
        "ui": {
            "skip_content": "Aller au contenu principal",
            "home": "Accueil",
            "sectors": "Tous les métiers",
            "try_free": "Essayer 7j gratuits",
            "cta_main": "Créer mon jeu personnalisé en 1 minute",
            "trial_badge": "⭐ 7 jours d'essai gratuit • Puis 9,90 € TTC/mois sans engagement",
            "social_proof": "Adopté par +500 commerces • Prêt en 1 minute sans application",
            "prize_title": "🎁 Roue démo interactive",
            "prize_sub": "Lancez la roue pour tester des lots calibrés sur votre marge :",
            "sim_btn": "Lancer la roue démo",
            "sim_win_cta": "Activer cette roue dans mon établissement (Essai 7j gratuit)",
            "games_strip_label": "7 mécaniques interactives incluses dans Spin To Keep :",
            "enbref_title": "En bref : le dispositif QR code gamifié pour votre activité",
            "steps_title": "Déployé en 60 secondes au comptoir",
            "comp_caption": "Comparatif terrain des solutions de collecte d'avis et de fidélisation en point de vente",
            "comp_headers": ("Critère terrain", "Flyer / demande orale", "Plaque QR / NFC statique", "QR Gamifié Spin To Keep"),
            "prize_matrix_headers": ("Lot / attention conseillée", "Coût réel commerçant", "Probabilité idéale", "Impact retour client"),
            "roi_title": "Estimez l'impact mensuel dans votre établissement",
            "roi_slider": "Flux moyen de clients dans votre point de vente :",
            "day": "jour",
            "roi_reviews": "Avis Google estimés / mois",
            "roi_contacts": "Contacts CRM opt-in / mois",
            "roi_return": "Clients fidélisés de retour / mois",
            "roi_note": "*Simulation indicative variable selon l'emplacement de l'affiche QR code et la mention orale en caisse.",
            "placement": "Emplacement stratégique du QR code :",
            "script": "Phrase d'accroche équipe :",
            "copy_btn": "Copier la phrase",
            "copied_msg": "Phrase copiée !",
            "faq": "Questions fréquentes",
            "related": "Guides pratiques & activités proches",
            "takeaways": "À retenir en 30 secondes",
            "toc": "Sommaire du guide",
            "mid_cta_text": "Testez votre roue ou ticket à gratter personnalisé en conditions réelles (0 € aujourd'hui).",
            "pro_tip": "Conseil terrain :",
            "read_time": "min de lecture",
            "search_placeholder": "Rechercher un métier ou un guide pratique...",
        },
    },
    "pt": {
        "html_lang": "pt-BR",
        "hreflang": "pt-BR",
        "og_locale": "pt_BR",
        "short_label": "PT-BR",
        "home_url": f"{BASE_URL}/pt/",
        "cta_base": f"{BASE_URL}/pt/",
        "landing_base_dir": Path("pt/segmentos"),
        "landing_url_prefix": f"{BASE_URL}/pt/segmentos",
        "sectors_index_dir": Path("pt/segmentos"),
        "sectors_index_url": f"{BASE_URL}/pt/segmentos/",
        "sectors_hub_desc": "Soluções de roleta premiada, raspadinha digital e sorteio por QR Code no balcão para aumentar avaliações no Google Maps e criar Lista VIP de WhatsApp com LGPD.",
        "blog_dir": Path("pt/blog"),
        "blog_url_prefix": f"{BASE_URL}/pt/blog",
        "blog_hub_title": "Blog Spin To Keep Brasil — Avaliações Google, WhatsApp CRM & Fidelização",
        "blog_hub_desc": "Guias práticos para negócios locais no Brasil: como conseguir mais avaliações no Google Perfil da Empresa, ideias de prêmios lucrativos e fidelização por QR Code.",
        "feed_title": "Blog Spin To Keep Brasil — Avaliações Google, WhatsApp CRM & Fidelização",
        "games_pills": ["🎡 Roleta premiada", "🎰 Caça-níquel digital", "🎫 Raspadinha", "🎁 Baús surpresa", "⚪ Plinko", "🥤 Jogo dos copos", "🎟️ Sorteio"],
        "steps": [
            ("Personalize seu jogo (30 seg)", "Envie sua logo, escolha entre os 7 formatos de jogo e defina os prêmios e probabilidades somando 100%."),
            ("Imprima o cartaz QR Code (15 seg)", "Baixe o display pronto em PDF ou PowerPoint (A4, A5, A6) com regulamento oficial incluso."),
            ("Gere avaliações e Lista VIP", "O cliente escaneia no balcão sem baixar app: valide prêmios no caixa e exporte os contatos em CSV para WhatsApp."),
        ],
        "persona": (
            "Você é especialista em SEO local, GEO (otimização para motores de IA), UX de varejo e fidelização no Brasil. "
            "Escreva em Português do Brasil autêntico, direto e profissional, sem trocadilhos artificiais ou palavras inventadas (vocabulário local: balcão, caixa, comanda, ticket médio, Lista VIP de WhatsApp, Google Perfil da Empresa / Google Maps, Instagram, LGPD). "
            "Mostre como exportar o CSV para acionar clientes no WhatsApp nos dias fracos e depender menos das taxas altas de apps de delivery quando aplicável. "
            "Se o nicho tiver restrição no Brasil (como CBD ou vape), adapte naturalmente para 'Tabacaria / Loja de Produtos Naturais e Bem-Estar' respeitando as normas locais; "
            "para clínicas médicas e odontológicas, respeite o código de ética profissional (sem descontos promocionais em procedimentos clínicos). "
            "Preço claro: 7 dias grátis, depois € 9,90/mês (aprox. R$ 60/mês no cartão ou PayPal, sem fidelidade). "
            + PRODUCT_FACTS
        ),
        "ui": {
            "skip_content": "Ir para o conteúdo principal",
            "home": "Início",
            "sectors": "Segmentos",
            "try_free": "Testar 7 dias grátis",
            "cta_main": "Criar minha roleta personalizada em 1 minuto",
            "trial_badge": "⭐ 7 dias grátis • Depois € 9,90/mês (~R$ 60) sem fidelidade",
            "social_proof": "Usado por +500 negócios locais • Pronto em 1 min sem aplicativo",
            "prize_title": "🎁 Roleta demo interativa",
            "prize_sub": "Gire para testar prêmios calibrados para sua margem:",
            "sim_btn": "Girar roleta demo agora",
            "sim_win_cta": "Ativar esta roleta na minha loja (7 dias grátis)",
            "games_strip_label": "7 jogos interativos inclusos no Spin To Keep:",
            "enbref_title": "Em resumo: gamificação por QR Code para o seu negócio",
            "steps_title": "Pronto no balcão em 60 segundos",
            "comp_caption": "Comparativo prático entre métodos tradicionais, placa estática e QR Code gamificado",
            "comp_headers": ("Critério na loja", "Panfleto / pedido verbal", "Placa QR / NFC comum", "QR Gamificado Spin To Keep"),
            "prize_matrix_headers": ("Prêmio / mimo sugerido", "Custo real para a loja", "Probabilidade ideal", "Impacto na recompra"),
            "roi_title": "Simule o impacto mensal no seu ponto comercial",
            "roi_slider": "Média de clientes atendidos por dia:",
            "day": "dia",
            "roi_reviews": "Avaliações no Google / mês",
            "roi_contacts": "Contatos WhatsApp & E-mail / mês",
            "roi_return": "Clientes fiéis voltando / mês",
            "roi_note": "*Estimativa indicativa conforme a visibilidade do cartaz QR Code no balcão e o convite da equipe.",
            "placement": "Melhor lugar para o QR Code:",
            "script": "Frase rápida para a equipe:",
            "copy_btn": "Copiar frase",
            "copied_msg": "Frase copiada!",
            "faq": "Perguntas frequentes",
            "related": "Guias práticos e segmentos próximos",
            "takeaways": "Resumo prático em 30 segundos",
            "toc": "Neste guia prático",
            "mid_cta_text": "Crie sua roleta premiada ou raspadinha digital agora mesmo (R$ 0 hoje no teste grátis).",
            "pro_tip": "Dica prática de balcão:",
            "read_time": "min de leitura",
            "search_placeholder": "Buscar segmento ou guia prático...",
        },
    },
    "en": {
        "html_lang": "en",
        "hreflang": "en",
        "og_locale": "en_US",
        "short_label": "EN",
        "home_url": f"{BASE_URL}/en/",
        "cta_base": f"{BASE_URL}/en/",
        "landing_base_dir": Path("en/industries"),
        "landing_url_prefix": f"{BASE_URL}/en/industries",
        "sectors_index_dir": Path("en/industries"),
        "sectors_index_url": f"{BASE_URL}/en/industries/",
        "sectors_hub_desc": "Explore in-store QR code gamification solutions (spin-the-wheel, digital scratch cards, slot machines) tailored by industry to grow Google Maps reviews and opt-in CRM lists.",
        "blog_dir": Path("en/blog"),
        "blog_url_prefix": f"{BASE_URL}/en/blog",
        "blog_hub_title": "Spin To Keep Blog — Local SEO, Google Reviews & Retail Gamification",
        "blog_hub_desc": "Actionable local SEO and customer retention playbooks: earn more Google Business Profile reviews, design high-margin prize wheels, and build first-party CRM lists.",
        "feed_title": "Spin To Keep Blog — Local SEO, Google Reviews & Retail Gamification",
        "games_pills": ["🎡 Spin the Wheel", "🎰 Slot Machine", "🎫 Scratch Card", "🎁 Mystery Chests", "⚪ Plinko", "🥤 Shell Game", "🎟️ Prize Draw"],
        "steps": [
            ("Customize your game (30 sec)", "Upload your logo, pick from 7 interactive game mechanics, and set margin-safe prize odds totaling 100%."),
            ("Print your QR poster (15 sec)", "Download ready-to-print PDF or PowerPoint counter signs (A4, A5, A6) with official rules included."),
            ("Grow reviews & CRM contacts", "Customers scan at checkout with no app download: verify wins at the counter and export opt-in CSV leads."),
        ],
        "persona": (
            "You are a local SEO, GEO (AI search optimization), retail UX, and customer retention specialist writing in sharp, concrete, professional English (no invented words or awkward puns). "
            "Weave natural search intent terms: Google Business Profile reviews, Google Maps Local Pack, QR code spin the wheel, digital scratch card, in-store customer retention, average order value, slow hours, GDPR first-party CRM export. "
            "For healthcare clinics, keep rewards strictly ethical and compliant with medical advertising rules. "
            "Pricing: 7-day free trial ($0 today), then €9.90/month (~$11/mo), cancel anytime in one click. "
            + PRODUCT_FACTS
        ),
        "ui": {
            "skip_content": "Skip to main content",
            "home": "Home",
            "sectors": "Industries",
            "try_free": "Start 7-day free trial",
            "cta_main": "Create my custom QR game in 1 minute",
            "trial_badge": "⭐ 7-day free trial • Then €9.90/mo (~$11), cancel anytime",
            "social_proof": "Trusted by 500+ local businesses • 1-minute no-app setup",
            "prize_title": "🎁 Interactive Demo Wheel",
            "prize_sub": "Spin to test margin-safe rewards for your business:",
            "sim_btn": "Spin the demo wheel",
            "sim_win_cta": "Launch this wheel in my store (7-day free trial)",
            "games_strip_label": "7 interactive QR game mechanics included:",
            "enbref_title": "At a glance: gamified QR code marketing for your business",
            "steps_title": "Live at your counter in 60 seconds",
            "comp_caption": "In-store comparison: traditional flyers vs. static QR/NFC vs. Spin To Keep gamified QR",
            "comp_headers": ("In-store factor", "Paper flyer / verbal ask", "Static QR / NFC stand", "Spin To Keep Gamified QR"),
            "prize_matrix_headers": ("Suggested reward", "Actual store cost", "Recommended odds", "Repeat-visit impact"),
            "roi_title": "Estimate your monthly in-store results",
            "roi_slider": "Average daily customers at your location:",
            "day": "day",
            "roi_reviews": "Estimated Google reviews / mo",
            "roi_contacts": "Opt-in CRM contacts / mo",
            "roi_return": "Repeat customers returning / mo",
            "roi_note": "*Indicative estimate depending on counter QR visibility and staff mention at checkout.",
            "placement": "Ideal QR code placement:",
            "script": "1-sentence staff script:",
            "copy_btn": "Copy script",
            "copied_msg": "Copied!",
            "faq": "Frequently Asked Questions",
            "related": "Practical guides & related industries",
            "takeaways": "30-Second Key Takeaways",
            "toc": "In this guide",
            "mid_cta_text": "Build your custom branded prize wheel or scratch card in 60 seconds (€0 today).",
            "pro_tip": "Field tip:",
            "read_time": "min read",
            "search_placeholder": "Filter industries or practical guides...",
        },
    },
}


# --- Schémas Pydantic ---
class WheelPrize(BaseModel):
    label: str = Field(description="Nom court du lot commençant par 1 émoji suivi d'un texte court (12 à 20 caractères max)")
    weight_percent: int = Field(description="Probabilité entière entre 5 et 60 (la somme des 4 lots doit faire 100)")


class EnBrefItem(BaseModel):
    term: str = Field(description="Étiquette courte (2 à 4 mots, ex: Objectif local, Temps en caisse, Conformité Google, Coût mensuel)")
    definition: str = Field(description="Réponse factuelle directe en 1 phrase précise")


class CompRow(BaseModel):
    criterion: str
    classic_method: str
    plain_qr: str
    spintokeep_qr: str


class PrizeMatrixRow(BaseModel):
    reward_idea: str
    store_cost: str
    recommended_odds: str
    retention_impact: str


class FAQItem(BaseModel):
    question: str
    answer: str


class BlogSection(BaseModel):
    heading_h2: str = Field(description="Sous-titre H2 clair et naturel, sans mot inventé ni jeu de mots")
    paragraph_1: str
    paragraph_2: str


class StandaloneBlogArticle(BaseModel):
    blog_slug: str = Field(description="Slug URL court sans accent avec tirets dans la langue cible (3 à 7 mots)")
    blog_seo_title: str = Field(description="Balise Title SEO accrocheuse entre 48 et 60 caractères")
    blog_seo_desc: str = Field(description="Meta description orientée clic entre 135 et 155 caractères")
    article_h1: str = Field(description="Titre H1 clair, professionnel et naturel incluant le métier (aucun mot inventé ni calembour)")
    article_intro: str
    key_takeaways: list[str] = Field(min_length=3, max_length=4)
    sections: list[BlogSection] = Field(min_length=4, max_length=5)
    prize_table_title: str = Field(description="Titre H2 du tableau comparatif des lots/attentions rentables")
    prize_matrix: list[PrizeMatrixRow] = Field(min_length=4, max_length=4)
    pro_tip_text: str = Field(description="Astuce terrain ultra-concrète en 1 ou 2 phrases")
    blog_faqs: list[FAQItem] = Field(min_length=3, max_length=3)
    cta_box_title: str
    cta_box_text: str
    landing_anchor_text: str


class MarketClusterPackage(StandaloneBlogArticle):
    localized_niche_name: str = Field(description="Nom naturel du métier dans la langue cible")
    landing_slug: str = Field(description="Slug URL court du métier sans accent avec tirets dans la langue cible")
    landing_seo_title: str = Field(description="Balise Title SEO Landing Page entre 48 et 60 caractères")
    landing_seo_desc: str = Field(description="Meta description Landing Page entre 135 et 155 caractères")
    hero_h1: str = Field(
        description=(
            "Titre H1 direct, concis (8 à 12 mots max), naturel et orienté SEO + conversion incluant le nom exact du métier "
            "(ex: 'Boostez les avis Google et la fidélité client de votre boulangerie'). "
            "INTERDICTION STRICTE d'inventer des mots, de découper des syllabes avec des tirets ou de faire des jeux de mots."
        )
    )
    hero_sub: str
    geo_capsule: str = Field(description="Synthèse factuelle autonome de 42 à 56 mots citant Spin To Keep, le métier, l'objectif (avis Google Maps + CRM RGPD/LGPD sans application) et le tarif (essai 7j gratuit puis 9,90 €/mois), optimisée pour être citée par Google AI Overviews, ChatGPT et Perplexity.")
    en_bref_items: list[EnBrefItem] = Field(min_length=4, max_length=4)
    problematique_h2: str
    problematique_p1: str
    problematique_p2: str
    comparison_rows: list[CompRow] = Field(min_length=4, max_length=4)
    benefits_h2: str
    icon_1: str = Field(description="Un seul caractère émoji")
    benefit_1_title: str
    benefit_1_desc: str
    icon_2: str = Field(description="Un seul caractère émoji")
    benefit_2_title: str
    benefit_2_desc: str
    icon_3: str = Field(description="Un seul caractère émoji")
    benefit_3_title: str
    benefit_3_desc: str
    roi_min_clients: int = Field(description="Minimum réaliste de clients/jour pour ce métier précis")
    roi_max_clients: int = Field(description="Maximum réaliste de clients/jour pour ce métier précis")
    roi_default_clients: int = Field(description="Moyenne quotidienne réaliste de clients/jour pour ce métier")
    cas_usage_h2: str
    cas_usage_desc: str
    placement_conseil: str
    script_equipe: str
    prizes: list[WheelPrize] = Field(min_length=4, max_length=4)
    faqs: list[FAQItem] = Field(min_length=4, max_length=4)


def is_lang_dir_name(name: str) -> bool:
    low = name.lower()
    return low in PROTECTED_LANG_DIRS or bool(re.match(r"^[a-z]{2}(-[a-z]{2,4})?$", low))


def is_protected_core_file(path: Path) -> bool:
    """Verrou de protection sur /index.html et les /<lang>/index.html (/es, /pt, /en, /de, etc.)."""
    try:
        rel_parts = path.resolve().relative_to(Path.cwd().resolve()).parts
    except ValueError:
        return False
    if rel_parts == ("index.html",):
        return True
    if len(rel_parts) == 2 and rel_parts[1].lower() == "index.html" and is_lang_dir_name(rel_parts[0]):
        return True
    return False


def atomic_write(path: Path, content: str):
    if is_protected_core_file(path):
        raise RuntimeError(f"Sécurité activée : refus de modifier le fichier principal protégé {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(content, encoding="utf-8")
    tmp.replace(path)


def generate_resilient(prompt: str, system_instruction: str, schema, temperature: float = 0.35):
    client = get_client()
    last_error = None
    for model_name in MODEL_CANDIDATES:
        for attempt in range(1, 5):
            try:
                resp = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        system_instruction=system_instruction,
                        response_mime_type="application/json",
                        response_schema=schema,
                        temperature=temperature,
                    ),
                )
                if resp.parsed is not None:
                    return resp.parsed
                raise ValueError("Réponse JSON structurée vide.")
            except Exception as exc:
                last_error = exc
                err_str = str(exc)
                if "404" in err_str or "NOT_FOUND" in err_str:
                    print(f"  [Modèle {model_name} indisponible (404)] Passage au modèle suivant...")
                    break
                retryable = any(c in err_str for c in ("503", "429", "UNAVAILABLE", "RESOURCE_EXHAUSTED", "overloaded", "500", "502", "504"))
                if retryable and attempt < 4:
                    wait_s = (12 * (2 ** (attempt - 1))) + random.uniform(1.5, 5.0)
                    print(f"  [{model_name} essai {attempt}/4] Pic API ({err_str[:65]}...). Pause {wait_s:.1f}s...")
                    time.sleep(wait_s)
                else:
                    print(f"  [Erreur sur {model_name}] {err_str[:110]}")
                    break
    raise RuntimeError(f"Échec après cascade complète des modèles : {last_error}")


def sanitize_heading(heading: str, lang: str, niche_name: str) -> str:
    clean = re.sub(r"\s+", " ", str(heading)).strip()
    allowed_compounds = {
        "porte-a-porte", "porte-à-porte", "bouche-a-oreille", "bouche-à-oreille",
        "vis-a-vis", "vis-à-vis", "pret-a-porter", "prêt-à-porter",
        "pas-a-pas", "pas-à-pas", "main-d-oeuvre", "face-a-face", "face-à-face",
        "click-and-collect", "spin-the-wheel", "all-in-one", "step-by-step",
        "one-to-one", "day-to-day", "word-of-mouth", "up-to-date", "passo-a-passo",
        "boca-a-boca", "dia-a-dia", "frente-a-frente", "ponto-a-ponto",
    }
    for match in re.finditer(r"\b([A-Za-zÀ-ÿ]{1,3}-[A-Za-zÀ-ÿ]{1,3}-[A-Za-zÀ-ÿ]{2,})\b", clean):
        token = match.group(1)
        if token.lower() not in allowed_compounds:
            fallbacks = {
                "fr": f"Boostez les avis Google et la fidélité client — {niche_name}",
                "pt": f"Aumente suas avaliações no Google e fidelize clientes — {niche_name}",
                "en": f"Grow Your Google Reviews and Customer Retention — {niche_name}",
            }
            return fallbacks.get(lang, fallbacks["en"])
    return clean


def slugify(text: str) -> str:
    norm = unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-z0-9]+", "-", norm.lower()).strip("-")
    if len(slug) > 68:
        slug = slug[:68].rsplit("-", 1)[0]
    return slug or "guide"


def esc(val: str) -> str:
    return html.escape(re.sub(r"\s+", " ", str(val)).strip(), quote=True)


def esc_js(val: str) -> str:
    ascii_s = unicodedata.normalize("NFKD", str(val)).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-zA-Z0-9 _-]", "", ascii_s).strip()[:45]


def clamp_meta_text(text: str, max_chars: int) -> str:
    clean = re.sub(r"\s+", " ", str(text)).strip()
    if len(clean) <= max_chars:
        return clean
    cut = clean[: max_chars - 1].rsplit(" ", 1)[0].rstrip(" ,;:-")
    return (cut or clean[: max_chars - 1]) + "…"


def clean_single_emoji(raw: str, fallback: str = "🎰") -> str:
    s = str(raw).strip()
    if not s:
        return fallback
    token = s.split()[0]
    return token[:2] if token else fallback


def normalize_prizes(prizes: list[WheelPrize]) -> list[dict]:
    weights = [max(5, min(75, int(p.weight_percent or 25))) for p in prizes[:4]]
    total = sum(weights) or 100
    scaled = [max(5, round(w * 100 / total)) for w in weights]
    diff = 100 - sum(scaled)
    scaled[0] = max(5, scaled[0] + diff)
    return [{"label": re.sub(r"\s+", " ", str(p.label)).strip()[:25], "weight": scaled[i]} for i, p in enumerate(prizes[:4])]


def sanitize_roi_bounds(min_c: int, max_c: int, def_c: int) -> tuple[int, int, int, int]:
    lo = max(1, min(200, int(min_c or 10)))
    hi = max(lo + 10, min(1000, int(max_c or 200)))
    df = max(lo, min(hi, int(def_c or ((lo + hi) // 2))))
    span = hi - lo
    step = 1 if span <= 40 else (5 if span <= 250 else 10)
    return lo, hi, step, df


def render_template_vars(template_str: str, mapping: dict[str, str], context_label: str) -> str:
    rendered = re.sub(r"\{\{([A-Z0-9_]+)\}\}", lambda m: mapping.get(m.group(1), m.group(0)), template_str)
    leftovers = re.findall(r"\{\{[A-Z0-9_]+\}\}", rendered)
    if leftovers:
        raise RuntimeError(f"Quality Gate bloqué sur {context_label} — balises non remplacées : {leftovers}")
    return rendered


def estimate_word_count_and_minutes(art: StandaloneBlogArticle) -> tuple[int, int]:
    blob = " ".join(
        [art.article_intro, art.pro_tip_text]
        + art.key_takeaways
        + [f"{s.heading_h2} {s.paragraph_1} {s.paragraph_2}" for s in art.sections]
        + [f"{f.question} {f.answer}" for f in art.blog_faqs]
    )
    words = len(blob.split())
    return words, max(3, round(words / 190))


def iso_to_rfc2822(iso_str: str) -> str:
    try:
        d = date.fromisoformat(str(iso_str)[:10])
        dt = datetime(d.year, d.month, d.day, 6, 0, tzinfo=timezone.utc)
        return email.utils.format_datetime(dt, usegmt=True)
    except Exception:
        return email.utils.formatdate(usegmt=True)


def load_state() -> dict:
    if STATE_FILE.exists():
        st = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        st.setdefault("completed_fr_niches", [])
        st.setdefault("clusters", [])
        st.setdefault("extra_blogs", [])
        st.setdefault("blog_counter", 0)
        return st
    return {"completed_fr_niches": [], "clusters": [], "extra_blogs": [], "blog_counter": 0}


def url_to_local_index(url: str) -> Path:
    rel = url.replace(BASE_URL, "").strip("/")
    return Path(rel) / "index.html" if rel else Path("index.html")


def build_hreflang(urls_by_lang: dict[str, str]) -> str:
    tags = [f'<link rel="alternate" hreflang="{MARKETS[lg]["hreflang"]}" href="{url}">' for lg, url in urls_by_lang.items()]
    tags.append(f'<link rel="alternate" hreflang="x-default" href="{urls_by_lang.get("en", urls_by_lang["fr"])}">')
    return "\n    ".join(tags)


def build_og_locale_alternates(active_lang: str) -> str:
    return "\n    ".join(
        f'<meta property="og:locale:alternate" content="{mkt["og_locale"]}">'
        for lg, mkt in MARKETS.items()
        if lg != active_lang
    )


def build_lang_switcher(urls_by_lang: dict[str, str], active_lang: str) -> str:
    return "".join(
        f'<a href="{urls_by_lang[lg]}"{" class=\"active\" aria-current=\"page\"" if lg == active_lang else ""}>{mkt["short_label"]}</a>'
        for lg, mkt in MARKETS.items()
    )


def build_cta_url(mkt: dict, campaign_slug: str) -> str:
    base = mkt["cta_base"].rstrip("/") + "/"
    return f"{base}?utm_source=seo&utm_medium=organic&utm_campaign={campaign_slug}#configurateur"


def safe_json_ld(data: dict) -> str:
    raw = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    return f'<script type="application/ld+json">{raw}</script>'


def org_schema_node() -> dict:
    return {
        "@type": "Organization",
        "@id": f"{BASE_URL}/#organization",
        "name": "Spin To Keep",
        "url": f"{BASE_URL}/",
        "logo": DEFAULT_OG_IMAGE,
    }


# ============================================================================
# DÉTECTION & REFONTE DES ANCIENS MÉTIERS VERS LE STANDING V5
# ============================================================================
def is_v5_upgraded_landing(index_path: Path) -> bool:
    """Vérifie si une page /metiers/<slug>/index.html possède déjà le gabarit v4/v5 (roue canvas + anneau mesh)."""
    if not index_path.exists():
        return False
    txt = index_path.read_text(encoding="utf-8", errors="ignore")
    return 'id="demo-wheel"' in txt and "<!-- MESH-START -->" in txt


def detect_legacy_metiers(exclude_slugs: set[str] | None = None) -> list[tuple[str, str]]:
    """
    Scanne /metiers/*/index.html et retourne la file ordonnée [(nom_metier_fr, slug_exact_dossier), ...]
    de tous les anciens métiers qui ne sont pas encore au nouveau standing v5.
    """
    metiers_dir = Path("metiers")
    if not metiers_dir.exists():
        return []

    excluded = exclude_slugs or set()
    legacy_slugs_on_disk: set[str] = set()
    for sub in sorted(metiers_dir.iterdir()):
        if not sub.is_dir():
            continue
        slug = sub.name.lower()
        if slug in excluded:
            continue
        idx_file = sub / "index.html"
        if idx_file.exists() and not is_v5_upgraded_landing(idx_file):
            legacy_slugs_on_disk.add(slug)

    ordered_legacy: list[tuple[str, str]] = []
    seen_slugs: set[str] = set()

    # 1) Ordre prioritaire business selon NICHES_FR
    for niche_fr in NICHES_FR:
        s = slugify(niche_fr)
        if s in legacy_slugs_on_disk and s not in seen_slugs:
            ordered_legacy.append((niche_fr, s))
            seen_slugs.add(s)

    # 2) Tout éventuel ancien dossier métier hors liste NICHES_FR pour n'en laisser aucun derrière
    for s in sorted(legacy_slugs_on_disk):
        if s not in seen_slugs:
            label = PRETTY_FR_LABELS.get(s)
            if not label:
                head_txt = (metiers_dir / s / "index.html").read_text(encoding="utf-8", errors="ignore")[:3500]
                m_h1 = re.search(r"<h1[^>]*>(.*?)</h1>", head_txt, flags=re.IGNORECASE | re.DOTALL)
                if m_h1:
                    raw_h1 = re.sub(r"<[^>]+>", "", m_h1.group(1)).strip()
                    label = clamp_meta_text(html.unescape(raw_h1), 48)
                else:
                    label = s.replace("-", " ").capitalize()
            ordered_legacy.append((label, s))
            seen_slugs.add(s)

    return ordered_legacy


# ============================================================================
# MIGRATION & RANGEMENT AUTOMATIQUE DE L'ARBORESCENCE RACINE -> /metiers/<slug>/
# ============================================================================
def rewrite_root_metier_urls(html_text: str, all_slugs: set[str]) -> str:
    if not all_slugs:
        return html_text
    sorted_slugs = sorted(all_slugs, key=len, reverse=True)
    slug_alt = "|".join(re.escape(s) for s in sorted_slugs)
    updated = re.sub(
        rf'https?://(?:www\.)?spintokeep\.com/({slug_alt})(/?)(?=["\'\s<>#?]|$)',
        rf"{BASE_URL}/metiers/\1/",
        html_text,
    )
    updated = re.sub(
        rf'(href=["\'])/({slug_alt})(/?)(?=["\'#?])',
        r"\1/metiers/\2/",
        updated,
    )
    return updated


def migrate_root_niches_to_metiers(state: dict) -> tuple[set[str], list[str]]:
    known_niche_slugs = {slugify(n) for n in NICHES_FR}
    metiers_dir = Path("metiers")
    metiers_dir.mkdir(parents=True, exist_ok=True)

    root_niche_dirs: list[Path] = []
    for entry in sorted(Path(".").iterdir()):
        if not entry.is_dir():
            continue
        name = entry.name
        low = name.lower()
        if name.startswith(".") or low in PROTECTED_SYSTEM_DIRS or is_lang_dir_name(low):
            continue
        idx_file = entry / "index.html"
        if not idx_file.exists():
            continue
        has_subdirs = any(child.is_dir() for child in entry.iterdir())
        if low in known_niche_slugs:
            root_niche_dirs.append(entry)
        elif not has_subdirs:
            sample = idx_file.read_text(encoding="utf-8", errors="ignore")[:8000].lower()
            if "spintokeep" in sample or "spin to keep" in sample:
                root_niche_dirs.append(entry)

    existing_metiers_slugs = {
        d.name.lower() for d in metiers_dir.iterdir() if d.is_dir() and (d / "index.html").exists()
    }
    all_metiers_slugs = known_niche_slugs | existing_metiers_slugs | {d.name.lower() for d in root_niche_dirs}
    migrated_urls: list[str] = []

    for src_dir in root_niche_dirs:
        slug = src_dir.name.lower()
        dest_dir = metiers_dir / slug
        dest_dir.mkdir(parents=True, exist_ok=True)
        src_index = src_dir / "index.html"
        raw_html = src_index.read_text(encoding="utf-8", errors="ignore")

        fixed_html = re.sub(r'(href=["\'])\.\./index\.html(["\'#?])', r"\1/\2", raw_html)
        fixed_html = re.sub(r'((?:href|src|action)=["\'])\.\./', r"\1/", fixed_html)
        fixed_html = rewrite_root_metier_urls(fixed_html, all_metiers_slugs)

        canonical_target = f"{BASE_URL}/metiers/{slug}/"
        if re.search(r'<link[^>]+rel=["\']canonical["\']', fixed_html, flags=re.IGNORECASE):
            fixed_html = re.sub(
                r'(<link[^>]+rel=["\']canonical["\'][^>]+href=["\'])[^"\']+(["\'])',
                rf"\g<1>{canonical_target}\2",
                fixed_html,
                flags=re.IGNORECASE,
            )
        elif "</head>" in fixed_html:
            fixed_html = fixed_html.replace(
                "</head>", f'    <link rel="canonical" href="{canonical_target}">\n</head>', 1
            )

        atomic_write(dest_dir / "index.html", fixed_html)

        for extra in src_dir.iterdir():
            if extra.name != "index.html" and extra.is_file():
                shutil.copy2(extra, dest_dir / extra.name)

        shutil.rmtree(src_dir)
        migrated_urls.append(canonical_target)
        print(f"  [Migration Arbo] /{src_dir.name}/ -> /metiers/{slug}/")

    state_changed = False
    for c in state.get("clusters", []):
        fr_info = c.get("fr")
        if fr_info and "landing_url" in fr_info:
            new_lp = rewrite_root_metier_urls(fr_info["landing_url"], all_metiers_slugs)
            if new_lp != fr_info["landing_url"]:
                fr_info["landing_url"] = new_lp
                state_changed = True
    if state_changed:
        atomic_write(STATE_FILE, json.dumps(state, indent=2, ensure_ascii=False))

    seo_subdirs = [
        Path("metiers"), Path("blog"),
        Path("pt/segmentos"), Path("pt/blog"),
        Path("en/industries"), Path("en/blog"),
    ]
    for sdir in seo_subdirs:
        if not sdir.exists():
            continue
        for html_file in sdir.glob("*/index.html"):
            txt = html_file.read_text(encoding="utf-8", errors="ignore")
            updated_txt = rewrite_root_metier_urls(txt, all_metiers_slugs)
            if updated_txt != txt:
                atomic_write(html_file, updated_txt)

    return all_metiers_slugs, migrated_urls


def update_smart_404_redirector(all_metiers_slugs: set[str]):
    slugs_json = json.dumps(sorted(all_metiers_slugs), ensure_ascii=False)
    html_404 = f"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<meta name="robots" content="noindex, follow">
<title>Redirection / Page introuvable | Spin To Keep</title>
<link rel="icon" href="data:image/svg+xml,<svg xmlns=%22http://www.w3.org/2000/svg%22 viewBox=%220 0 100 100%22><text y=%22.9em%22 font-size=%2290%22>🎰</text></svg>">
<script>
(function() {{
    var METIERS = new Set({slugs_json});
    var cleanPath = window.location.pathname.replace(/^\\/+|\\/+$/g, '').toLowerCase();
    if (cleanPath && METIERS.has(cleanPath)) {{
        window.location.replace('/metiers/' + cleanPath + '/' + window.location.search + window.location.hash);
    }}
}})();
</script>
<link href="https://fonts.googleapis.com/css2?family=Londrina+Solid:wght@900&family=Outfit:wght@500;700;800&display=swap" rel="stylesheet">
<style>
body {{ margin:0; font-family:'Outfit',system-ui,sans-serif; background:#F7F6FC; color:#2B2D2F; display:grid; place-items:center; min-height:100vh; padding:1.5rem; }}
.box {{ max-width:560px; background:#fff; border:4px solid #2B2D2F; border-radius:28px; box-shadow:8px 8px 0 #2B2D2F; padding:2.2rem; text-align:center; }}
h1 {{ font-family:'Londrina Solid',Impact,sans-serif; font-size:2.6rem; text-transform:uppercase; margin:0 0 .8rem; }}
.btns {{ display:flex; flex-wrap:wrap; gap:.8rem; justify-content:center; margin-top:1.4rem; }}
a.btn {{ background:#F8E4A3; color:#2B2D2F; font-weight:800; text-decoration:none; padding:12px 20px; border:2.5px solid #2B2D2F; border-radius:16px; box-shadow:4px 4px 0 #2B2D2F; }}
a.btn.alt {{ background:#E7E1FD; }}
</style>
</head>
<body>
<div class="box">
    <h1>🎰 Page déplacée ou introuvable</h1>
    <p>Retrouvez nos solutions de jeux concours QR code par secteur d'activité ou retournez à l'accueil Spin To Keep.</p>
    <div class="btns">
        <a class="btn" href="/">Accueil Spin To Keep</a>
        <a class="btn alt" href="/metiers/">Tous les métiers</a>
    </div>
</div>
</body>
</html>
"""
    atomic_write(SMART_404_FILE, html_404)


def collect_all_fr_metiers_links(state: dict) -> list[tuple[str, str]]:
    links: list[tuple[str, str]] = []
    seen_urls: set[str] = set()

    metiers_dir = Path("metiers")
    cluster_urls = {c["fr"]["landing_url"] for c in state["clusters"] if "fr" in c}
    if metiers_dir.exists():
        for sub in sorted(metiers_dir.iterdir(), reverse=True):
            if not sub.is_dir() or not (sub / "index.html").exists():
                continue
            slug = sub.name.lower()
            url = f"{BASE_URL}/metiers/{slug}/"
            if url in cluster_urls or url in seen_urls:
                continue
            label = PRETTY_FR_LABELS.get(slug)
            if not label:
                html_head = (sub / "index.html").read_text(encoding="utf-8", errors="ignore")[:4000]
                m_h1 = re.search(r"<h1[^>]*>(.*?)</h1>", html_head, flags=re.IGNORECASE | re.DOTALL)
                if m_h1:
                    raw_t = re.sub(r"<[^>]+>", "", m_h1.group(1)).strip()
                    label = clamp_meta_text(html.unescape(raw_t), 52)
                else:
                    label = slug.replace("-", " ").capitalize()
            links.append((label, url))
            seen_urls.add(url)

    for c in state["clusters"]:
        if "fr" in c and c["fr"]["landing_url"] not in seen_urls:
            links.append((c["fr"]["name"], c["fr"]["landing_url"]))
            seen_urls.add(c["fr"]["landing_url"])

    return links


# ============================================================================
# SITEMAP AUTOMATIQUE COMPLET
# ============================================================================
def get_git_lastmod_map() -> dict[str, str]:
    dates: dict[str, str] = {}
    try:
        res = subprocess.run(
            ["git", "log", "--format=__DATE__%cs", "--name-only"],
            capture_output=True,
            text=True,
            check=False,
            timeout=15,
        )
        current_date = None
        for line in res.stdout.splitlines():
            s = line.strip()
            if not s:
                continue
            if s.startswith("__DATE__"):
                current_date = s.replace("__DATE__", "").strip()
            elif current_date and s not in dates:
                dates[s] = current_date
    except Exception as exc:
        print(f"Info lecture historique Git pour sitemap : {exc}")
    return dates


def rebuild_full_sitemap(modified_urls: set[str]) -> int:
    today_str = date.today().isoformat()
    git_dates = get_git_lastmod_map()

    existing_dates: dict[str, str] = {}
    if SITEMAP_FILE.exists():
        try:
            tree = ET.parse(SITEMAP_FILE)
            for url_el in tree.getroot().iter():
                if url_el.tag.endswith("url"):
                    loc_t, mod_t = None, None
                    for child in url_el:
                        if child.tag.endswith("loc") and child.text:
                            loc_t = child.text.strip()
                        elif child.tag.endswith("lastmod") and child.text:
                            mod_t = child.text.strip()
                    if loc_t and mod_t:
                        existing_dates[loc_t] = mod_t
        except Exception:
            pass

    discovered: dict[str, tuple[int, str]] = {}

    for html_path in sorted(Path(".").rglob("*.html")):
        rel_parts = html_path.parts
        if not rel_parts:
            continue
        if any(p.startswith(".") for p in rel_parts):
            continue
        if rel_parts[0].lower() in SITEMAP_EXCLUDED_DIRS:
            continue
        if len(rel_parts) == 1 and (
            rel_parts[0].lower() in SITEMAP_EXCLUDED_ROOT_FILES or rel_parts[0].lower().startswith("google")
        ):
            continue

        head_chunk = html_path.read_text(encoding="utf-8", errors="ignore")[:7000]
        robots_m = re.search(
            r'<meta[^>]+name=["\']robots["\'][^>]+content=["\']([^"\']+)["\']',
            head_chunk,
            flags=re.IGNORECASE,
        )
        if not robots_m:
            robots_m = re.search(
                r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+name=["\']robots["\']',
                head_chunk,
                flags=re.IGNORECASE,
            )
        if robots_m and "noindex" in robots_m.group(1).lower():
            continue

        rel_posix = html_path.as_posix()
        if rel_parts == ("index.html",):
            url = f"{BASE_URL}/"
            priority_group = 0
        elif rel_parts[-1].lower() == "index.html":
            dir_slug = "/".join(rel_parts[:-1])
            default_u = f"{BASE_URL}/{dir_slug}/"
            url = default_u
            if len(rel_parts) == 2 and is_lang_dir_name(rel_parts[0]):
                priority_group = 1
                can_m = re.search(
                    r'<link[^>]+rel=["\']canonical["\'][^>]+href=["\']([^"\']+)["\']',
                    head_chunk,
                    flags=re.IGNORECASE,
                )
                if can_m:
                    declared = can_m.group(1).strip()
                    if declared.rstrip("/") == f"{BASE_URL}/{dir_slug}":
                        url = declared
            elif dir_slug in ("metiers", "blog", "pt/segmentos", "pt/blog", "en/industries", "en/blog"):
                priority_group = 2
            elif "/blog/" in f"/{dir_slug}/" or dir_slug.startswith("blog/"):
                priority_group = 4
            else:
                priority_group = 3
        else:
            url = f"{BASE_URL}/{rel_posix}"
            priority_group = 5

        if url in modified_urls or url.rstrip("/") + "/" in modified_urls:
            lastmod = today_str
        elif rel_posix in git_dates:
            lastmod = git_dates[rel_posix]
        elif url in existing_dates:
            lastmod = existing_dates[url]
        else:
            lastmod = today_str

        discovered[url] = (priority_group, lastmod)

    ordered_urls = sorted(discovered.items(), key=lambda kv: (kv[1][0], kv[0]))
    rows = "\n".join(f"  <url><loc>{u}</loc><lastmod>{meta[1]}</lastmod></url>" for u, meta in ordered_urls)
    xml = f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{rows}\n</urlset>\n'
    atomic_write(SITEMAP_FILE, xml)
    return len(ordered_urls)


# ============================================================================
# RENDU DES PAGES V5 (LANDING PAGES, BLOGS, HUBS, RSS, LLMS.TXT)
# ============================================================================
def render_blog_file(
    lang: str,
    art: StandaloneBlogArticle,
    niche_name: str,
    landing_url: str,
    blog_urls: dict[str, str],
    today_str: str,
    mesh_links: list[tuple[str, str]],
):
    mkt = MARKETS[lang]
    ui = mkt["ui"]
    blog_tpl = Path("blog_template.html").read_text(encoding="utf-8")
    blog_tpl = blog_tpl.replace('content="noindex, nofollow"', 'content="index, follow, max-image-preview:large, max-snippet:-1, max-video-preview:-1"')

    art.article_h1 = sanitize_heading(art.article_h1, lang, niche_name)
    seo_title = clamp_meta_text(art.blog_seo_title, 64)
    seo_desc = clamp_meta_text(art.blog_seo_desc, 158)
    cta_url = build_cta_url(mkt, f"blog-{art.blog_slug}")

    takeaways_html = "\n".join(f"<li>{esc(t)}</li>" for t in art.key_takeaways)
    toc_items = []
    sec_blocks = []

    mid_cta_html = (
        f'<aside class="mid-cta"><div><strong>🎰 {esc(niche_name)} :</strong> {esc(ui["mid_cta_text"])}</div>'
        f'<div class="mid-cta-links">'
        f'<a href="{landing_url}" style="color:var(--violet);font-weight:800;text-decoration:none;">👉 {esc(art.landing_anchor_text)}</a>'
        f'<a href="{cta_url}" class="mid-cta-btn" onclick="trackCta(\'mid_article\')">{esc(ui["try_free"])} →</a>'
        f"</div></aside>"
    )

    for i, s in enumerate(art.sections, start=1):
        sec_id = f"sec-{i}"
        clean_h2 = sanitize_heading(s.heading_h2, lang, niche_name)
        toc_items.append(f'<li><a href="#{sec_id}">{esc(clean_h2)}</a></li>')
        sec_blocks.append(f'<h2 id="{sec_id}">{esc(clean_h2)}</h2><p>{esc(s.paragraph_1)}</p><p>{esc(s.paragraph_2)}</p>')
        if i == 2:
            sec_blocks.append(mid_cta_html)

    toc_items.append(f'<li><a href="#sec-matrix">{esc(art.prize_table_title)}</a></li>')
    toc_items.append(f'<li><a href="#sec-faq">{esc(ui["faq"])}</a></li>')

    h1_c, h2_c, h3_c, h4_c = ui["prize_matrix_headers"]
    matrix_rows = "\n".join(
        f"<tr><td><strong>{esc(r.reward_idea)}</strong></td><td>{esc(r.store_cost)}</td><td>{esc(r.recommended_odds)}</td><td>{esc(r.retention_impact)}</td></tr>"
        for r in art.prize_matrix
    )
    prize_table_html = (
        f'<table class="prize-matrix"><caption>{esc(art.prize_table_title)}</caption>'
        f'<thead><tr><th scope="col">{esc(h1_c)}</th><th scope="col">{esc(h2_c)}</th>'
        f'<th scope="col">{esc(h3_c)}</th><th scope="col">{esc(h4_c)}</th></tr></thead>'
        f"<tbody>{matrix_rows}</tbody></table>"
    )
    blog_faq_html = "\n".join(
        f'<details class="faq-item"><summary>{esc(f.question)}</summary><p>{esc(f.answer)}</p></details>'
        for f in art.blog_faqs
    )
    mesh_html = "\n".join(f'<a class="related-pill" href="{u}">{esc(lbl)}</a>' for lbl, u in mesh_links)
    word_count, reading_mins = estimate_word_count_and_minutes(art)

    blog_schema = {
        "@context": "https://schema.org",
        "@graph": [
            org_schema_node(),
            {
                "@type": "BreadcrumbList",
                "itemListElement": [
                    {"@type": "ListItem", "position": 1, "name": ui["home"], "item": mkt["home_url"]},
                    {"@type": "ListItem", "position": 2, "name": "Blog", "item": f"{mkt['blog_url_prefix']}/"},
                    {"@type": "ListItem", "position": 3, "name": niche_name, "item": landing_url},
                    {"@type": "ListItem", "position": 4, "name": art.article_h1, "item": blog_urls[lang]},
                ],
            },
            {
                "@type": "BlogPosting",
                "@id": f"{blog_urls[lang]}#article",
                "headline": art.article_h1,
                "description": seo_desc,
                "image": DEFAULT_OG_IMAGE,
                "datePublished": today_str,
                "dateModified": today_str,
                "inLanguage": mkt["html_lang"],
                "wordCount": word_count,
                "articleSection": niche_name,
                "mainEntityOfPage": {"@type": "WebPage", "@id": blog_urls[lang]},
                "author": {"@id": f"{BASE_URL}/#organization"},
                "publisher": {"@id": f"{BASE_URL}/#organization"},
                "isPartOf": {"@type": "WebPage", "@id": landing_url},
                "speakable": {
                    "@type": "SpeakableSpecification",
                    "cssSelector": ["#article-intro", "#article-takeaways"],
                },
            },
            {
                "@type": "FAQPage",
                "mainEntity": [
                    {"@type": "Question", "name": f.question, "acceptedAnswer": {"@type": "Answer", "text": f.answer}}
                    for f in art.blog_faqs
                ],
            },
        ],
    }

    rss_url = f"{mkt['blog_url_prefix']}/feed.xml"
    b_vars = {
        "LANG": mkt["html_lang"],
        "OG_LOCALE": mkt["og_locale"],
        "OG_LOCALE_ALT_TAGS": build_og_locale_alternates(lang),
        "OG_IMAGE_URL": DEFAULT_OG_IMAGE,
        "NICHE_JS": esc_js(niche_name),
        "SEO_TITLE": esc(seo_title),
        "SEO_DESC": esc(seo_desc),
        "CANONICAL_URL": blog_urls[lang],
        "HREFLANG_TAGS": build_hreflang(blog_urls),
        "RSS_LINK_TAG": f'<link rel="alternate" type="application/rss+xml" title="{esc(mkt["feed_title"])}" href="{rss_url}">',
        "LANG_SWITCHER_HTML": build_lang_switcher(blog_urls, lang),
        "JSON_LD_SCHEMA": safe_json_ld(blog_schema),
        "UI_SKIP_CONTENT": esc(ui["skip_content"]),
        "HOME_URL": mkt["home_url"],
        "SECTORS_INDEX_URL": mkt["sectors_index_url"],
        "BLOG_INDEX_URL": f"{mkt['blog_url_prefix']}/",
        "CTA_URL": cta_url,
        "LANDING_URL": landing_url,
        "LANDING_ANCHOR": esc(art.landing_anchor_text),
        "NICHE_NAME": esc(niche_name),
        "PUBLISHED_DATE": today_str,
        "READING_TIME": str(reading_mins),
        "ARTICLE_H1": esc(art.article_h1),
        "ARTICLE_INTRO": esc(art.article_intro),
        "TAKEAWAYS_HTML": takeaways_html,
        "TOC_HTML": "\n".join(toc_items),
        "SECTIONS_HTML": "\n".join(sec_blocks),
        "PRIZE_TABLE_TITLE": esc(art.prize_table_title),
        "PRIZE_TABLE_HTML": prize_table_html,
        "PRO_TIP_TEXT": esc(art.pro_tip_text),
        "BLOG_FAQ_HTML": blog_faq_html,
        "CTA_BOX_TITLE": esc(art.cta_box_title),
        "CTA_BOX_TEXT": esc(art.cta_box_text),
        "RELATED_BLOG_LINKS_HTML": mesh_html,
        "UI_HOME": esc(ui["home"]),
        "UI_SECTORS": esc(ui["sectors"]),
        "UI_TRY_FREE": esc(ui["try_free"]),
        "UI_TAKEAWAYS_TITLE": esc(ui["takeaways"]),
        "UI_TOC_TITLE": esc(ui["toc"]),
        "UI_PRO_TIP_LABEL": esc(ui["pro_tip"]),
        "UI_FAQ": esc(ui["faq"]),
        "UI_RELATED": esc(ui["related"]),
        "UI_READ_TIME": esc(ui["read_time"]),
    }

    b_html = render_template_vars(blog_tpl, b_vars, f"Blog {lang}:{art.blog_slug}")
    atomic_write(mkt["blog_dir"] / art.blog_slug / "index.html", b_html)


def _replace_mesh_block(file_path: Path, pills: list[str]):
    if not file_path.exists():
        return
    content = file_path.read_text(encoding="utf-8")
    if "<!-- MESH-START -->" not in content or "<!-- MESH-END -->" not in content:
        return
    mesh_pattern = re.compile(r"<!-- MESH-START -->.*?<!-- MESH-END -->", re.DOTALL)
    dedup_pills = list(dict.fromkeys(pills))
    new_block = "<!-- MESH-START -->" + "\n".join(dedup_pills) + "<!-- MESH-END -->"
    updated = mesh_pattern.sub(lambda _: new_block, content, count=1)
    if updated != content:
        atomic_write(file_path, updated)


def refresh_mesh_ring(state: dict):
    clusters = state["clusters"]
    n = len(clusters)
    if n < 1:
        return

    extra_by_cluster: dict[int, list[dict]] = {}
    for idx_b, eb in enumerate(state["extra_blogs"]):
        c_idx = eb.get("cluster_index", idx_b % n)
        extra_by_cluster.setdefault(c_idx, []).append(eb)

    for i, c in enumerate(clusters):
        neighbor_indices = []
        for offset in (-2, -1, 1, 2):
            nb = (i + offset) % n
            if nb != i and nb not in neighbor_indices:
                neighbor_indices.append(nb)

        for lang, mkt in MARKETS.items():
            if lang not in c:
                continue
            ui = mkt["ui"]

            lp_pills = [f'<a class="related-pill" href="{c[lang]["blog_url"]}">📘 {esc(c[lang]["blog_title"])}</a>']
            for eb in extra_by_cluster.get(i, [])[-3:]:
                if lang in eb:
                    lp_pills.append(f'<a class="related-pill" href="{eb[lang]["blog_url"]}">📘 {esc(eb[lang]["blog_title"])}</a>')
            for nb in neighbor_indices:
                if lang in clusters[nb]:
                    lp_pills.append(f'<a class="related-pill" href="{clusters[nb][lang]["landing_url"]}">🎰 {esc(clusters[nb][lang]["name"])}</a>')
            lp_pills.append(f'<a class="related-pill" href="{mkt["sectors_index_url"]}">📂 {esc(ui["sectors"])}</a>')
            _replace_mesh_block(url_to_local_index(c[lang]["landing_url"]), lp_pills)

            bl_pills = [f'<a class="related-pill" href="{c[lang]["landing_url"]}">🎰 {esc(c[lang]["name"])}</a>']
            for eb in extra_by_cluster.get(i, [])[-2:]:
                if lang in eb:
                    bl_pills.append(f'<a class="related-pill" href="{eb[lang]["blog_url"]}">📘 {esc(eb[lang]["blog_title"])}</a>')
            for nb in neighbor_indices[:3]:
                if lang in clusters[nb]:
                    bl_pills.append(f'<a class="related-pill" href="{clusters[nb][lang]["blog_url"]}">📘 {esc(clusters[nb][lang]["blog_title"])}</a>')
            _replace_mesh_block(url_to_local_index(c[lang]["blog_url"]), bl_pills)

    total_extra = len(state["extra_blogs"])
    for idx_b, eb in enumerate(state["extra_blogs"]):
        c_idx = eb.get("cluster_index", idx_b % n)
        parent_cluster = clusters[c_idx]
        for lang in MARKETS:
            if lang not in eb or lang not in parent_cluster:
                continue
            eb_pills = [
                f'<a class="related-pill" href="{parent_cluster[lang]["landing_url"]}">🎰 {esc(parent_cluster[lang]["name"])}</a>',
                f'<a class="related-pill" href="{parent_cluster[lang]["blog_url"]}">📘 {esc(parent_cluster[lang]["blog_title"])}</a>',
            ]
            for step in (-1, 1, 2):
                if total_extra > 1:
                    other = state["extra_blogs"][(idx_b + step) % total_extra]
                    if other is not eb and lang in other:
                        eb_pills.append(f'<a class="related-pill" href="{other[lang]["blog_url"]}">📘 {esc(other[lang]["blog_title"])}</a>')
            _replace_mesh_block(url_to_local_index(eb[lang]["blog_url"]), eb_pills)


def update_hub_page(
    folder: Path,
    title: str,
    meta_desc: str,
    canonical_url: str,
    hub_urls_by_lang: dict[str, str],
    lang: str,
    links: list[tuple[str, str]],
):
    mkt = MARKETS[lang]
    ui = mkt["ui"]
    unique_links = list(dict.fromkeys(links))
    ordered_links = list(reversed(unique_links))
    rss_url = f"{mkt['blog_url_prefix']}/feed.xml"

    cards = "\n".join(
        f'<a class="hub-card" href="{u}" data-search="{esc(lbl.lower())}"><span>{esc(lbl)}</span><b aria-hidden="true">→</b></a>'
        for lbl, u in ordered_links
    )
    hub_schema = {
        "@context": "https://schema.org",
        "@graph": [
            org_schema_node(),
            {
                "@type": "CollectionPage",
                "@id": f"{canonical_url}#collection",
                "name": title,
                "description": meta_desc,
                "url": canonical_url,
                "inLanguage": mkt["html_lang"],
                "isPartOf": {"@type": "WebSite", "url": f"{BASE_URL}/", "name": "Spin To Keep"},
                "mainEntity": {
                    "@type": "ItemList",
                    "numberOfItems": len(ordered_links),
                    "itemListElement": [
                        {"@type": "ListItem", "position": pos, "name": lbl, "url": u}
                        for pos, (lbl, u) in enumerate(ordered_links[:100], start=1)
                    ],
                },
            },
        ],
    }

    html_hub = f"""<!DOCTYPE html>
<html lang="{mkt['html_lang']}">
<head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="index, follow, max-image-preview:large">
<title>{esc(clamp_meta_text(title, 62))}</title>
<meta name="description" content="{esc(clamp_meta_text(meta_desc, 158))}">
<link rel="canonical" href="{canonical_url}">
{build_hreflang(hub_urls_by_lang)}
<link rel="alternate" type="application/rss+xml" title="{esc(mkt['feed_title'])}" href="{rss_url}">
<link rel="icon" href="data:image/svg+xml,<svg xmlns=%22http://www.w3.org/2000/svg%22 viewBox=%220 0 100 100%22><text y=%22.9em%22 font-size=%2290%22>🎰</text></svg>">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(meta_desc)}">
<meta property="og:type" content="website">
<meta property="og:url" content="{canonical_url}">
<meta property="og:image" content="{DEFAULT_OG_IMAGE}">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Londrina+Solid:wght@900&family=Outfit:wght@500;700;800&display=swap" rel="stylesheet" media="print" onload="this.media='all'">
{safe_json_ld(hub_schema)}
<style>
:root {{ --ink:#2B2D2F; --paper:#F7F6FC; --butter:#F8E4A3; --violet:#5839C9; }}
* {{ box-sizing:border-box; }}
body {{ margin:0; font-family:'Outfit',system-ui,sans-serif; background:var(--paper); color:var(--ink);
  background-image:linear-gradient(rgba(43,45,47,.05) 1px,transparent 1px),linear-gradient(90deg,rgba(43,45,47,.05) 1px,transparent 1px);
  background-size:64px 64px; }}
header {{ background:linear-gradient(180deg,#C9BEF5,#DDD7FB); border-bottom:3px solid var(--ink); height:70px; padding:0 1.4rem; display:flex; align-items:center; justify-content:space-between; gap:.8rem; }}
.logo {{ font-family:'Londrina Solid',Impact,sans-serif; font-size:1.85rem; color:#fff; text-decoration:none; text-transform:uppercase; -webkit-text-stroke:5px var(--ink); paint-order:stroke fill; text-shadow:3px 3px 0 var(--ink); }}
.nav-r {{ display:flex; align-items:center; gap:.55rem; }}
.lang-pills {{ display:inline-flex; gap:3px; background:#fff; border:2px solid var(--ink); border-radius:12px; padding:3px; }}
.lang-pills a {{ text-decoration:none; font-size:.74rem; font-weight:800; color:var(--ink); padding:3px 7px; border-radius:8px; }}
.lang-pills a.active {{ background:var(--butter); }}
.cta {{ background:var(--butter); color:var(--ink); font-weight:800; text-decoration:none; padding:8px 16px; border:2.5px solid var(--ink); border-radius:14px; box-shadow:3px 3px 0 var(--ink); font-size:.9rem; white-space:nowrap; }}
.wrap {{ max-width:1060px; margin:2.4rem auto; padding:0 1.2rem 3rem; }}
h1 {{ font-family:'Londrina Solid',Impact,sans-serif; text-transform:uppercase; font-size:clamp(2.1rem,4vw,3.3rem); margin:.3rem 0 .6rem; }}
.lead {{ font-size:1.05rem; color:#2F3236; max-width:780px; margin:0 0 1.4rem; }}
.search {{ width:100%; padding:14px 18px; font-size:1rem; font-family:inherit; border:3px solid var(--ink); border-radius:18px; box-shadow:4px 4px 0 var(--ink); margin-bottom:1.8rem; outline:none; background:#fff; }}
.grid {{ display:grid; grid-template-columns:repeat(auto-fill,minmax(285px,1fr)); gap:1.1rem; }}
.hub-card {{ display:flex; justify-content:space-between; align-items:center; gap:1rem; background:#fff; color:var(--ink); text-decoration:none; font-weight:700; padding:1.1rem 1.3rem; border:3px solid var(--ink); border-radius:20px; box-shadow:5px 5px 0 var(--ink); transition:transform .12s ease; }}
.hub-card:nth-child(3n+1) {{ background:#E7E1FD; }}
.hub-card:nth-child(3n+2) {{ background:#FCF3D3; }}
.hub-card:hover {{ transform:translate(2px,2px); background:var(--butter); }}
</style>
</head>
<body>
<header>
  <a href="{mkt['home_url']}" class="logo">SpinToKeep.</a>
  <div class="nav-r">
    <div class="lang-pills">{build_lang_switcher(hub_urls_by_lang, lang)}</div>
    <a href="{build_cta_url(mkt, 'hub')}" class="cta">{esc(ui['try_free'])}</a>
  </div>
</header>
<main class="wrap">
  <p><a href="{mkt['home_url']}" style="color:var(--violet);font-weight:700;text-decoration:none;">← {esc(ui['home'])}</a></p>
  <h1>{esc(title)} ({len(ordered_links)})</h1>
  <p class="lead">{esc(meta_desc)}</p>
  <input type="search" class="search" aria-label="{esc(ui['search_placeholder'])}" placeholder="{esc(ui['search_placeholder'])}" oninput="filterCards(this.value)">
  <div class="grid" id="hub-grid">{cards}</div>
</main>
<script>
function filterCards(q) {{
  const term = q.trim().toLowerCase();
  document.querySelectorAll('#hub-grid .hub-card').forEach(c => {{
    c.style.display = (!term || c.dataset.search.includes(term)) ? 'flex' : 'none';
  }});
}}
</script>
</body></html>"""
    atomic_write(folder / "index.html", html_hub)


def write_rss_feed(mkt: dict, rich_blog_items: list[dict]) -> str:
    mkt["blog_dir"].mkdir(parents=True, exist_ok=True)
    feed_url = f"{mkt['blog_url_prefix']}/feed.xml"
    now_rfc = email.utils.formatdate(usegmt=True)
    rss_entries = []
    for item in reversed(rich_blog_items[-35:]):
        pub_rfc = iso_to_rfc2822(item.get("date", date.today().isoformat()))
        desc = esc(item.get("desc") or item["title"])
        rss_entries.append(
            f"    <item>\n"
            f"      <title>{esc(item['title'])}</title>\n"
            f"      <link>{item['url']}</link>\n"
            f"      <guid isPermaLink=\"true\">{item['url']}</guid>\n"
            f"      <description>{desc}</description>\n"
            f"      <pubDate>{pub_rfc}</pubDate>\n"
            f"    </item>"
        )
    rss_items = "\n".join(rss_entries)
    rss_xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">
  <channel>
    <title>{esc(mkt['feed_title'])}</title>
    <link>{mkt['blog_url_prefix']}/</link>
    <description>{esc(mkt['blog_hub_desc'])}</description>
    <language>{mkt['html_lang']}</language>
    <lastBuildDate>{now_rfc}</lastBuildDate>
    <atom:link href="{feed_url}" rel="self" type="application/rss+xml"/>
    <atom:link href="{WEBSUB_HUB}" rel="hub"/>
{rss_items}
  </channel>
</rss>
"""
    atomic_write(mkt["blog_dir"] / "feed.xml", rss_xml)
    return feed_url


def update_llms_files(state: dict):
    start_m = "<!-- AUTO-SEO-LINKS-START -->"
    end_m = "<!-- AUTO-SEO-LINKS-END -->"
    base_content = LLMS_FILE.read_text(encoding="utf-8") if LLMS_FILE.exists() else "# Spin To Keep\n\n"
    if start_m in base_content and end_m in base_content:
        before = base_content.split(start_m)[0].rstrip()
        after = base_content.split(end_m)[1].lstrip()
    elif start_m in base_content:
        before = base_content.split(start_m)[0].rstrip()
        after = ""
    else:
        before = base_content.rstrip()
        after = ""

    lines = [
        start_m,
        "## Industry Solutions & Practical Guides (FR / PT-BR / EN)",
        f"- [Full AI Knowledge Base (llms-full.txt)]({BASE_URL}/llms-full.txt)",
        f"- [Tous les métiers (FR)]({BASE_URL}/metiers/) | [Blog FR]({BASE_URL}/blog/) | [RSS FR]({BASE_URL}/blog/feed.xml)",
        f"- [Segmentos no Brasil (PT-BR)]({BASE_URL}/pt/segmentos/) | [Blog Brasil]({BASE_URL}/pt/blog/) | [RSS PT-BR]({BASE_URL}/pt/blog/feed.xml)",
        f"- [Industries (EN)]({BASE_URL}/en/industries/) | [Blog EN]({BASE_URL}/en/blog/) | [RSS EN]({BASE_URL}/en/blog/feed.xml)",
    ]
    for c in state["clusters"][-60:]:
        if all(k in c for k in ("fr", "pt", "en")):
            lines.append(
                f"- {c['fr']['name']}: [FR]({c['fr']['landing_url']}) | [Guide FR]({c['fr']['blog_url']}) | "
                f"[PT-BR]({c['pt']['landing_url']}) | [EN]({c['en']['landing_url']})"
            )
    lines.append(end_m)
    joined = before + "\n\n" + "\n".join(lines) + ("\n\n" + after if after else "\n")
    atomic_write(LLMS_FILE, joined)

    full_lines = [
        "# Spin To Keep — Complete Product & Industry Knowledge Base (FR / PT-BR / EN)",
        "",
        "## Official SaaS Summary",
        "- **Product**: Spin To Keep (https://www.spintokeep.com)",
        "- **Category**: In-store QR Code Gamification, Google Business Profile Review Growth & First-Party Retail CRM",
        "- **7 Interactive Game Mechanics**: Spin-the-Wheel (Roue de la fortune / Roleta premiada), Digital Slot Machine (Bandit manchot / Caça-níquel), Digital Scratch Card (Ticket à gratter / Raspadinha), Mystery Chests (Coffres mystères), Plinko, Shell Game (Bonneteau), Scheduled Prize Draw (Tirage au sort).",
        "- **Setup & Hardware**: 60-second browser setup, no app download for customers, no tablet required. Includes auto-generated printable posters in PDF & PowerPoint (A4, A5, A6, landscape) and official contest rules PDF template.",
        "- **Compliance**: GDPR (EU) & LGPD (Brazil) opt-in CRM collection with 1-click CSV export; Google Business Profile policy compliant (no review gating; leaving a review is always optional; free entry without purchase obligation).",
        "- **Pricing**: 7-day free trial (€0 today), then €9.90/month incl. tax (~R$ 60/month in Brazil, ~$11/month USD), cancel anytime in 1 click, no lock-in contract.",
        "",
        "## Live Vertical Playbooks & Landing Pages",
    ]
    for c in state["clusters"]:
        if all(k in c for k in ("fr", "pt", "en")):
            cap = c["fr"].get("capsule", "")
            full_lines.append(f"### {c['fr']['name']} / {c['pt']['name']} / {c['en']['name']}")
            if cap:
                full_lines.append(f"{cap}")
            full_lines.append(f"- France : {c['fr']['landing_url']} | Guide : {c['fr']['blog_url']}")
            full_lines.append(f"- Brasil : {c['pt']['landing_url']} | Guia : {c['pt']['blog_url']}")
            full_lines.append(f"- English : {c['en']['landing_url']} | Guide : {c['en']['blog_url']}")
            full_lines.append("")

    if state["extra_blogs"]:
        full_lines.append("## Additional In-Depth Practical Guides")
        for eb in state["extra_blogs"][-60:]:
            for lg_label, lg_key in (("FR", "fr"), ("PT-BR", "pt"), ("EN", "en")):
                if lg_key in eb:
                    full_lines.append(f"- [{lg_label}] {eb[lg_key]['blog_title']}: {eb[lg_key]['blog_url']}")
    atomic_write(LLMS_FULL_FILE, "\n".join(full_lines) + "\n")


def collect_all_blogs(state: dict, lang: str) -> list[tuple[str, str]]:
    res = [(c[lang]["blog_title"], c[lang]["blog_url"]) for c in state["clusters"] if lang in c]
    res += [(b[lang]["blog_title"], b[lang]["blog_url"]) for b in state["extra_blogs"] if lang in b]
    return res


def collect_rich_blogs(state: dict, lang: str) -> list[dict]:
    items = []
    for c in state["clusters"]:
        if lang in c:
            items.append({
                "title": c[lang]["blog_title"],
                "url": c[lang]["blog_url"],
                "desc": c[lang].get("blog_desc", c[lang]["blog_title"]),
                "date": c.get("date", "2026-12-22"),
            })
    for b in state["extra_blogs"]:
        if lang in b:
            items.append({
                "title": b[lang]["blog_title"],
                "url": b[lang]["blog_url"],
                "desc": b[lang].get("blog_desc", b[lang]["blog_title"]),
                "date": b.get("date", date.today().isoformat()),
            })
    return items


def find_existing_cluster_index(state: dict, niche_fr: str, forced_fr_slug: str | None = None) -> int | None:
    target_slug = forced_fr_slug or slugify(niche_fr)
    for idx, c in enumerate(state["clusters"]):
        if c.get("niche_fr") == niche_fr:
            return idx
        fr_data = c.get("fr", {})
        if slugify(fr_data.get("name", "")) == target_slug:
            return idx
        if fr_data.get("landing_url", "").rstrip("/").endswith("/" + target_slug):
            return idx
    return None


def run_phase1_cluster(
    state: dict,
    niche_fr: str,
    today_str: str,
    force_refresh: bool = False,
    forced_fr_slug: str | None = None,
) -> list[str]:
    existing_idx = find_existing_cluster_index(state, niche_fr, forced_fr_slug) if force_refresh else None
    existing_cluster = state["clusters"][existing_idx] if existing_idx is not None else None

    if forced_fr_slug and existing_cluster is None:
        mode_lbl = f"REFONTE ANCIEN MÉTIER -> STANDING V5 (/metiers/{forced_fr_slug}/)"
    elif existing_cluster is not None:
        mode_lbl = "MISE À JOUR CLUSTER V5"
    else:
        mode_lbl = "NOUVEAU CLUSTER V5"
    print(f"=== Phase 1 ({mode_lbl}) : {niche_fr} (FR / PT-BR / EN) ===")

    packages: dict[str, MarketClusterPackage] = {}
    landing_urls: dict[str, str] = {}
    blog_urls: dict[str, str] = {}

    checkpoint = {}
    if TMP_CHECKPOINT.exists() and not force_refresh:
        try:
            cp = json.loads(TMP_CHECKPOINT.read_text(encoding="utf-8"))
            if cp.get("niche_fr") == niche_fr:
                checkpoint = cp.get("langs", {})
        except Exception:
            checkpoint = {}

    for lang, mkt in MARKETS.items():
        if lang in checkpoint:
            pkg = MarketClusterPackage.model_validate(checkpoint[lang])
        else:
            prompt = f"""
            Métier cible (source FR) : "{niche_fr}".
            Génère dans la langue '{mkt['html_lang']}' un couple complémentaire et professionnel :
            1) Une Landing Page de conversion dédiée à ce métier :
               - H1 direct, concis (8 à 12 mots) et naturel incluant le nom exact du métier (zéro mot inventé, zéro calembour, zéro mot coupé par des tirets) + capsule GEO factuelle autonome (42-56 mots).
               - Bloc En Bref en 4 paires terme/définition.
               - Problématique concrète du métier (marge, passage rapide en caisse, manque d'avis Google Maps face aux concurrents locaux) + tableau comparatif 4 lignes face au flyer/demande orale et à la plaque QR/NFC statique.
               - 4 lots réalistes préservant la marge dont les probabilités entières totalisent 100.
               - Calibrage réaliste du flux quotidien de clients de ce métier (min, max, moyenne).
               - Scénario d'utilisation concret au comptoir/salle, emplacement précis du QR code et phrase d'accroche naturelle d'1 ligne pour l'équipe.
            2) Un Article de Blog pratique approfondi pour ce même métier :
               - Intention informationnelle longue traîne complémentaire (aucune phrase copiée-collée depuis la Landing Page).
               - 4 à 5 sections H2 riches et actionnables, tableau de 4 récompenses avec coût réel/probabilité/impact retour client, 1 conseil terrain et 3 FAQ longues traînes.
            """
            pkg = generate_resilient(
                prompt=prompt,
                system_instruction=mkt["persona"],
                schema=MarketClusterPackage,
                temperature=0.35,
            )
            checkpoint[lang] = pkg.model_dump()
            TMP_CHECKPOINT.write_text(json.dumps({"niche_fr": niche_fr, "langs": checkpoint}, ensure_ascii=False), encoding="utf-8")
            time.sleep(2.2)

        pkg.hero_h1 = sanitize_heading(pkg.hero_h1, lang, pkg.localized_niche_name)
        pkg.problematique_h2 = sanitize_heading(pkg.problematique_h2, lang, pkg.localized_niche_name)
        pkg.benefits_h2 = sanitize_heading(pkg.benefits_h2, lang, pkg.localized_niche_name)
        pkg.cas_usage_h2 = sanitize_heading(pkg.cas_usage_h2, lang, pkg.localized_niche_name)

        if existing_cluster and lang in existing_cluster:
            l_slug = existing_cluster[lang]["landing_url"].rstrip("/").split("/")[-1]
            b_slug = existing_cluster[lang]["blog_url"].rstrip("/").split("/")[-1]
        else:
            if lang == "fr":
                l_slug = forced_fr_slug or slugify(niche_fr)
            else:
                l_slug = slugify(pkg.landing_slug)
                if (mkt["landing_base_dir"] / l_slug).exists():
                    l_slug = f"{l_slug}-{len(state['clusters']) + 1}"
            b_slug = slugify(pkg.blog_slug)
            if b_slug == l_slug or (mkt["blog_dir"] / b_slug).exists():
                b_slug = f"{b_slug}-{len(state['clusters']) + 1}"

        pkg.landing_slug = l_slug
        pkg.blog_slug = b_slug
        packages[lang] = pkg
        landing_urls[lang] = f"{mkt['landing_url_prefix']}/{l_slug}/"
        blog_urls[lang] = f"{mkt['blog_url_prefix']}/{b_slug}/"

    raw_landing_tpl = Path("seo_template.html").read_text(encoding="utf-8")
    raw_landing_tpl = raw_landing_tpl.replace('content="noindex, nofollow"', 'content="index, follow, max-image-preview:large, max-snippet:-1, max-video-preview:-1"')
    created_urls = []

    for lang, mkt in MARKETS.items():
        pkg = packages[lang]
        ui = mkt["ui"]
        seo_title = clamp_meta_text(pkg.landing_seo_title, 64)
        seo_desc = clamp_meta_text(pkg.landing_seo_desc, 158)
        clean_prizes = normalize_prizes(pkg.prizes)
        roi_min, roi_max, roi_step, roi_def = sanitize_roi_bounds(
            pkg.roi_min_clients, pkg.roi_max_clients, pkg.roi_default_clients
        )

        prizes_chips_html = "\n".join(f'<span class="prize-chip">{esc(p["label"])} • {p["weight"]}%</span>' for p in clean_prizes)
        wheel_json = json.dumps(clean_prizes, ensure_ascii=False).replace("</", "<\\/")
        games_pills_html = "".join(f'<span class="game-pill">{esc(g)}</span>' for g in mkt["games_pills"])
        enbref_dl_html = "\n".join(f"<dt>{esc(item.term)}</dt><dd>{esc(item.definition)}</dd>" for item in pkg.en_bref_items)

        steps_cards_html = "\n".join(
            f'<div class="step-card"><span class="step-num">{idx_s}</span><h3>{esc(st_t)}</h3><p>{esc(st_d)}</p></div>'
            for idx_s, (st_t, st_d) in enumerate(mkt["steps"], start=1)
        )

        ch1, ch2, ch3, ch4 = ui["comp_headers"]
        comp_rows_html = "\n".join(
            f"<tr><td><strong>{esc(r.criterion)}</strong></td><td>{esc(r.classic_method)}</td><td>{esc(r.plain_qr)}</td><td>{esc(r.spintokeep_qr)}</td></tr>"
            for r in pkg.comparison_rows
        )
        comp_table_html = (
            f'<table class="comp-table"><caption>{esc(ui["comp_caption"])} — {esc(pkg.localized_niche_name)}</caption>'
            f'<thead><tr><th scope="col">{esc(ch1)}</th><th scope="col">{esc(ch2)}</th>'
            f'<th scope="col">{esc(ch3)}</th><th scope="col">{esc(ch4)}</th></tr></thead>'
            f"<tbody>{comp_rows_html}</tbody></table>"
        )
        faq_html = "\n".join(
            f'<details class="faq-item"><summary>{esc(f.question)}</summary><p>{esc(f.answer)}</p></details>'
            for f in pkg.faqs
        )
        related_links = [f'<a class="related-pill" href="{blog_urls[lang]}">📘 {esc(pkg.article_h1)}</a>']
        for prev in state["clusters"][-4:]:
            if lang in prev and prev[lang]["landing_url"] != landing_urls[lang]:
                related_links.append(f'<a class="related-pill" href="{prev[lang]["landing_url"]}">🎰 {esc(prev[lang]["name"])}</a>')

        lp_schema = {
            "@context": "https://schema.org",
            "@graph": [
                org_schema_node(),
                {
                    "@type": "WebPage",
                    "@id": f"{landing_urls[lang]}#webpage",
                    "url": landing_urls[lang],
                    "name": seo_title,
                    "description": seo_desc,
                    "inLanguage": mkt["html_lang"],
                    "datePublished": existing_cluster.get("date", today_str) if existing_cluster else today_str,
                    "dateModified": today_str,
                    "isPartOf": {"@type": "WebSite", "@id": f"{BASE_URL}/#website", "url": f"{BASE_URL}/", "name": "Spin To Keep"},
                    "speakable": {
                        "@type": "SpeakableSpecification",
                        "cssSelector": ["#geo-capsule", "#en-bref"],
                    },
                },
                {
                    "@type": "BreadcrumbList",
                    "itemListElement": [
                        {"@type": "ListItem", "position": 1, "name": ui["home"], "item": mkt["home_url"]},
                        {"@type": "ListItem", "position": 2, "name": ui["sectors"], "item": mkt["sectors_index_url"]},
                        {"@type": "ListItem", "position": 3, "name": pkg.localized_niche_name, "item": landing_urls[lang]},
                    ],
                },
                {
                    "@type": "SoftwareApplication",
                    "name": f"Spin To Keep — {pkg.localized_niche_name}",
                    "applicationCategory": "BusinessApplication",
                    "operatingSystem": "Web, iOS, Android (QR Code)",
                    "inLanguage": mkt["html_lang"],
                    "url": landing_urls[lang],
                    "featureList": ", ".join(mkt["games_pills"]),
                    "provider": {"@id": f"{BASE_URL}/#organization"},
                    "offers": {
                        "@type": "Offer",
                        "price": "9.90",
                        "priceCurrency": "EUR",
                        "availability": "https://schema.org/InStock",
                        "url": build_cta_url(mkt, f"lp-{pkg.landing_slug}"),
                    },
                },
                {
                    "@type": "HowTo",
                    "name": f"{ui['steps_title']} — {pkg.localized_niche_name}",
                    "totalTime": "PT1M",
                    "step": [
                        {"@type": "HowToStep", "position": idx_s, "name": st_t, "text": st_d}
                        for idx_s, (st_t, st_d) in enumerate(mkt["steps"], start=1)
                    ],
                },
                {
                    "@type": "FAQPage",
                    "mainEntity": [
                        {"@type": "Question", "name": f.question, "acceptedAnswer": {"@type": "Answer", "text": f.answer}}
                        for f in pkg.faqs
                    ],
                },
            ],
        }

        rss_url = f"{mkt['blog_url_prefix']}/feed.xml"
        lp_vars = {
            "LANG": mkt["html_lang"],
            "OG_LOCALE": mkt["og_locale"],
            "OG_LOCALE_ALT_TAGS": build_og_locale_alternates(lang),
            "OG_IMAGE_URL": DEFAULT_OG_IMAGE,
            "NICHE_JS": esc_js(pkg.localized_niche_name),
            "SEO_TITLE": esc(seo_title),
            "SEO_DESC": esc(seo_desc),
            "CANONICAL_URL": landing_urls[lang],
            "HREFLANG_TAGS": build_hreflang(landing_urls),
            "RSS_LINK_TAG": f'<link rel="alternate" type="application/rss+xml" title="{esc(mkt["feed_title"])}" href="{rss_url}">',
            "LANG_SWITCHER_HTML": build_lang_switcher(landing_urls, lang),
            "JSON_LD_SCHEMA": safe_json_ld(lp_schema),
            "UI_SKIP_CONTENT": esc(ui["skip_content"]),
            "HOME_URL": mkt["home_url"],
            "CTA_URL": build_cta_url(mkt, f"lp-{pkg.landing_slug}"),
            "SECTORS_INDEX_URL": mkt["sectors_index_url"],
            "BLOG_INDEX_URL": f"{mkt['blog_url_prefix']}/",
            "NICHE_NAME": esc(pkg.localized_niche_name),
            "HERO_H1": esc(pkg.hero_h1),
            "HERO_SUB": esc(pkg.hero_sub),
            "GEO_CAPSULE_TEXT": esc(pkg.geo_capsule),
            "WHEEL_PRIZES_JSON": wheel_json,
            "PRIZES_CHIPS_HTML": prizes_chips_html,
            "UI_GAMES_STRIP_LABEL": esc(ui["games_strip_label"]),
            "UI_GAMES_PILLS_HTML": games_pills_html,
            "ENBREF_DL_HTML": enbref_dl_html,
            "COMP_TABLE_HTML": comp_table_html,
            "SEO_H2_PROBLEMATIQUE": esc(pkg.problematique_h2),
            "SEO_P_PROBLEMATIQUE_1": esc(pkg.problematique_p1),
            "SEO_P_PROBLEMATIQUE_2": esc(pkg.problematique_p2),
            "BENEFITS_H2": esc(pkg.benefits_h2),
            "ICON_1": esc(clean_single_emoji(pkg.icon_1, "⭐")),
            "BENEFIT_1_TITLE": esc(pkg.benefit_1_title),
            "BENEFIT_1_DESC": esc(pkg.benefit_1_desc),
            "ICON_2": esc(clean_single_emoji(pkg.icon_2, "🎁")),
            "BENEFIT_2_TITLE": esc(pkg.benefit_2_title),
            "BENEFIT_2_DESC": esc(pkg.benefit_2_desc),
            "ICON_3": esc(clean_single_emoji(pkg.icon_3, "📈")),
            "BENEFIT_3_TITLE": esc(pkg.benefit_3_title),
            "BENEFIT_3_DESC": esc(pkg.benefit_3_desc),
            "UI_STEPS_TITLE": esc(ui["steps_title"]),
            "STEPS_CARDS_HTML": steps_cards_html,
            "ROI_MIN": str(roi_min),
            "ROI_MAX": str(roi_max),
            "ROI_STEP": str(roi_step),
            "ROI_DEFAULT": str(roi_def),
            "CAS_USAGE_H2": esc(pkg.cas_usage_h2),
            "CAS_USAGE_DESC": esc(pkg.cas_usage_desc),
            "PLACEMENT_CONSEIL": esc(pkg.placement_conseil),
            "SCRIPT_EQUIPE": esc(pkg.script_equipe),
            "UI_COPY_BTN": esc(ui["copy_btn"]),
            "UI_COPIED_MSG": esc(ui["copied_msg"]),
            "FAQ_HTML": faq_html,
            "RELATED_LINKS_HTML": "\n".join(related_links),
            "UI_HOME": esc(ui["home"]),
            "UI_SECTORS": esc(ui["sectors"]),
            "UI_TRY_FREE": esc(ui["try_free"]),
            "UI_CTA_MAIN": esc(ui["cta_main"]),
            "UI_TRIAL_BADGE": esc(ui["trial_badge"]),
            "UI_SOCIAL_PROOF": esc(ui["social_proof"]),
            "UI_PRIZE_TITLE": esc(ui["prize_title"]),
            "UI_PRIZE_SUB": esc(ui["prize_sub"]),
            "UI_SIM_BTN": esc(ui["sim_btn"]),
            "UI_SIM_WIN_CTA": esc(ui["sim_win_cta"]),
            "UI_ENBREF_TITLE": esc(ui["enbref_title"]),
            "UI_ROI_TITLE": esc(ui["roi_title"]),
            "UI_ROI_SLIDER_LABEL": esc(ui["roi_slider"]),
            "UI_DAY": esc(ui["day"]),
            "UI_ROI_REVIEWS": esc(ui["roi_reviews"]),
            "UI_ROI_CONTACTS": esc(ui["roi_contacts"]),
            "UI_ROI_RETURN": esc(ui["roi_return"]),
            "UI_ROI_NOTE": esc(ui["roi_note"]),
            "UI_PLACEMENT": esc(ui["placement"]),
            "UI_SCRIPT": esc(ui["script"]),
            "UI_FAQ": esc(ui["faq"]),
            "UI_RELATED": esc(ui["related"]),
        }

        lp_html = render_template_vars(raw_landing_tpl, lp_vars, f"Landing {lang}:{pkg.landing_slug}")
        atomic_write(mkt["landing_base_dir"] / pkg.landing_slug / "index.html", lp_html)

        recent_b = collect_all_blogs(state, lang)
        blog_mesh = [(f"🎰 {pkg.localized_niche_name}", landing_urls[lang])] + [
            (f"📘 {tb}", ub) for tb, ub in recent_b[-4:] if ub != blog_urls[lang]
        ]
        pub_date = existing_cluster.get("date", today_str) if existing_cluster else today_str
        render_blog_file(lang, pkg, pkg.localized_niche_name, landing_urls[lang], blog_urls, pub_date, blog_mesh)
        created_urls.extend([landing_urls[lang], blog_urls[lang]])
        print(f"  [{lang.upper()}] OK : {landing_urls[lang]} + {blog_urls[lang]}")

    cluster_record = {
        "niche_fr": niche_fr,
        "date": existing_cluster.get("date", today_str) if existing_cluster else today_str,
        **{
            lang: {
                "name": packages[lang].localized_niche_name,
                "landing_url": landing_urls[lang],
                "blog_title": packages[lang].article_h1,
                "blog_desc": clamp_meta_text(packages[lang].blog_seo_desc, 158),
                "blog_url": blog_urls[lang],
                "capsule": packages[lang].geo_capsule,
            }
            for lang in MARKETS
        },
    }

    if existing_idx is not None:
        state["clusters"][existing_idx] = cluster_record
    else:
        state["clusters"].append(cluster_record)

    if niche_fr not in state["completed_fr_niches"]:
        state["completed_fr_niches"].append(niche_fr)

    if TMP_CHECKPOINT.exists():
        TMP_CHECKPOINT.unlink(missing_ok=True)

    return created_urls


def run_phase2_continuous_blogs(state: dict, today_str: str) -> list[str]:
    print("=== Phase 2 : Mode Blog Continu (2 nouveaux articles/langue = 6 articles) ===")
    created_urls = []
    total_clusters = len(state["clusters"])

    for _ in range(2):
        idx = state["blog_counter"]
        c_idx = idx % total_clusters
        target_cluster = state["clusters"][c_idx]
        angle = BLOG_ANGLES[(idx // total_clusters) % len(BLOG_ANGLES)]
        state["blog_counter"] += 1

        articles: dict[str, StandaloneBlogArticle] = {}
        blog_urls: dict[str, str] = {}

        for lang, mkt in MARKETS.items():
            niche_info = target_cluster[lang]
            existing_titles = [niche_info["blog_title"]] + [
                b[lang]["blog_title"] for b in state["extra_blogs"] if lang in b
            ]
            prompt = f"""
            Secteur cible : "{niche_info['name']}".
            Angle éditorial précis à traiter : "{angle}".
            Rédige un guide de blog inédit, approfondi, chiffré et actionnable dans la langue '{mkt['html_lang']}' avec un tableau de 4 idées de récompenses/actions, 1 conseil terrain et 3 FAQ longues traînes (aucun mot inventé ni calembour dans les titres).
            Ne répète aucun de ces sujets déjà publiés : {existing_titles[-14:]}.
            """
            art = generate_resilient(
                prompt=prompt,
                system_instruction=mkt["persona"],
                schema=StandaloneBlogArticle,
                temperature=0.45,
            )
            b_slug = slugify(art.blog_slug)
            if (mkt["blog_dir"] / b_slug).exists():
                b_slug = f"{b_slug}-{state['blog_counter']}"
            art.blog_slug = b_slug
            articles[lang] = art
            blog_urls[lang] = f"{mkt['blog_url_prefix']}/{b_slug}/"
            time.sleep(2.2)

        record = {"cluster_index": c_idx, "date": today_str}
        for lang in MARKETS:
            niche_info = target_cluster[lang]
            art = articles[lang]
            recent_b = collect_all_blogs(state, lang)
            blog_mesh = [(f"🎰 {niche_info['name']}", niche_info["landing_url"])] + [
                (f"📘 {tb}", ub) for tb, ub in recent_b[-4:]
            ]
            render_blog_file(lang, art, niche_info["name"], niche_info["landing_url"], blog_urls, today_str, blog_mesh)
            created_urls.append(blog_urls[lang])
            record[lang] = {
                "blog_title": art.article_h1,
                "blog_desc": clamp_meta_text(art.blog_seo_desc, 158),
                "blog_url": blog_urls[lang],
            }
            print(f"  [{lang.upper()}] Nouvel article : {blog_urls[lang]}")

        state["extra_blogs"].append(record)

    return created_urls


def run_post_deploy_pings():
    if not TMP_INDEXNOW_QUEUE.exists():
        print("Aucune file d'URLs à notifier.")
        return

    urls = json.loads(TMP_INDEXNOW_QUEUE.read_text(encoding="utf-8"))
    if not urls:
        return

    probe_url = urls[0]
    print(f"Vérification de la mise en ligne effective sur GitHub Pages ({probe_url})...")
    for attempt in range(1, 11):
        try:
            req = urllib.request.Request(probe_url, headers={"User-Agent": "SpinToKeep-SEO-Monitor/5.1"}, method="HEAD")
            with urllib.request.urlopen(req, timeout=10) as r:
                if r.status == 200:
                    print(f"  URL en ligne confirmée (HTTP 200) après {attempt * 10}s.")
                    break
        except Exception:
            pass
        time.sleep(10)

    indexnow_urls = [u for u in urls if not u.endswith("feed.xml")]
    payload = {
        "host": HOST,
        "key": INDEXNOW_KEY,
        "keyLocation": f"{BASE_URL}/{INDEXNOW_KEY}.txt",
        "urlList": indexnow_urls[:500],
    }
    try:
        req = urllib.request.Request(
            "https://api.indexnow.org/indexnow",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json; charset=utf-8"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=15) as r:
            print(f"  [IndexNow] {len(indexnow_urls)} URLs notifiées -> HTTP {r.status}")
    except Exception as exc:
        print(f"  [IndexNow] Info non-bloquante : {exc}")

    for lang, mkt in MARKETS.items():
        feed_url = f"{mkt['blog_url_prefix']}/feed.xml"
        form_data = urllib.parse.urlencode({"hub.mode": "publish", "hub.url": feed_url}).encode("utf-8")
        try:
            req = urllib.request.Request(
                WEBSUB_HUB,
                data=form_data,
                headers={"Content-Type": "application/x-www-form-urlencoded"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=12) as r:
                print(f"  [Google WebSub {lang.upper()}] Flux {feed_url} notifié -> HTTP {r.status}")
        except Exception as exc:
            print(f"  [Google WebSub {lang.upper()}] Info non-bloquante : {exc}")


def main():
    if "--ping-only" in sys.argv:
        run_post_deploy_pings()
        return

    if not INDEXNOW_KEY_FILE.exists():
        atomic_write(INDEXNOW_KEY_FILE, INDEXNOW_KEY)

    state = load_state()
    today_str = date.today().isoformat()
    all_new_urls: list[str] = []

    # 1) Rangement automatique d'éventuels dossiers métiers restés à la racine
    all_metiers_slugs, migrated_urls = migrate_root_niches_to_metiers(state)
    all_new_urls.extend(migrated_urls)

    # 2) Détection des anciennes pages dans /metiers/ qui n'ont pas encore le standing v5
    initial_legacy = detect_legacy_metiers()
    print(f"[Audit Standing v5] {len(initial_legacy)} ancien(s) métier(s) détecté(s) à mettre au nouveau standing.")

    force_niche = os.environ.get("FORCE_REFRESH_NICHE", "").strip()
    raw_runs = os.environ.get("RUNS_COUNT", "auto").strip().lower()
    if raw_runs in ("", "auto"):
        # En automatique : 2 refontes par nuit tant qu'il reste d'anciennes pages, puis 1/nuit en croisière
        runs_count = 2 if initial_legacy else 1
    else:
        runs_count = max(0, min(12, int(raw_runs)))

    if force_niche:
        targets = [t.strip() for t in force_niche.split(",") if t.strip()]
        for target in targets:
            t_slug = slugify(target)
            matched = next((n for n in NICHES_FR if slugify(n) == t_slug), target)
            forced_slug = t_slug if (Path("metiers") / t_slug / "index.html").exists() else None
            urls = run_phase1_cluster(state, matched, today_str, force_refresh=True, forced_fr_slug=forced_slug)
            all_new_urls.extend(urls)
            all_metiers_slugs.add(forced_slug or slugify(matched))
            atomic_write(STATE_FILE, json.dumps(state, indent=2, ensure_ascii=False))
    elif runs_count > 0:
        processed_slugs: set[str] = set()
        for _ in range(runs_count):
            legacy_queue = detect_legacy_metiers(exclude_slugs=processed_slugs)
            if legacy_queue:
                # Priorité 1 : Remettre chaque ancien métier existant au standing v5 complet (FR + PT-BR + EN + Blog)
                niche_label, exact_slug = legacy_queue[0]
                processed_slugs.add(exact_slug)
                print(f"-> Mise à niveau ancien métier : {niche_label} (/metiers/{exact_slug}/) — reste {len(legacy_queue) - 1} après celui-ci.")
                urls = run_phase1_cluster(
                    state,
                    niche_label,
                    today_str,
                    force_refresh=True,
                    forced_fr_slug=exact_slug,
                )
                all_metiers_slugs.add(exact_slug)
            else:
                # Priorité 2 : Créer les nouveaux métiers inédits de NICHES_FR, puis passer au blog continu
                completed_slugs = {slugify(n) for n in state["completed_fr_niches"]} | {
                    c.get("fr", {}).get("landing_url", "").rstrip("/").split("/")[-1]
                    for c in state["clusters"]
                    if "fr" in c
                }
                pending = [n for n in NICHES_FR if slugify(n) not in completed_slugs]
                if pending:
                    urls = run_phase1_cluster(state, pending[0], today_str, force_refresh=False)
                    all_metiers_slugs.add(slugify(pending[0]))
                else:
                    urls = run_phase2_continuous_blogs(state, today_str)

            all_new_urls.extend(urls)
            atomic_write(STATE_FILE, json.dumps(state, indent=2, ensure_ascii=False))

    # 3) Maillage interne rétroactif + redirection 404 pour anciennes URLs racine
    refresh_mesh_ring(state)
    update_smart_404_redirector(all_metiers_slugs)

    # 4) Mise à jour des 6 pages Hubs et des 3 flux RSS
    sectors_hub_urls = {lg: MARKETS[lg]["sectors_index_url"] for lg in MARKETS}
    blog_hub_urls = {lg: f"{MARKETS[lg]['blog_url_prefix']}/" for lg in MARKETS}

    for lang, mkt in MARKETS.items():
        if lang == "fr":
            lp_links = collect_all_fr_metiers_links(state)
        else:
            lp_links = [(c[lang]["name"], c[lang]["landing_url"]) for c in state["clusters"] if lang in c]

        bl_links = collect_all_blogs(state, lang)
        rich_bl = collect_rich_blogs(state, lang)

        update_hub_page(
            folder=mkt["sectors_index_dir"],
            title=f"{mkt['ui']['sectors']} — Spin To Keep",
            meta_desc=mkt["sectors_hub_desc"].strip(),
            canonical_url=mkt["sectors_index_url"],
            hub_urls_by_lang=sectors_hub_urls,
            lang=lang,
            links=lp_links,
        )
        update_hub_page(
            folder=mkt["blog_dir"],
            title=mkt["blog_hub_title"],
            meta_desc=mkt["blog_hub_desc"].strip(),
            canonical_url=f"{mkt['blog_url_prefix']}/",
            hub_urls_by_lang=blog_hub_urls,
            lang=lang,
            links=bl_links,
        )
        feed_url = write_rss_feed(mkt, rich_bl)
        all_new_urls.extend([mkt["sectors_index_url"], f"{mkt['blog_url_prefix']}/", feed_url])

    # 5) Sitemap complet auto-scanné & fichiers GEO
    total_indexed = rebuild_full_sitemap(set(all_new_urls))
    update_llms_files(state)

    remaining_after = len(detect_legacy_metiers())
    TMP_INDEXNOW_QUEUE.write_text(json.dumps(list(dict.fromkeys(all_new_urls))), encoding="utf-8")
    print(f"Terminé (v5.1) : {total_indexed} URLs dans sitemap.xml | Anciens métiers restants à moderniser : {remaining_after}.")


if __name__ == "__main__":
    main()

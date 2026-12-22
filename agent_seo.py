import os
import re
import time
import json
import html
import unicodedata
import xml.etree.ElementTree as ET
from pathlib import Path
from datetime import date
from pydantic import BaseModel, Field
from google import genai
from google.genai import types

client = genai.Client(api_key=os.environ.get("GEMINI_API_KEY"))
MODEL_NAME = "gemini-3.5-flash-lite"

BASE_URL = "https://www.spintokeep.com"
STATE_FILE = Path("generated_state.json")
SITEMAP_FILE = Path("sitemap.xml")

# Tes 55 niches métiers
NICHES_FR = [
    "Boulangerie", "Coiffeur", "Fleuriste", "Restaurant", "Institut de beaute",
    "Pharmacie", "Opticien", "Agence immobiliere", "Salle de sport",
    "Centre d imagerie medicale", "Laboratoire d analyses", "Kinesitherapeute",
    "Osteopathe", "Centre dentaire", "Cordonnier et cle minute",
    "Reparation de smartphone", "Auto ecole", "Laverie automatique",
    "Pizzeria a emporter", "Kebab et restauration rapide", "Primeur",
    "Fromagerie", "Boucherie Charcuterie", "Chocolatier",
    "Epicerie fine", "Cave a bieres", "Boutique de Bubble Tea", "Caviste",
    "Pisciniste", "Constructeur de maisons", "Magasin de meubles",
    "Cuisiniste", "Paysagiste", "Installateur de climatisation", "Bijouterie",
    "Salon de tatouage et piercing", "Centre d epilation laser",
    "Bar a ongles", "Centre de cryotherapie", "Spa et Thalasso", "Barbier",
    "Trampoline park", "Laser game", "Karting indoor", "Bowling",
    "Camping", "Escape game", "Studio de yoga et pilates", "Hotel et chambre d hotes",
    "Centre pare-brise", "Concessionnaire moto", "Station de lavage auto",
    "Specialiste pneu", "Garage automobile", "Centre de controle technique",
    "Animalerie", "Toiletteur canin", "Clinique veterinaire",
    "Magasin de CBD", "Boutique de cigarette electronique"
]

# Angles éditoriaux variés pour alimenter le blog en continu une fois les 55 métiers créés
BLOG_ANGLES = [
    "Idées de lots à faible coût matière et haute valeur perçue pour préserver la marge",
    "Où placer le QR code en point de vente ou sur le packaging pour maximiser le taux de scan",
    "Comment répondre aux avis Google (positifs et négatifs) pour rassurer les nouveaux clients sur Google Maps",
    "Construire et relancer un fichier client CRM (Email, SMS, WhatsApp) légalement pour remplir les heures creuses",
    "Animations commerciales saisonnières (fêtes, rentrée, été, anniversaires) avec un jeu concours en boutique",
    "Former son équipe en 5 minutes pour proposer le jeu QR code naturellement sans paraître insistant",
    "Remplacer la carte de fidélité papier par une mécanique ludique qui fait revenir le client sous 30 jours",
]

MARKETS = {
    "fr": {
        "html_lang": "fr",
        "hreflang": "fr",
        "home_url": f"{BASE_URL}/",
        "cta_url": f"{BASE_URL}/#configurateur",
        "landing_base_dir": Path("."),
        "landing_url_prefix": BASE_URL,
        "sectors_index_dir": Path("metiers"),
        "sectors_index_url": f"{BASE_URL}/metiers/",
        "blog_dir": Path("blog"),
        "blog_url_prefix": f"{BASE_URL}/blog",
        "persona": (
            "Tu es expert SEO local, UX et marketing point de vente en France. "
            "Rédige en français naturel, précis et adapté aux marges réelles du commerce (zéro phrase creuse). "
            "Outil : Spin To Keep (jeux concours par QR code en boutique : roue de la fortune, bandit manchot, grattage, tirage au sort) "
            "pour développer les avis Google Maps, les abonnés Instagram/TikTok et collecter un fichier client CRM conforme RGPD (opt-in, export CSV). "
            "Précise que laisser un avis Google reste facultatif (respect des règles Google, jeu sans obligation d'achat). "
            "Si le secteur est médical/paramédical (kiné, dentiste, pharmacie, labo, imagerie, vétérinaire), respecte la déontologie : "
            "aucune remise commerciale sur acte médical, privilégie l'animation salle d'attente / enquête satisfaction / attention bien-être neutre. "
            "Tarif Spin To Keep : 7 jours d'essai gratuit puis 9,90 € TTC/mois sans engagement."
        ),
        "ui": {
            "home": "Accueil",
            "sectors": "Tous les métiers",
            "try_free": "Essayer gratuitement",
            "cta_main": "Créer mon jeu personnalisé en 1 minute",
            "trial_badge": "⭐ 7 jours d'essai gratuit • Puis 9,90 € TTC/mois sans engagement",
            "prize_title": "🎁 Exemple de roue rentable",
            "prize_sub": "Lots calibrés pour préserver votre marge et faire revenir vos clients :",
            "placement": "Où poser le QR code :",
            "script": "Phrase d'accroche équipe :",
            "faq": "Questions fréquentes",
            "related": "Guides & autres commerces",
            "takeaways": "À retenir en 30 secondes",
        },
    },
    "pt": {
        "html_lang": "pt-BR",
        "hreflang": "pt-BR",
        "home_url": f"{BASE_URL}/pt",
        "cta_url": f"{BASE_URL}/pt#configurateur",
        "landing_base_dir": Path("pt/segmentos"),
        "landing_url_prefix": f"{BASE_URL}/pt/segmentos",
        "sectors_index_dir": Path("pt/segmentos"),
        "sectors_index_url": f"{BASE_URL}/pt/segmentos/",
        "blog_dir": Path("pt/blog"),
        "blog_url_prefix": f"{BASE_URL}/pt/blog",
        "persona": (
            "Você é especialista em SEO local, marketing de varejo e fidelização no Brasil. "
            "Escreva em Português do Brasil autêntico para donos de negócios locais (balcão, caixa, WhatsApp, Google Perfil da Empresa / Google Maps, Instagram, LGPD). "
            "Se o nicho tiver restrição específica no Brasil (como CBD ou vape), adapte para 'Tabacaria / Loja de Produtos Naturais e Bem-Estar' dentro das normas locais; "
            "para saúde/odontologia, respeite as regras éticas dos conselhos profissionais sem prometer descontos médicos proibidos. "
            "Ferramenta: Spin To Keep (roleta premiada, caça-níquel digital, raspadinha e sorteio por QR Code no ponto de venda) "
            "para gerar mais avaliações no Google, seguidores e lista VIP de WhatsApp/e-mail em CSV com consentimento LGPD. "
            "Lembre que a avaliação no Google é opcional para respeitar as diretrizes do Google. "
            "Preço: 7 dias de teste grátis, depois € 9,90/mês (aprox. R$ 60/mês, sem fidelidade)."
        ),
        "ui": {
            "home": "Início",
            "sectors": "Segmentos",
            "try_free": "Testar 7 dias grátis",
            "cta_main": "Criar minha roleta personalizada em 1 minuto",
            "trial_badge": "⭐ 7 dias grátis • Depois € 9,90/mês (~R$ 60) sem fidelidade",
            "prize_title": "🎁 Exemplo de roleta lucrativa",
            "prize_sub": "Prêmios pensados para proteger sua margem e fazer o cliente voltar:",
            "placement": "Onde colocar o QR Code:",
            "script": "Frase rápida para a equipe:",
            "faq": "Perguntas frequentes",
            "related": "Guias e outros negócios",
            "takeaways": "Resumo prático",
        },
    },
    "en": {
        "html_lang": "en",
        "hreflang": "en",
        "home_url": f"{BASE_URL}/en",
        "cta_url": f"{BASE_URL}/en#configurateur",
        "landing_base_dir": Path("en/industries"),
        "landing_url_prefix": f"{BASE_URL}/en/industries",
        "sectors_index_dir": Path("en/industries"),
        "sectors_index_url": f"{BASE_URL}/en/industries/",
        "blog_dir": Path("en/blog"),
        "blog_url_prefix": f"{BASE_URL}/en/blog",
        "persona": (
            "You are a local SEO, retail UX, and customer retention specialist writing in clear, natural English. "
            "Tool: Spin To Keep (in-store QR code gamification: spin-the-wheel, digital slot machine, scratch cards, prize draws) "
            "to grow Google Business Profile (Google Maps) reviews, social followers, and opt-in CRM contacts (CSV export for email/SMS). "
            "Mention that leaving a Google review remains optional to stay compliant with Google policies (no review gating). "
            "For healthcare clinics, keep rewards ethical and compliant with medical advertising guidelines. "
            "Pricing: 7-day free trial, then €9.90/month (~$11/mo), cancel anytime."
        ),
        "ui": {
            "home": "Home",
            "sectors": "Industries",
            "try_free": "Start 7-day free trial",
            "cta_main": "Create my custom QR game in 1 minute",
            "trial_badge": "⭐ 7-day free trial • Then €9.90/mo (~$11), cancel anytime",
            "prize_title": "🎁 High-Margin Wheel Setup",
            "prize_sub": "Prizes calibrated to protect your margins and bring customers back:",
            "placement": "Best QR code placement:",
            "script": "1-sentence staff script:",
            "faq": "Frequently Asked Questions",
            "related": "Guides & other industries",
            "takeaways": "Key Takeaways",
        },
    },
}

# --- Schémas Pydantic ---
class WheelPrize(BaseModel):
    label: str = Field(description="Lot réaliste avec 1 émoji au début (max 28 caractères)")
    probability_tag: str = Field(description="Probabilité conseillée ex: 50%, 30%, 15%, 5% (total 100%)")

class FAQItem(BaseModel):
    question: str
    answer: str

class BlogSection(BaseModel):
    heading_h2: str
    paragraph_1: str
    paragraph_2: str

class StandaloneBlogArticle(BaseModel):
    blog_slug: str = Field(description="Slug URL court sans accent avec tirets dans la langue cible")
    blog_seo_title: str = Field(description="Balise Title SEO (50-60 caractères)")
    blog_seo_desc: str = Field(description="Meta description (140-155 caractères)")
    article_h1: str
    article_intro: str
    key_takeaways: list[str] = Field(min_length=3, max_length=4)
    sections: list[BlogSection] = Field(min_length=4, max_length=5)
    cta_box_title: str
    cta_box_text: str
    landing_anchor_text: str

class MarketClusterPackage(StandaloneBlogArticle):
    localized_niche_name: str = Field(description="Nom naturel du métier dans la langue cible")
    landing_slug: str = Field(description="Slug URL court du métier sans accent avec tirets dans la langue cible")
    landing_seo_title: str = Field(description="Balise Title SEO Landing Page (50-60 caractères)")
    landing_seo_desc: str = Field(description="Meta description Landing Page (140-155 caractères)")
    hero_h1: str
    hero_sub: str
    problematique_h2: str
    problematique_p1: str
    problematique_p2: str
    benefits_h2: str
    icon_1: str = Field(description="Un seul émoji")
    benefit_1_title: str
    benefit_1_desc: str
    icon_2: str = Field(description="Un seul émoji")
    benefit_2_title: str
    benefit_2_desc: str
    icon_3: str = Field(description="Un seul émoji")
    benefit_3_title: str
    benefit_3_desc: str
    cas_usage_h2: str
    cas_usage_desc: str
    placement_conseil: str
    script_equipe: str
    prizes: list[WheelPrize] = Field(min_length=4, max_length=4)
    faqs: list[FAQItem] = Field(min_length=4, max_length=4)

def generate_with_retry(prompt: str, system_instruction: str, schema, temperature: float = 0.55, max_retries: int = 5):
    """Appelle Gemini avec réessais automatiques en cas de pic de charge (503 / 429)."""
    for attempt in range(1, max_retries + 1):
        try:
            resp = client.models.generate_content(
                model=MODEL_NAME,
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=system_instruction,
                    response_mime_type="application/json",
                    response_schema=schema,
                    temperature=temperature,
                ),
            )
            return resp.parsed
        except Exception as exc:
            err_str = str(exc)
            is_retryable = any(code in err_str for code in ("503", "429", "UNAVAILABLE", "RESOURCE_EXHAUSTED", "overloaded"))
            if is_retryable and attempt < max_retries:
                wait_sec = 15 * attempt
                print(f"  [Tentative {attempt}/{max_retries}] Pic de charge Gemini ({err_str[:80]}...). Nouvel essai dans {wait_sec}s...")
                time.sleep(wait_sec)
            else:
                raise

def slugify(text: str) -> str:
    norm = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", "-", norm.lower()).strip("-")

def esc(val: str) -> str:
    return html.escape(str(val), quote=True)

def load_state() -> dict:
    if STATE_FILE.exists():
        st = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        st.setdefault("completed_fr_niches", [])
        st.setdefault("clusters", [])
        st.setdefault("extra_blogs", [])
        st.setdefault("blog_counter", 0)
        return st
    return {"completed_fr_niches": [], "clusters": [], "extra_blogs": [], "blog_counter": 0}

def build_hreflang(urls_by_lang: dict[str, str]) -> str:
    tags = [
        f'<link rel="alternate" hreflang="{MARKETS[lg]["hreflang"]}" href="{url}">'
        for lg, url in urls_by_lang.items()
    ]
    tags.append(f'<link rel="alternate" hreflang="x-default" href="{urls_by_lang.get("en", urls_by_lang["fr"])}">')
    return "\n    ".join(tags)

def render_blog_file(lang: str, art: StandaloneBlogArticle, niche_name: str, landing_url: str, blog_urls: dict[str, str], today_str: str):
    mkt = MARKETS[lang]
    ui = mkt["ui"]
    blog_tpl = Path("blog_template.html").read_text(encoding="utf-8")

    takeaways_html = "\n".join(f"<li>{esc(t)}</li>" for t in art.key_takeaways)
    sections_html = "\n".join(
        f"<h2>{esc(s.heading_h2)}</h2><p>{esc(s.paragraph_1)}</p><p>{esc(s.paragraph_2)}</p>"
        for s in art.sections
    )
    blog_schema = {
        "@context": "https://schema.org",
        "@type": "Article",
        "headline": art.article_h1,
        "description": art.blog_seo_desc,
        "datePublished": today_str,
        "inLanguage": mkt["html_lang"],
        "author": {"@type": "Organization", "name": "Spin To Keep"},
    }
    b_html = blog_tpl
    b_vars = {
        "LANG": mkt["html_lang"],
        "ROBOTS_META": "index, follow, max-image-preview:large",
        "SEO_TITLE": esc(art.blog_seo_title),
        "SEO_DESC": esc(art.blog_seo_desc),
        "CANONICAL_URL": blog_urls[lang],
        "HREFLANG_TAGS": build_hreflang(blog_urls),
        "JSON_LD_SCHEMA": f'<script type="application/ld+json">{json.dumps(blog_schema, ensure_ascii=False)}</script>',
        "HOME_URL": mkt["home_url"],
        "BLOG_INDEX_URL": f"{mkt['blog_url_prefix']}/",
        "CTA_URL": mkt["cta_url"],
        "LANDING_URL": landing_url,
        "LANDING_ANCHOR": esc(art.landing_anchor_text),
        "NICHE_NAME": esc(niche_name),
        "PUBLISHED_DATE": today_str,
        "ARTICLE_H1": esc(art.article_h1),
        "ARTICLE_INTRO": esc(art.article_intro),
        "TAKEAWAYS_HTML": takeaways_html,
        "SECTIONS_HTML": sections_html,
        "CTA_BOX_TITLE": esc(art.cta_box_title),
        "CTA_BOX_TEXT": esc(art.cta_box_text),
        "UI_HOME": ui["home"],
        "UI_TRY_FREE": ui["try_free"],
        "UI_TAKEAWAYS_TITLE": ui["takeaways"],
    }
    for k, v in b_vars.items():
        b_html = b_html.replace("{{" + k + "}}", v)

    b_dir = mkt["blog_dir"] / art.blog_slug
    b_dir.mkdir(parents=True, exist_ok=True)
    (b_dir / "index.html").write_text(b_html, encoding="utf-8")

def update_hub_page(folder: Path, title: str, home_url: str, links: list[tuple[str, str]]):
    folder.mkdir(parents=True, exist_ok=True)
    unique_links = list(dict.fromkeys(links))
    items = "\n".join(
        f'<li style="margin:.7rem 0;"><a href="{u}" style="color:#2B2D2F;font-weight:700;text-decoration:none;border-bottom:2px solid #6D4DE0;">{esc(lbl)}</a></li>'
        for lbl, u in reversed(unique_links)
    )
    html_hub = f"""<!DOCTYPE html>
<html><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="index, follow">
<title>{esc(title)} | Spin To Keep</title>
<link href="https://fonts.googleapis.com/css2?family=Londrina+Solid:wght@900&family=Outfit:wght@500;700&display=swap" rel="stylesheet">
</head><body style="margin:0;font-family:'Outfit',sans-serif;background:#F7F6FC;color:#2B2D2F;padding:2rem 1.2rem;">
<div style="max-width:860px;margin:0 auto;background:#fff;border:4px solid #2B2D2F;border-radius:28px;box-shadow:8px 8px 0 #2B2D2F;padding:2rem;">
<p><a href="{home_url}" style="color:#6D4DE0;font-weight:700;text-decoration:none;">← Spin To Keep</a></p>
<h1 style="font-family:'Londrina Solid',sans-serif;text-transform:uppercase;font-size:2.6rem;margin:.5rem 0 1.5rem;">{esc(title)}</h1>
<ul style="line-height:1.8;padding-left:1.2rem;">{items}</ul>
</div></body></html>"""
    (folder / "index.html").write_text(html_hub, encoding="utf-8")

def merge_into_sitemap(new_urls: list[str]):
    existing_urls = []
    if SITEMAP_FILE.exists():
        try:
            tree = ET.parse(SITEMAP_FILE)
            for elem in tree.getroot().iter():
                if elem.tag.endswith("loc") and elem.text:
                    u = elem.text.strip()
                    if "seo_template.html" not in u and "blog_template.html" not in u:
                        existing_urls.append(u)
        except Exception as exc:
            print(f"Lecture sitemap existant : {exc}")

    if not existing_urls:
        existing_urls = [f"{BASE_URL}/", f"{BASE_URL}/pt", f"{BASE_URL}/en"]

    merged = list(dict.fromkeys(existing_urls + new_urls))
    today = date.today().isoformat()
    rows = "\n".join(f"  <url><loc>{u}</loc><lastmod>{today}</lastmod></url>" for u in merged)
    xml = f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{rows}\n</urlset>\n'
    SITEMAP_FILE.write_text(xml, encoding="utf-8")

def run_phase1_cluster(state: dict, niche_fr: str, today_str: str) -> list[str]:
    """Génère 1 Landing Page Métier + 1 Article de Blog par langue (2 pages/jour/langue = 6 pages)."""
    print(f"=== Phase 1 : Cluster Métier + Blog (FR / PT-BR / EN) pour {niche_fr} ===")
    packages: dict[str, MarketClusterPackage] = {}
    landing_urls: dict[str, str] = {}
    blog_urls: dict[str, str] = {}

    for lang, mkt in MARKETS.items():
        prompt = f"""
        Métier cible (source FR) : "{niche_fr}".
        Génère dans la langue '{mkt['html_lang']}' :
        1) Une Landing Page de conversion dédiée à ce métier.
        2) Un Article de Blog pratique ultra-concret pour ce même métier (astuces terrain, exemples chiffrés, lots adaptés aux marges, collecte d'avis Google & CRM).
        Aucune phrase copiée-collée entre la Landing Page et l'Article.
        """
        pkg: MarketClusterPackage = generate_with_retry(
            prompt=prompt,
            system_instruction=mkt["persona"],
            schema=MarketClusterPackage,
            temperature=0.55,
        )
        l_slug = slugify(niche_fr) if lang == "fr" else slugify(pkg.landing_slug)
        b_slug = slugify(pkg.blog_slug)
        if b_slug == l_slug or (mkt["blog_dir"] / b_slug).exists():
            b_slug = f"{b_slug}-{len(state['clusters']) + 1}"

        pkg.landing_slug = l_slug
        pkg.blog_slug = b_slug
        packages[lang] = pkg
        landing_urls[lang] = f"{mkt['landing_url_prefix']}/{l_slug}/"
        blog_urls[lang] = f"{mkt['blog_url_prefix']}/{b_slug}/"
        time.sleep(2)  # Petite pause entre chaque langue pour lisser les appels API

    landing_tpl = Path("seo_template.html").read_text(encoding="utf-8")
    created_urls = []

    for lang, mkt in MARKETS.items():
        pkg = packages[lang]
        ui = mkt["ui"]

        prizes_html = "\n".join(
            f'<li class="prize-item"><span>{esc(p.label)}</span><span class="prize-prob">{esc(p.probability_tag)}</span></li>'
            for p in pkg.prizes
        )
        faq_html = "\n".join(
            f'<details class="faq-item"><summary>{esc(f.question)}</summary><p>{esc(f.answer)}</p></details>'
            for f in pkg.faqs
        )
        related_links = [f'<a class="related-pill" href="{blog_urls[lang]}">📘 {esc(pkg.article_h1)}</a>']
        for prev in state["clusters"][-4:]:
            if lang in prev:
                related_links.append(
                    f'<a class="related-pill" href="{prev[lang]["landing_url"]}">{esc(prev[lang]["name"])}</a>'
                )

        lp_schema = {
            "@context": "https://schema.org",
            "@graph": [
                {
                    "@type": "BreadcrumbList",
                    "itemListElement": [
                        {"@type": "ListItem", "position": 1, "name": ui["home"], "item": mkt["home_url"]},
                        {"@type": "ListItem", "position": 2, "name": ui["sectors"], "item": mkt["sectors_index_url"]},
                        {"@type": "ListItem", "position": 3, "name": pkg.localized_niche_name, "item": landing_urls[lang]},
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

        lp_html = landing_tpl
        lp_vars = {
            "LANG": mkt["html_lang"],
            "ROBOTS_META": "index, follow, max-image-preview:large",
            "SEO_TITLE": esc(pkg.landing_seo_title),
            "SEO_DESC": esc(pkg.landing_seo_desc),
            "CANONICAL_URL": landing_urls[lang],
            "HREFLANG_TAGS": build_hreflang(landing_urls),
            "JSON_LD_SCHEMA": f'<script type="application/ld+json">{json.dumps(lp_schema, ensure_ascii=False)}</script>',
            "HOME_URL": mkt["home_url"],
            "CTA_URL": mkt["cta_url"],
            "SECTORS_INDEX_URL": mkt["sectors_index_url"],
            "BLOG_INDEX_URL": f"{mkt['blog_url_prefix']}/",
            "NICHE_NAME": esc(pkg.localized_niche_name),
            "HERO_H1": esc(pkg.hero_h1),
            "HERO_SUB": esc(pkg.hero_sub),
            "PRIZES_HTML": prizes_html,
            "SEO_H2_PROBLEMATIQUE": esc(pkg.problematique_h2),
            "SEO_P_PROBLEMATIQUE_1": esc(pkg.problematique_p1),
            "SEO_P_PROBLEMATIQUE_2": esc(pkg.problematique_p2),
            "BENEFITS_H2": esc(pkg.benefits_h2),
            "ICON_1": esc(pkg.icon_1),
            "BENEFIT_1_TITLE": esc(pkg.benefit_1_title),
            "BENEFIT_1_DESC": esc(pkg.benefit_1_desc),
            "ICON_2": esc(pkg.icon_2),
            "BENEFIT_2_TITLE": esc(pkg.benefit_2_title),
            "BENEFIT_2_DESC": esc(pkg.benefit_2_desc),
            "ICON_3": esc(pkg.icon_3),
            "BENEFIT_3_TITLE": esc(pkg.benefit_3_title),
            "BENEFIT_3_DESC": esc(pkg.benefit_3_desc),
            "CAS_USAGE_H2": esc(pkg.cas_usage_h2),
            "CAS_USAGE_DESC": esc(pkg.cas_usage_desc),
            "PLACEMENT_CONSEIL": esc(pkg.placement_conseil),
            "SCRIPT_EQUIPE": esc(pkg.script_equipe),
            "FAQ_HTML": faq_html,
            "RELATED_LINKS_HTML": "\n".join(related_links),
            "UI_HOME": ui["home"],
            "UI_SECTORS": ui["sectors"],
            "UI_TRY_FREE": ui["try_free"],
            "UI_CTA_MAIN": ui["cta_main"],
            "UI_TRIAL_BADGE": ui["trial_badge"],
            "UI_PRIZE_TITLE": ui["prize_title"],
            "UI_PRIZE_SUB": ui["prize_sub"],
            "UI_PLACEMENT": ui["placement"],
            "UI_SCRIPT": ui["script"],
            "UI_FAQ": ui["faq"],
            "UI_RELATED": ui["related"],
        }
        for k, v in lp_vars.items():
            lp_html = lp_html.replace("{{" + k + "}}", v)

        lp_dir = mkt["landing_base_dir"] / pkg.landing_slug
        lp_dir.mkdir(parents=True, exist_ok=True)
        (lp_dir / "index.html").write_text(lp_html, encoding="utf-8")

        render_blog_file(lang, pkg, pkg.localized_niche_name, landing_urls[lang], blog_urls, today_str)
        created_urls.extend([landing_urls[lang], blog_urls[lang]])
        print(f"  [{lang.upper()}] Créé : {landing_urls[lang]} + {blog_urls[lang]}")

    state["completed_fr_niches"].append(niche_fr)
    state["clusters"].append({
        lang: {
            "name": packages[lang].localized_niche_name,
            "landing_url": landing_urls[lang],
            "blog_title": packages[lang].article_h1,
            "blog_url": blog_urls[lang],
        }
        for lang in MARKETS
    })
    return created_urls

def run_phase2_continuous_blogs(state: dict, today_str: str) -> list[str]:
    """Une fois les 55 métiers créés : génère 2 nouveaux articles de blog inédits par langue chaque jour."""
    print("=== Phase 2 : Mode Blog Continu (2 nouveaux articles/langue = 6 articles) ===")
    created_urls = []
    total_clusters = len(state["clusters"])

    for _ in range(2):
        idx = state["blog_counter"]
        target_cluster = state["clusters"][idx % total_clusters]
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
            Angle éditorial précis à traiter aujourd'hui : "{angle}".
            Rédige un guide de blog inédit, approfondi et actionnable dans la langue '{mkt['html_lang']}'.
            Ne répète aucun de ces sujets déjà traités : {existing_titles[-10:]}.
            """
            art: StandaloneBlogArticle = generate_with_retry(
                prompt=prompt,
                system_instruction=mkt["persona"],
                schema=StandaloneBlogArticle,
                temperature=0.65,
            )
            b_slug = slugify(art.blog_slug)
            if (mkt["blog_dir"] / b_slug).exists():
                b_slug = f"{b_slug}-{state['blog_counter']}"
            art.blog_slug = b_slug
            articles[lang] = art
            blog_urls[lang] = f"{mkt['blog_url_prefix']}/{b_slug}/"
            time.sleep(2)

        record = {}
        for lang, mkt in MARKETS.items():
            niche_info = target_cluster[lang]
            art = articles[lang]
            render_blog_file(lang, art, niche_info["name"], niche_info["landing_url"], blog_urls, today_str)
            created_urls.append(blog_urls[lang])
            record[lang] = {"blog_title": art.article_h1, "blog_url": blog_urls[lang]}
            print(f"  [{lang.upper()}] Nouvel article : {blog_urls[lang]}")

        state["extra_blogs"].append(record)

    return created_urls

def main():
    state = load_state()
    today_str = date.today().isoformat()
    pending = [n for n in NICHES_FR if n not in state["completed_fr_niches"]]

    if pending:
        newly_created_urls = run_phase1_cluster(state, pending[0], today_str)
    else:
        newly_created_urls = run_phase2_continuous_blogs(state, today_str)

    STATE_FILE.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")

    # Mise à jour des 6 pages Hubs (/metiers/, /blog/, /pt/segmentos/, /pt/blog/, /en/industries/, /en/blog/)
    for lang, mkt in MARKETS.items():
        lp_links = [(c[lang]["name"], c[lang]["landing_url"]) for c in state["clusters"] if lang in c]
        bl_links = [(c[lang]["blog_title"], c[lang]["blog_url"]) for c in state["clusters"] if lang in c]
        bl_links += [(b[lang]["blog_title"], b[lang]["blog_url"]) for b in state["extra_blogs"] if lang in b]

        update_hub_page(mkt["sectors_index_dir"], mkt["ui"]["sectors"], mkt["home_url"], lp_links)
        update_hub_page(mkt["blog_dir"], "Blog Spin To Keep", mkt["home_url"], bl_links)
        newly_created_urls.extend([mkt["sectors_index_url"], f"{mkt['blog_url_prefix']}/"])

    merge_into_sitemap(newly_created_urls)
    print("Terminé ! Hubs et sitemap.xml mis à jour.")

if __name__ == "__main__":
    main()

import os
import re
import sys
import json
import html
import subprocess
import urllib.parse
import xml.etree.ElementTree as ET
from pathlib import Path
from datetime import date

DEFAULT_HOST = "www.spintokeep.com"
KNOWN_HOSTS = {"spintokeep.com", "www.spintokeep.com"}

STATE_FILE = Path("generated_state.json")
SITEMAP_FILE = Path("sitemap.xml")
TMP_INDEXNOW_QUEUE = Path("/tmp/spintokeep_indexnow_urls.json")

BRIDGE_START = "<!-- STK-SEO-BRIDGE-START -->"
BRIDGE_END = "<!-- STK-SEO-BRIDGE-END -->"
LEGACY_MESH_START = "<!-- STK-LEGACY-MESH-START -->"
LEGACY_MESH_END = "<!-- STK-LEGACY-MESH-END -->"

PROTECTED_LANG_DIRS = {
    "ar", "bn", "de", "en", "es", "fr", "hi", "it", "ja", "ko",
    "nl", "pl", "pt", "pt-br", "ru", "tr", "uk", "vi", "zh",
}
EXCLUDED_SCAN_DIRS = {"test", "tests", "tmp", "node_modules", "scripts"}
EXCLUDED_ROOT_HTML = {
    "seo_template.html",
    "blog_template.html",
    "404.html",
    "benchmark.html",
    "flipper.html",
}

PRETTY_FR_LABELS = {
    "boulangerie": "Boulangerie",
    "restaurant": "Restaurant",
    "coiffeur": "Coiffeur",
    "barbier": "Barbier",
    "pizzeria-a-emporter": "Pizzeria à emporter",
    "institut-de-beaute": "Institut de beauté",
    "bar-a-ongles": "Bar à ongles",
    "kebab-et-restauration-rapide": "Kebab & restauration rapide",
    "salle-de-sport": "Salle de sport",
    "garage-automobile": "Garage automobile",
    "fleuriste": "Fleuriste",
    "boutique-de-bubble-tea": "Bubble Tea",
    "salon-de-tatouage-et-piercing": "Tatouage & piercing",
    "centre-d-epilation-laser": "Épilation laser",
    "caviste": "Caviste",
    "magasin-de-cbd": "Magasin de CBD",
    "boutique-de-cigarette-electronique": "Cigarette électronique",
    "opticien": "Opticien",
    "hotel-et-chambre-d-hotes": "Hôtel & chambre d'hôtes",
    "bijouterie": "Bijouterie",
    "agence-immobiliere": "Agence immobilière",
    "toiletteur-canin": "Toiletteur canin",
    "station-de-lavage-auto": "Lavage auto",
    "specialiste-pneu": "Spécialiste pneu",
    "centre-pare-brise": "Centre pare-brise",
    "reparation-de-smartphone": "Réparation smartphone",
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
    "spa-et-thalasso": "Spa & Thalasso",
    "studio-de-yoga-et-pilates": "Yoga & Pilates",
    "karting-indoor": "Karting indoor",
    "camping": "Camping",
    "auto-ecole": "Auto-école",
    "animalerie": "Animalerie",
    "laverie-automatique": "Laverie automatique",
    "cordonnier-et-cle-minute": "Cordonnier & clé minute",
    "cuisiniste": "Cuisiniste",
    "pisciniste": "Pisciniste",
    "magasin-de-meubles": "Magasin de meubles",
    "paysagiste": "Paysagiste",
    "installateur-de-climatisation": "Climatisation",
    "constructeur-de-maisons": "Constructeur de maisons",
    "concessionnaire-moto": "Concessionnaire moto",
    "centre-de-controle-technique": "Contrôle technique",
    "centre-de-cryotherapie": "Cryothérapie",
    "pharmacie": "Pharmacie",
    "centre-dentaire": "Centre dentaire",
    "osteopathe": "Ostéopathe",
    "kinesitherapeute": "Kinésithérapeute",
    "clinique-veterinaire": "Clinique vétérinaire",
    "laboratoire-d-analyses": "Laboratoire d'analyses",
    "centre-d-imagerie-medicale": "Imagerie médicale",
}


def detect_canonical_base(repo_root: Path) -> str:
    """Lit le fichier CNAME de GitHub Pages pour s'aligner sur le domaine exact servi en HTTP 200."""
    cname_file = repo_root / "CNAME"
    if cname_file.is_file():
        for line in cname_file.read_text(encoding="utf-8", errors="ignore").splitlines():
            host = line.strip().lower().replace("https://", "").replace("http://", "").strip("/")
            if host and host.endswith("spintokeep.com"):
                return f"https://{host}"
    return f"https://{DEFAULT_HOST}"


def is_lang_dir_name(name: str) -> bool:
    low = name.lower()
    return low in PROTECTED_LANG_DIRS or bool(re.match(r"^[a-z]{2}(-[a-z]{2,4})?$", low))


def is_core_homepage(rel_parts: tuple[str, ...]) -> bool:
    if rel_parts == ("index.html",):
        return True
    if len(rel_parts) == 2 and rel_parts[1].lower() == "index.html" and is_lang_dir_name(rel_parts[0]):
        return True
    return False


def mask_sensitive_blocks(html_text: str) -> tuple[str, list[str]]:
    """Isole les blocs <script>, <style>, <svg> et les commentaires hors balises de maillage."""
    vault: list[str] = []

    def _store(match: re.Match) -> str:
        raw = match.group(0)
        if raw.startswith("<!--") and any(
            k in raw for k in ("STK-SEO-BRIDGE", "STK-LEGACY-MESH", "MESH-START", "MESH-END")
        ):
            return raw
        idx = len(vault)
        vault.append(raw)
        return f"@@__STK_VAULT_{idx}__@@"

    combined = re.compile(
        r"<script\b[\s\S]*?</script>"
        r"|<style\b[\s\S]*?</style>"
        r"|<svg\b[\s\S]*?</svg>"
        r"|<!--[\s\S]*?-->",
        flags=re.IGNORECASE,
    )
    return combined.sub(_store, html_text), vault


def unmask_sensitive_blocks(masked_text: str, vault: list[str]) -> str:
    return re.sub(r"@@__STK_VAULT_(\d+)__@@", lambda m: vault[int(m.group(1))], masked_text)


def verify_core_homepage_integrity(
    before: str,
    after: str,
    file_label: str,
    inserted_canonical_line: str | None,
) -> tuple[bool, str]:
    """
    Verrou d'intégrité sur index.html et <lang>/index.html :
    1) Vérifie que les blocs <script>, <style> et <svg> sont identiques octet par octet.
    2) Vérifie que le squelette HTML et le texte visible hors URLs et bandeau SEO sont intacts.
    """
    for tag in ("script", "style", "svg"):
        pat = re.compile(rf"<{tag}\b[\s\S]*?</{tag}>", flags=re.IGNORECASE)
        if pat.findall(before) != pat.findall(after):
            return False, f"{file_label}: modification détectée dans <{tag}>"

    def _skeleton(s: str, drop_inserted_can: bool) -> str:
        s = re.sub(rf"{re.escape(BRIDGE_START)}[\s\S]*?{re.escape(BRIDGE_END)}\r?\n?", "", s)
        if drop_inserted_can and inserted_canonical_line:
            s = s.replace(inserted_canonical_line, "", 1)
        v: list[str] = []

        def _m(m: re.Match) -> str:
            v.append(m.group(0))
            return f"@@V{len(v) - 1}@@"

        s = re.sub(r"<script\b[\s\S]*?</script>|<style\b[\s\S]*?</style>|<svg\b[\s\S]*?</svg>", _m, s, flags=re.IGNORECASE)
        s = re.sub(
            r'(<(?:a|link)\b(?:[^>"\']|"[^"]*"|\'[^\']*\')*?(?<!-)\bhref=)(["\'])(?:(?!\2).)*\2',
            r'\1""',
            s,
            flags=re.IGNORECASE,
        )
        s = re.sub(
            r'(<meta\b(?:[^>"\']|"[^"]*"|\'[^\']*\')*?(?<!-)\bcontent=)(["\'])(?:(?!\2).)*\2',
            r'\1""',
            s,
            flags=re.IGNORECASE,
        )
        for idx, val in enumerate(v):
            s = s.replace(f"@@V{idx}@@", val)
        return s

    if _skeleton(before, False) != _skeleton(after, True):
        return False, f"{file_label}: le squelette HTML/texte hors attributs URL a changé"
    return True, "OK"


def atomic_write(path: Path, content: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(content, encoding="utf-8")
    tmp.replace(path)


def collect_metiers_slugs(repo_root: Path) -> list[str]:
    metiers_dir = repo_root / "metiers"
    if not metiers_dir.is_dir():
        return []
    return sorted(
        d.name.lower()
        for d in metiers_dir.iterdir()
        if d.is_dir() and (d / "index.html").is_file()
    )


def normalize_url_against_repo(
    raw_attr_val: str,
    source_file: Path,
    repo_root: Path,
    canonical_base: str,
    metiers_slugs: set[str],
    force_absolute: bool,
    is_core_page: bool,
    broken_accumulator: list[dict],
) -> tuple[str, bool]:
    stripped = raw_attr_val.strip()
    if not stripped or any(tok in stripped for tok in ("{{", "}}", "${", "<%")):
        return raw_attr_val, False
    low = stripped.lower()
    if low.startswith(("#", "?", "mailto:", "tel:", "sms:", "javascript:", "data:", "blob:", "whatsapp:")):
        return raw_attr_val, False

    unescaped = html.unescape(stripped)
    parts = urllib.parse.urlsplit(unescaped)

    if parts.scheme and parts.scheme.lower() not in ("http", "https"):
        return raw_attr_val, False

    host = parts.netloc.lower()
    if host and host not in KNOWN_HOSTS:
        return raw_attr_val, False

    is_abs = bool(host or parts.scheme)
    unquoted_path = urllib.parse.unquote(parts.path)

    if not unquoted_path and not is_abs:
        return raw_attr_val, False

    if is_abs or unquoted_path.startswith("/"):
        rel_clean = unquoted_path.lstrip("/")
        rel_path = Path(rel_clean) if rel_clean else Path(".")
    else:
        try:
            resolved = (source_file.parent / unquoted_path).resolve()
            rel_path = resolved.relative_to(repo_root.resolve())
        except Exception:
            return raw_attr_val, False

    rel_posix = "" if rel_path == Path(".") else rel_path.as_posix().strip("/")

    clean_web_path = None
    if rel_posix == "" or rel_posix.lower() == "index.html":
        clean_web_path = "/"
    elif rel_posix.lower().endswith("/index.html"):
        sub_dir = rel_posix[: -len("/index.html")].strip("/")
        if (repo_root / sub_dir / "index.html").is_file():
            clean_web_path = f"/{sub_dir}/"
        elif sub_dir.lower() in metiers_slugs:
            clean_web_path = f"/metiers/{sub_dir.lower()}/"
    elif (repo_root / rel_posix).is_dir() and (repo_root / rel_posix / "index.html").is_file():
        clean_web_path = f"/{rel_posix}/"
    elif (repo_root / rel_posix).is_file():
        clean_web_path = f"/{rel_posix}"
    elif (repo_root / f"{rel_posix}.html").is_file():
        clean_web_path = f"/{rel_posix}.html"
    elif rel_posix.lower() in metiers_slugs and (repo_root / "metiers" / rel_posix.lower() / "index.html").is_file():
        clean_web_path = f"/metiers/{rel_posix.lower()}/"

    if clean_web_path is None:
        broken_accumulator.append({
            "file": source_file.relative_to(repo_root).as_posix(),
            "href": unescaped,
        })
        if not is_core_page and not force_absolute:
            src_rel = source_file.relative_to(repo_root).as_posix()
            fallback_hub = "/pt/segmentos/" if src_rel.startswith("pt/") else ("/en/industries/" if src_rel.startswith("en/") else "/metiers/")
            return fallback_hub, True
        return raw_attr_val, False

    q_str = f"?{parts.query}" if parts.query else ""
    f_str = f"#{parts.fragment}" if parts.fragment else ""

    if force_absolute or is_abs:
        rebuilt_unescaped = f"{canonical_base}{clean_web_path}{q_str}{f_str}"
    else:
        rebuilt_unescaped = f"{clean_web_path}{q_str}{f_str}"

    rebuilt_attr = html.escape(rebuilt_unescaped, quote=True) if "&amp;" in raw_attr_val else rebuilt_unescaped
    return rebuilt_attr, (rebuilt_attr != raw_attr_val)


def expected_canonical_for_file(html_file: Path, repo_root: Path, canonical_base: str) -> str:
    rel_parts = html_file.relative_to(repo_root).parts
    if rel_parts == ("index.html",):
        return f"{canonical_base}/"
    if rel_parts[-1].lower() == "index.html":
        dir_slug = "/".join(rel_parts[:-1])
        return f"{canonical_base}/{dir_slug}/"
    return f"{canonical_base}/{'/'.join(rel_parts)}"


def patch_head_and_links(
    masked_html: str,
    html_file: Path,
    repo_root: Path,
    canonical_base: str,
    metiers_slugs: set[str],
    is_core_page: bool,
    stats: dict,
    broken_links: list[dict],
) -> tuple[str, str | None]:
    expected_can = expected_canonical_for_file(html_file, repo_root, canonical_base)
    inserted_can_line: str | None = None

    has_noindex = bool(
        re.search(
            r'<meta\b(?:[^>"\']|"[^"]*"|\'[^\']*\')*(?<!-)\bcontent=["\'][^"\']*noindex[^"\']*["\']',
            masked_html[:8000],
            flags=re.IGNORECASE,
        )
    )

    can_tag_re = re.compile(
        r'(<link\b(?:[^>"\']|"[^"]*"|\'[^\']*\')*(?<!-)\brel=["\']canonical["\'](?:[^>"\']|"[^"]*"|\'[^\']*\')*>)',
        flags=re.IGNORECASE,
    )
    if can_tag_re.search(masked_html):
        def _fix_can_tag(m: re.Match) -> str:
            tag = m.group(1)
            new_tag = re.sub(
                r'((?<!-)\bhref=(["\']))((?:(?!\2).)*)(\2)',
                lambda hm: f"{hm.group(1)}{expected_can}{hm.group(4)}",
                tag,
                count=1,
                flags=re.IGNORECASE,
            )
            if new_tag != tag:
                stats["canonicals_fixed"] += 1
            return new_tag

        masked_html = can_tag_re.sub(_fix_can_tag, masked_html, count=1)
    elif not has_noindex and "</head>" in masked_html.lower():
        inserted_can_line = f'    <link rel="canonical" href="{expected_can}">\n'
        masked_html = re.sub(
            r"(</head>)",
            lambda m: inserted_can_line + m.group(1),
            masked_html,
            count=1,
            flags=re.IGNORECASE,
        )
        stats["canonicals_fixed"] += 1

    hreflang_tag_re = re.compile(
        r'(<link\b(?:[^>"\']|"[^"]*"|\'[^\']*\')*(?<!-)\bhreflang=["\'][^"\']+["\'](?:[^>"\']|"[^"]*"|\'[^\']*\')*>)',
        flags=re.IGNORECASE,
    )

    def _fix_hreflang_tag(m: re.Match) -> str:
        tag = m.group(1)

        def _repl_href(hm: re.Match) -> str:
            new_u, chg = normalize_url_against_repo(
                hm.group(3), html_file, repo_root, canonical_base, metiers_slugs,
                force_absolute=True, is_core_page=is_core_page, broken_accumulator=broken_links,
            )
            if chg:
                stats["hreflangs_fixed"] += 1
            return f"{hm.group(1)}{new_u}{hm.group(4)}"

        return re.sub(r'((?<!-)\bhref=(["\']))((?:(?!\2).)*)(\2)', _repl_href, tag, count=1, flags=re.IGNORECASE)

    masked_html = hreflang_tag_re.sub(_fix_hreflang_tag, masked_html)

    og_url_re = re.compile(
        r'(<meta\b(?:[^>"\']|"[^"]*"|\'[^\']*\')*(?<!-)\bproperty=["\']og:url["\'](?:[^>"\']|"[^"]*"|\'[^\']*\')*>)',
        flags=re.IGNORECASE,
    )

    def _fix_og_url(m: re.Match) -> str:
        tag = m.group(1)
        new_tag = re.sub(
            r'((?<!-)\bcontent=(["\']))((?:(?!\2).)*)(\2)',
            lambda cm: f"{cm.group(1)}{expected_can}{cm.group(4)}",
            tag,
            count=1,
            flags=re.IGNORECASE,
        )
        if new_tag != tag:
            stats["og_urls_fixed"] += 1
        return new_tag

    masked_html = og_url_re.sub(_fix_og_url, masked_html)

    a_tag_re = re.compile(r'(<a\b(?:[^>"\']|"[^"]*"|\'[^\']*\')*>)', flags=re.IGNORECASE)

    def _fix_a_tag(m: re.Match) -> str:
        tag = m.group(1)

        def _repl_a_href(hm: re.Match) -> str:
            new_u, chg = normalize_url_against_repo(
                hm.group(3), html_file, repo_root, canonical_base, metiers_slugs,
                force_absolute=False, is_core_page=is_core_page, broken_accumulator=broken_links,
            )
            if chg:
                stats["links_fixed"] += 1
            return f"{hm.group(1)}{new_u}{hm.group(4)}"

        return re.sub(r'((?<!-)\bhref=(["\']))((?:(?!\2).)*)(\2)', _repl_a_href, tag, count=1, flags=re.IGNORECASE)

    masked_html = a_tag_re.sub(_fix_a_tag, masked_html)
    return masked_html, inserted_can_line


def get_page_short_title(index_file: Path, slug: str) -> str:
    if slug in PRETTY_FR_LABELS:
        return PRETTY_FR_LABELS[slug]
    chunk = index_file.read_text(encoding="utf-8", errors="ignore")[:5000]
    m_h1 = re.search(r"<h1[^>]*>([\s\S]*?)</h1>", chunk, flags=re.IGNORECASE)
    if m_h1:
        txt = re.sub(r"<[^>]+>", "", m_h1.group(1))
        txt = re.sub(r"\s+", " ", html.unescape(txt)).strip()
        if txt:
            return txt[:48] + ("…" if len(txt) > 48 else "")
    return slug.replace("-", " ").capitalize()


def build_homepage_crawl_bridge(lang_code: str, repo_root: Path, state: dict) -> str:
    cfg = {
        "fr": {
            "aria": "Secteurs d'activité et guides SEO local",
            "heading": "Solutions QR Code par métier & Guides pratiques",
            "hub_sectors": ("📂 Tous les métiers", "/metiers/"),
            "hub_blog": ("📘 Blog & Guides pratiques", "/blog/"),
            "sectors_dir": repo_root / "metiers",
            "sectors_prefix": "/metiers",
        },
        "pt": {
            "aria": "Segmentos atendidos e guias práticos",
            "heading": "Soluções por segmento & Guias de fidelização",
            "hub_sectors": ("📂 Todos os segmentos", "/pt/segmentos/"),
            "hub_blog": ("📘 Blog & Guias práticos", "/pt/blog/"),
            "sectors_dir": repo_root / "pt" / "segmentos",
            "sectors_prefix": "/pt/segmentos",
        },
        "en": {
            "aria": "Industries served and practical guides",
            "heading": "Solutions by Industry & Local SEO Playbooks",
            "hub_sectors": ("📂 All Industries", "/en/industries/"),
            "hub_blog": ("📘 Blog & Practical Guides", "/en/blog/"),
            "sectors_dir": repo_root / "en" / "industries",
            "sectors_prefix": "/en/industries",
        },
    }[lang_code]

    pills: list[tuple[str, str, bool]] = []
    seen_paths: set[str] = set()

    for hub_lbl, hub_p in (cfg["hub_sectors"], cfg["hub_blog"]):
        if (repo_root / hub_p.strip("/") / "index.html").is_file():
            pills.append((hub_lbl, hub_p, True))
            seen_paths.add(hub_p)

    for c in reversed(state.get("clusters", [])):
        info = c.get(lang_code)
        if not info:
            continue
        lp_path = urllib.parse.urlsplit(info.get("landing_url", "")).path
        if lp_path and lp_path not in seen_paths and (repo_root / lp_path.strip("/") / "index.html").is_file():
            pills.append((info.get("name", lp_path.strip("/")), lp_path, False))
            seen_paths.add(lp_path)
        if len(pills) >= 12:
            break

    if len(pills) < 14 and cfg["sectors_dir"].is_dir():
        for sub in sorted(cfg["sectors_dir"].iterdir()):
            if not sub.is_dir() or not (sub / "index.html").is_file():
                continue
            p = f"{cfg['sectors_prefix']}/{sub.name}/"
            if p not in seen_paths:
                pills.append((get_page_short_title(sub / "index.html", sub.name.lower()), p, False))
                seen_paths.add(p)
            if len(pills) >= 14:
                break

    blog_count = 0
    for c in reversed(state.get("clusters", [])):
        info = c.get(lang_code)
        if not info:
            continue
        bp_path = urllib.parse.urlsplit(info.get("blog_url", "")).path
        if bp_path and bp_path not in seen_paths and (repo_root / bp_path.strip("/") / "index.html").is_file():
            short_b = info.get("blog_title", "")[:44] + ("…" if len(info.get("blog_title", "")) > 44 else "")
            pills.append((f"📘 {short_b}", bp_path, False))
            seen_paths.add(bp_path)
            blog_count += 1
        if blog_count >= 3:
            break

    if not pills:
        return ""

    links_html = []
    for label, href_path, is_hub in pills:
        bg = "#F8E4A3" if is_hub else "#FFFFFF"
        fw = "800" if is_hub else "600"
        links_html.append(
            f'<a href="{href_path}" style="display:inline-block;background:{bg};color:#2B2D2F;'
            f'text-decoration:none;font-weight:{fw};font-size:12.5px;line-height:1.3;padding:6px 12px;'
            f'border:1.5px solid #2B2D2F;border-radius:999px;">{html.escape(label)}</a>'
        )

    joined_links = "\n      ".join(links_html)
    return (
        f"{BRIDGE_START}\n"
        f'<aside id="stk-seo-crawl-bridge" aria-label="{html.escape(cfg["aria"])}" '
        f'style="box-sizing:border-box;width:100%;background:#F7F6FC;color:#2B2D2F;'
        f'border-top:2px solid #2B2D2F;padding:18px 16px;font-family:Outfit,system-ui,-apple-system,sans-serif;">\n'
        f'  <div style="max-width:1100px;margin:0 auto;text-align:center;">\n'
        f'    <div style="font-size:12px;font-weight:800;text-transform:uppercase;letter-spacing:.5px;'
        f'margin-bottom:10px;color:#2B2D2F;opacity:.85;">{html.escape(cfg["heading"])}</div>\n'
        f'    <div style="display:flex;flex-wrap:wrap;gap:7px;justify-content:center;align-items:center;">\n'
        f'      {joined_links}\n'
        f'    </div>\n'
        f'  </div>\n'
        f'</aside>\n'
        f"{BRIDGE_END}"
    )


def inject_or_update_block_before_footer(masked_html: str, start_marker: str, end_marker: str, new_block: str) -> str:
    if not new_block:
        return masked_html
    if start_marker in masked_html and end_marker in masked_html:
        pattern = re.compile(rf"{re.escape(start_marker)}[\s\S]*?{re.escape(end_marker)}")
        return pattern.sub(lambda _: new_block, masked_html, count=1)

    m_footer = re.search(r"<footer\b", masked_html, flags=re.IGNORECASE)
    if m_footer:
        pos = m_footer.start()
        return masked_html[:pos] + new_block + "\n" + masked_html[pos:]

    m_body_end = re.search(r"</body>", masked_html, flags=re.IGNORECASE)
    if m_body_end:
        pos = m_body_end.start()
        return masked_html[:pos] + new_block + "\n" + masked_html[pos:]

    return masked_html


def inject_legacy_metier_mesh(masked_html: str, slug: str, all_slugs: list[str], repo_root: Path) -> str:
    if 'id="demo-wheel"' in masked_html or "<!-- MESH-START -->" in masked_html:
        return masked_html

    masked_html = re.sub(
        r'(<meta\b(?:[^>"\']|"[^"]*"|\'[^\']*\')*(?<!-)\bname=["\']robots["\'](?:[^>"\']|"[^"]*"|\'[^\']*\')*(?<!-)\bcontent=["\'])noindex[^"\']*(["\'])',
        r"\g<1>index, follow, max-image-preview:large\2",
        masked_html,
        flags=re.IGNORECASE,
    )

    n = len(all_slugs)
    curr_idx = all_slugs.index(slug) if slug in all_slugs else 0
    neighbors = []
    for offset in (-2, -1, 1, 2, 3):
        if n > 1:
            nb = all_slugs[(curr_idx + offset) % n]
            if nb != slug and nb not in neighbors:
                neighbors.append(nb)

    pills = []
    if (repo_root / "metiers" / "index.html").is_file():
        pills.append(
            '<a href="/metiers/" style="display:inline-block;background:#F8E4A3;color:#2B2D2F;'
            'text-decoration:none;font-weight:800;font-size:13px;padding:7px 14px;border:2px solid #2B2D2F;'
            'border-radius:999px;">📂 Tous les métiers</a>'
        )
    if (repo_root / "blog" / "index.html").is_file():
        pills.append(
            '<a href="/blog/" style="display:inline-block;background:#E7E1FD;color:#2B2D2F;'
            'text-decoration:none;font-weight:800;font-size:13px;padding:7px 14px;border:2px solid #2B2D2F;'
            'border-radius:999px;">📘 Guides &amp; Blog SEO Local</a>'
        )

    for nb in neighbors:
        lbl = get_page_short_title(repo_root / "metiers" / nb / "index.html", nb)
        pills.append(
            f'<a href="/metiers/{nb}/" style="display:inline-block;background:#FFFFFF;color:#2B2D2F;'
            f'text-decoration:none;font-weight:700;font-size:13px;padding:7px 14px;border:2px solid #2B2D2F;'
            f'border-radius:999px;">🎰 {html.escape(lbl)}</a>'
        )

    block = (
        f"{LEGACY_MESH_START}\n"
        f'<section aria-label="Activités proches" style="box-sizing:border-box;width:100%;background:#F7F6FC;'
        f'border-top:2px solid #2B2D2F;padding:22px 16px;font-family:Outfit,system-ui,sans-serif;text-align:center;">\n'
        f'  <div style="max-width:980px;margin:0 auto;">\n'
        f'    <div style="font-weight:800;font-size:14px;margin-bottom:10px;color:#2B2D2F;">Découvrir d\'autres secteurs d\'activité Spin To Keep</div>\n'
        f'    <div style="display:flex;flex-wrap:wrap;gap:8px;justify-content:center;">{"".join(pills)}</div>\n'
        f'  </div>\n'
        f'</section>\n'
        f"{LEGACY_MESH_END}"
    )
    return inject_or_update_block_before_footer(masked_html, LEGACY_MESH_START, LEGACY_MESH_END, block)


def get_git_lastmod_map(repo_root: Path) -> dict[str, str]:
    dates: dict[str, str] = {}
    try:
        res = subprocess.run(
            ["git", "-c", "core.quotePath=false", "log", "--format=__DATE__%cs", "--name-only"],
            cwd=str(repo_root),
            capture_output=True,
            text=True,
            check=False,
            timeout=15,
        )
        curr_d = None
        for line in res.stdout.splitlines():
            s = line.strip()
            if not s:
                continue
            if s.startswith("__DATE__"):
                curr_d = s.replace("__DATE__", "").strip()
            elif curr_d and s not in dates:
                dates[s] = curr_d
    except Exception:
        pass
    return dates


def get_git_dirty_files(repo_root: Path) -> set[str]:
    """Détecte les fichiers fraîchement créés ou refondus par agent_seo.py avant le git commit."""
    dirty: set[str] = set()
    try:
        res = subprocess.run(
            ["git", "-c", "core.quotePath=false", "status", "--porcelain", "-uall"],
            cwd=str(repo_root),
            capture_output=True,
            text=True,
            check=False,
            timeout=10,
        )
        for line in res.stdout.splitlines():
            if len(line) > 3:
                path_part = line[3:].strip().split(" -> ")[-1].strip('"')
                dirty.add(path_part)
    except Exception:
        pass
    return dirty


def rebuild_clean_sitemap(repo_root: Path, canonical_base: str, modified_rel_files: set[str]) -> int:
    today_str = date.today().isoformat()
    git_dates = get_git_lastmod_map(repo_root)
    dirty_files = modified_rel_files | get_git_dirty_files(repo_root)
    sitemap_path = repo_root / "sitemap.xml"

    existing_dates: dict[str, str] = {}
    if sitemap_path.is_file():
        try:
            tree = ET.parse(sitemap_path)
            for u_el in tree.getroot().iter():
                if u_el.tag.endswith("url"):
                    loc_t, mod_t = None, None
                    for ch in u_el:
                        if ch.tag.endswith("loc") and ch.text:
                            loc_t = ch.text.strip()
                        elif ch.tag.endswith("lastmod") and ch.text:
                            mod_t = ch.text.strip()
                    if loc_t and mod_t:
                        existing_dates[loc_t] = mod_t
        except Exception:
            pass

    entries: dict[str, tuple[int, str]] = {}
    for html_path in sorted(repo_root.rglob("*.html")):
        rel_parts = html_path.relative_to(repo_root).parts
        if not rel_parts or any(p.startswith(".") for p in rel_parts):
            continue
        if rel_parts[0].lower() in EXCLUDED_SCAN_DIRS:
            continue
        if len(rel_parts) == 1 and (
            rel_parts[0].lower() in EXCLUDED_ROOT_HTML or rel_parts[0].lower().startswith("google")
        ):
            continue

        head_chunk = html_path.read_text(encoding="utf-8", errors="ignore")[:7000]
        if re.search(
            r'<meta\b(?:[^>"\']|"[^"]*"|\'[^\']*\')*(?<!-)\bcontent=["\'][^"\']*noindex[^"\']*["\']',
            head_chunk,
            flags=re.IGNORECASE,
        ):
            continue

        url = expected_canonical_for_file(html_path, repo_root, canonical_base)
        rel_posix = html_path.relative_to(repo_root).as_posix()

        if rel_parts == ("index.html",):
            prio = 0
        elif len(rel_parts) == 2 and rel_parts[1].lower() == "index.html" and is_lang_dir_name(rel_parts[0]):
            prio = 1
        elif "/".join(rel_parts[:-1]) in ("metiers", "blog", "pt/segmentos", "pt/blog", "en/industries", "en/blog"):
            prio = 2
        elif "blog" in rel_parts:
            prio = 4
        elif rel_parts[-1].lower() == "index.html":
            prio = 3
        else:
            prio = 5

        if rel_posix in dirty_files:
            lastmod = today_str
        elif rel_posix in git_dates:
            lastmod = git_dates[rel_posix]
        elif url in existing_dates:
            lastmod = existing_dates[url]
        else:
            lastmod = today_str

        entries[url] = (prio, lastmod)

    ordered = sorted(entries.items(), key=lambda kv: (kv[1][0], kv[0]))
    rows = "\n".join(f"  <url><loc>{u}</loc><lastmod>{meta[1]}</lastmod></url>" for u, meta in ordered)
    xml_out = f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{rows}\n</urlset>\n'
    atomic_write(sitemap_path, xml_out)
    return len(ordered)


def run_smart_quota_precheck(repo_root: Path):
    """
    Régulateur de Budget de Crawl (compatible avec le déclencheur Google Apps Script aux 4h) :
    - Lancement manuel avec nombre précis (0..12) ou force_refresh_niche : exécuté tel quel.
    - Lancement automatique ('auto') :
      * Pendant la refonte des anciens métiers : jusqu'à 4 métiers refondus/jour (1 par réveil).
      * Une fois les anciens métiers terminés : 1 exécution/jour max + plafond éditorial (6 guides/métier).
    """
    raw_runs = os.environ.get("RAW_RUNS_COUNT", "").strip().lower() or "auto"
    force_niche = os.environ.get("FORCE_REFRESH_NICHE", "").strip()
    state_path = repo_root / "generated_state.json"
    state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.is_file() else {}
    today_str = date.today().isoformat()
    skip_seo_gen = "false"

    if force_niche:
        smart_runs = 1
        reason = f"Forçage manuel ({force_niche})"
    elif raw_runs != "auto":
        smart_runs = max(0, min(12, int(raw_runs)))
        reason = f"Exécution manuelle demandée (runs_count={smart_runs})"
    else:
        metiers_dir = repo_root / "metiers"
        legacy_remaining = 0
        if metiers_dir.is_dir():
            for d in metiers_dir.iterdir():
                idx = d / "index.html"
                if d.is_dir() and idx.is_file():
                    t = idx.read_text(encoding="utf-8", errors="ignore")
                    if 'id="demo-wheel"' not in t:
                        legacy_remaining += 1

        done_today = state.get("gsc_quota_count", 0) if state.get("gsc_quota_date") == today_str else 0
        total_clusters = max(1, len(state.get("clusters", [])))
        total_extra_blogs = len(state.get("extra_blogs", []))

        if legacy_remaining > 0:
            daily_cap = 4
            if done_today < daily_cap:
                smart_runs = 1
                reason = f"Mode refonte maîtrisé ({done_today + 1}/{daily_cap} aujourd'hui, {legacy_remaining} anciens métiers restants)"
            else:
                smart_runs = 0
                skip_seo_gen = "true"
                reason = f"Quota journalier de refonte atteint ({done_today}/{daily_cap}) — pause protection crawl Google"
        else:
            if done_today >= 1:
                smart_runs = 0
                skip_seo_gen = "true"
                reason = "Mode croisière : fournée quotidienne déjà publiée aujourd'hui"
            elif total_clusters >= 60 and total_extra_blogs >= total_clusters * 6:
                smart_runs = 0
                skip_seo_gen = "true"
                reason = "Plafond éditorial atteint (6 guides/métier)"
            else:
                smart_runs = 1
                reason = "Mode croisière SEO : 1 fournée quotidienne autorisée"

        if smart_runs > 0:
            state["gsc_quota_date"] = today_str
            state["gsc_quota_count"] = done_today + smart_runs
            atomic_write(state_path, json.dumps(state, indent=2, ensure_ascii=False))

    print(f"[GSC Crawl Regulator] SMART_RUNS_COUNT={smart_runs} | SKIP_SEO_GEN={skip_seo_gen} — {reason}")
    gh_env = os.environ.get("GITHUB_ENV")
    if gh_env:
        with open(gh_env, "a", encoding="utf-8") as fp:
            fp.write(f"SMART_RUNS_COUNT={smart_runs}\n")
            fp.write(f"SKIP_SEO_GEN={skip_seo_gen}\n")


def write_github_summary(stats: dict):
    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    lines = [
        "## 🛠️ Rapport Agent Correcteur Google Search Console",
        "",
        f"- **Domaine canonique détecté (`CNAME`)** : `{stats['canonical_base']}`",
        f"- **Pages d'accueil multilingues vérifiées (verrou JS/CSS strict)** : `{stats['core_homepages_checked']}` (`{stats['core_homepages_patched']}` mise(s) à jour, `{len(stats['safety_aborts'])}` blocage(s) sécurité)",
        f"- **Pages métiers / blog / annexes corrigées** : `{stats['seo_pages_patched']}` (dont `{stats['legacy_metiers_meshed']}` anciens métiers maillés)",
        f"- **Balises `canonical` redressées (slash final & domaine)** : `{stats['canonicals_fixed']}`",
        f"- **Balises `hreflang` & `og:url` redressées (anti-301)** : `{stats['hreflangs_fixed'] + stats['og_urls_fixed']}`",
        f"- **Liens internes `<a href>` normalisés (anti-redirection & anti-404)** : `{stats['links_fixed']}`",
        f"- **URLs propres `HTTP 200` dans `sitemap.xml`** : `{stats['sitemap_urls']}`",
    ]
    if stats["broken_links_remaining"]:
        lines.append("")
        lines.append("### ⚠️ Liens sur pages d'accueil pointant vers une URL absente du dépôt (à vérifier)")
        for item in stats["broken_links_remaining"][:10]:
            lines.append(f"- `{item['file']}` → `{item['href']}`")
    if summary_path:
        with open(summary_path, "a", encoding="utf-8") as fp:
            fp.write("\n".join(lines) + "\n")


def run_gsc_fixer(repo_root: Path) -> dict:
    canonical_base = detect_canonical_base(repo_root)
    state_path = repo_root / "generated_state.json"
    state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.is_file() else {}
    all_metiers_list = collect_metiers_slugs(repo_root)
    metiers_set = set(all_metiers_list)

    stats = {
        "canonical_base": canonical_base,
        "core_homepages_checked": 0,
        "core_homepages_patched": 0,
        "seo_pages_patched": 0,
        "legacy_metiers_meshed": 0,
        "canonicals_fixed": 0,
        "hreflangs_fixed": 0,
        "og_urls_fixed": 0,
        "links_fixed": 0,
        "safety_aborts": [],
    }
    broken_links: list[dict] = []
    modified_rel_files: set[str] = set()
    healed_urls_for_ping: list[str] = []

    for html_file in sorted(repo_root.rglob("*.html")):
        rel_parts = html_file.relative_to(repo_root).parts
        if not rel_parts or any(p.startswith(".") for p in rel_parts):
            continue
        if rel_parts[0].lower() in EXCLUDED_SCAN_DIRS:
            continue
        if len(rel_parts) == 1 and (
            rel_parts[0].lower() in EXCLUDED_ROOT_HTML or rel_parts[0].lower().startswith("google")
        ):
            continue

        rel_posix = html_file.relative_to(repo_root).as_posix()
        original_html = html_file.read_text(encoding="utf-8", errors="ignore")
        core_page = is_core_homepage(rel_parts)
        if core_page:
            stats["core_homepages_checked"] += 1

        masked, vault = mask_sensitive_blocks(original_html)
        had_legacy_mesh = LEGACY_MESH_START in masked
        pre_cleaned = re.sub(rf"{re.escape(BRIDGE_START)}[\s\S]*?{re.escape(BRIDGE_END)}\r?\n?", "", masked)
        pre_cleaned = re.sub(rf"{re.escape(LEGACY_MESH_START)}[\s\S]*?{re.escape(LEGACY_MESH_END)}\r?\n?", "", pre_cleaned)

        patched_masked, inserted_can_line = patch_head_and_links(
            pre_cleaned, html_file, repo_root, canonical_base, metiers_set, core_page, stats, broken_links
        )

        if rel_parts == ("index.html",):
            bridge = build_homepage_crawl_bridge("fr", repo_root, state)
            patched_masked = inject_or_update_block_before_footer(patched_masked, BRIDGE_START, BRIDGE_END, bridge)
        elif rel_parts in (("pt", "index.html"), ("en", "index.html")):
            bridge = build_homepage_crawl_bridge(rel_parts[0].lower(), repo_root, state)
            patched_masked = inject_or_update_block_before_footer(patched_masked, BRIDGE_START, BRIDGE_END, bridge)

        if len(rel_parts) == 3 and rel_parts[0] == "metiers" and rel_parts[2].lower() == "index.html":
            before_m = patched_masked
            patched_masked = inject_legacy_metier_mesh(patched_masked, rel_parts[1].lower(), all_metiers_list, repo_root)
            if patched_masked != before_m and not had_legacy_mesh:
                stats["legacy_metiers_meshed"] += 1

        final_html = unmask_sensitive_blocks(patched_masked, vault)

        if final_html != original_html:
            if core_page:
                ok, msg = verify_core_homepage_integrity(original_html, final_html, rel_posix, inserted_can_line)
                if not ok:
                    print(f"  [VERROU SÉCURITÉ] Modification annulée sur {rel_posix} ({msg})")
                    stats["safety_aborts"].append(msg)
                    continue
                stats["core_homepages_patched"] += 1
                print(f"  [Accueil sécurisé OK] {rel_posix} mis à jour (JS, CSS & texte intacts)")
            else:
                stats["seo_pages_patched"] += 1

            atomic_write(html_file, final_html)
            modified_rel_files.add(rel_posix)
            healed_urls_for_ping.append(expected_canonical_for_file(html_file, repo_root, canonical_base))

    sitemap_count = rebuild_clean_sitemap(repo_root, canonical_base, modified_rel_files)
    stats["sitemap_urls"] = sitemap_count
    stats["broken_links_remaining"] = broken_links[:25]

    if healed_urls_for_ping and f"://{DEFAULT_HOST}" in canonical_base:
        existing_q = []
        if TMP_INDEXNOW_QUEUE.is_file():
            try:
                existing_q = json.loads(TMP_INDEXNOW_QUEUE.read_text(encoding="utf-8"))
            except Exception:
                existing_q = []
        merged_q = list(dict.fromkeys(existing_q + healed_urls_for_ping))[:500]
        TMP_INDEXNOW_QUEUE.write_text(json.dumps(merged_q, ensure_ascii=False), encoding="utf-8")

    write_github_summary(stats)
    print(
        f"[GSC Auto-Fixer Terminé] Domaine={canonical_base} | Accueils patchés={stats['core_homepages_patched']}/{stats['core_homepages_checked']} "
        f"| Pages SEO patchées={stats['seo_pages_patched']} | Canonicals={stats['canonicals_fixed']} "
        f"| Hreflangs={stats['hreflangs_fixed']} | Liens={stats['links_fixed']} | Sitemap={sitemap_count} URLs."
    )
    return stats


if __name__ == "__main__":
    root = Path.cwd()
    if "--pre-check" in sys.argv:
        run_smart_quota_precheck(root)
    else:
        run_gsc_fixer(root)

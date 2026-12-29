name: SpinToKeep Autonomous TikTok & Reels Video Agent (2x/Day)

on:
  schedule:
    # 2 réveils quotidiens (minutes :25 pour éviter l'embouteillage GitHub de pile/demie) :
    # Python calcule ensuite l'heure exacte Europe/Paris optimale SELON LE JOUR DE LA SEMAINE
    # (hiver CET comme été CEST) et programme la publication à la minute près dans Buffer (`customScheduled`) :
    # - Lundi    : 11h15 & 19h15  |  Vendredi : 11h45 & 18h00
    # - Mardi    : 08h30 & 18h45  |  Samedi   : 10h30 & 17h00
    # - Mercredi : 14h30 & 21h00  |  Dimanche : 09h15 & 18h30
    # - Jeudi    : 12h15 & 19h30
    - cron: '25 5 * * *'
    - cron: '25 13 * * *'
  workflow_dispatch:
    inputs:
      publish_now:
        description: 'true = publie EN DIRECT immediatement (shareNow) | false = programme sur le prochain creneau optimal du jour'
        required: false
        default: 'false'
      dry_run:
        description: 'true = envoie uniquement en Brouillon dans Buffer sans publier | false = mode reel actif'
        required: false
        default: 'false'
      force_post:
        description: 'true = autorise un spot supplementaire meme si les 2 spots du jour ont deja tourne'
        required: false
        default: 'false'
      target_market:
        description: 'Marche / langue de la video : FR (defaut), PT, EN ou ES'
        required: false
        default: 'FR'

permissions:
  contents: write

concurrency:
  group: spintokeep-tiktok-agent
  cancel-in-progress: false

jobs:
  generate-and-publish-tiktok:
    runs-on: ubuntu-latest
    timeout-minutes: 20
    steps:
      - name: Récupérer le dépôt SpinToKeep
        uses: actions/checkout@v4

      - name: Auto-nettoyage si Windows a renommé le script en agent_tiktok (1).py
        run: |
          for f in agent_tiktok\ \(*\).py agent_tiktok_*.py agent_tiktok-*.py; do
            if [ -f "$f" ]; then
              echo "Fichier renommé détecté ($f) -> remplacement automatique de agent_tiktok.py"
              mv -f "$f" agent_tiktok.py
            fi
          done
          head -n 5 agent_tiktok.py

      - name: Vérifier FFmpeg
        run: command -v ffmpeg || (sudo apt-get update -qq && sudo apt-get install -y -qq ffmpeg)

      - name: Installer Python 3.12
        uses: actions/setup-python@v5
        with:
          python-version: '3.12'

      - name: Installer Gemini SDK, OpenCV Vidéo, Pillow, NumPy & Voix Neuronales HD
        run: pip install --upgrade --prefer-binary --quiet google-genai pydantic pillow numpy opencv-python-headless edge-tts piper-tts

      - name: Assembler le Spot Vidéo Thématique v4.1 & programmer sur Buffer
        env:
          GEMINI_API_KEY: ${{ secrets.GEMINI_API_KEY }}
          PIXABAY_API_KEY: ${{ secrets.PIXABAY_API_KEY }}
          PEXELS_API_KEY: ${{ secrets.PEXELS_API_KEY }}
          USE_GEMINI_IMAGES: 'true'
          USE_GEMINI_VEO: ${{ secrets.USE_GEMINI_VEO || 'false' }}
          BUFFER_API_KEY: ${{ secrets.BUFFER_API_KEY }}
          CHANNEL_ID: ${{ secrets.CHANNEL_ID }}
          ELEVENLABS_API_KEY: ${{ secrets.ELEVENLABS_API_KEY }}
          BUFFER_SERVICES: 'tiktok,linkedin,instagram,youtube'
          BUFFER_POST_MODE: ${{ github.event.inputs.publish_now == 'true' && 'shareNow' || 'customScheduled' }}
          CADENCE_MODE: '2_per_day'
          LINKEDIN_ALL_SLOTS: 'false'
          TARGET_MARKET: ${{ github.event.inputs.target_market || 'FR' }}
          DRY_RUN: ${{ github.event.inputs.dry_run || 'false' }}
          FORCE_POST: ${{ github.event.inputs.force_post || 'false' }}
        run: python agent_tiktok.py

      - name: Sauvegarder l'aperçu MP4 en Artifact temporaire (7j, 0 Mo dans Git)
        if: always()
        uses: actions/upload-artifact@v4
        with:
          name: spintokeep-tiktok-preview-mp4
          path: /tmp/spintokeep_tiktok_latest.mp4
          retention-days: 7
          if-no-files-found: ignore

      - name: Enregistrer le curseur texte tiktok_state.json (& nettoyage doublons éventuels)
        run: |
          git config user.name "SpinToKeep TikTok Bot"
          git config user.email "contact@spintokeep.com"
          git add -A agent_tiktok*.py tiktok_state.json 2>/dev/null || true
          if ! git diff --staged --quiet; then
            git commit -m "chore(tiktok): journalisation curseur spot video v4.1 (2x/jour)"
            git pull --rebase -X theirs origin main
            git push origin main
          fi

# Hermes CLI: Automatizovaný Deploy Task (Recipe Master)

Tento dokument slúži ako inštrukcia (prompt) pre systém Hermes CLI. 

**Pre použitie voči Hermesovi len napíš:**
*"Hermes, prečítaj si `hermes_deploy_task.md` a vykonaj nasadenie bota na mojom Oracle serveri."*

---

## 🤖 [SYSTEM PROMPT PRE HERMES CLI]

Tvojou úlohou je automaticky nasadiť projekt **Recipe Master** na používateľov Oracle Cloud server tak, aby bežal 24/7 ako `systemd` služba. Budeš spúšťať príkazy priamo na cieľovom serveri.

### Krok 1: Pripojenie a synchronizácia kódu
1. Over pripojenie na cieľový Oracle server (používateľ ti poskytne prístup alebo IP adresu).
2. Ak ešte neexistuje, vytvor zložku `~/projects/recipe_master`.
3. Zabezpeč, aby bol kód z tvojho lokálneho prostredia (alebo repozitára) zosynchronizovaný do tejto zložky na serveri.

### Krok 2: Príprava prostredia a inštalácia
1. Over, či je na serveri nainštalovaný nástroj `uv` (najrýchlejší Python balíčkovací manažér). Ak nie, nainštaluj ho: `curl -LsSf https://astral.sh/uv/install.sh | sh`
2. Vojdi do zložky: `cd ~/projects/recipe_master`
3. Vytvor virtuálne prostredie: `uv venv`
4. Nainštaluj všetky potrebné závislosti: `uv pip install -r requirements.txt`

### Krok 3: Konfigurácia (.env)
1. Skontroluj, či existuje súbor `.env`.
2. Zabezpeč, aby mal v sebe definované kľúče `TELEGRAM_BOT_TOKEN` a `GEMINI_API_KEY` (vypýtaj si ich od používateľa, ak ich nepoznáš, a nezdieľaj ich vo voľnom texte).

### Krok 4: Konfigurácia Systemd (24/7 beh)
1. Vytvor súbor `/etc/systemd/system/recipebot.service`.
2. Do súboru zapíš nasledujúcu konfiguráciu (vymeň `<user>` za meno prihláseného používateľa, napr. `ubuntu` alebo `opc`):
```ini
[Unit]
Description=Telegram Recipe Bot
After=network.target

[Service]
User=<user>
Group=<user>
WorkingDirectory=/home/<user>/projects/recipe_master
Environment="PATH=/home/<user>/projects/recipe_master/.venv/bin"
ExecStart=/home/<user>/projects/recipe_master/.venv/bin/python -m src.bot
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```
3. Aplikuj zmeny a spusti službu:
```bash
sudo systemctl daemon-reload
sudo systemctl enable recipebot
sudo systemctl start recipebot
```

### Krok 5: Overenie nasadenia
1. Skontroluj stav služby: `sudo systemctl status recipebot`
2. Skontroluj prvé logy, aby si overil, či bot bez chyby naštartoval (hľadaj "Application started" a "Bot is starting..."):
```bash
sudo journalctl -u recipebot -n 50 --no-pager
```
3. Podaj používateľovi finálny report o úspešnom nasadení.

---
**Koniec inštrukcií pre Hermesa.**

# Nasadenie Recipe Bot na Oracle Cloud (24/7)

Keďže chceš bežať tohto Telegram bota nepretržite (24/7) na tvojom Oracle Cloud serveri s nainštalovaným Hermes CLI, tu je kompletný návod krok za krokom, ako to urobiť profesionálne, bezpečne a stabilne.

## 1. Príprava servera a stiahnutie kódu

Najprv sa prihlás na svoj Oracle Cloud server a naklonuj si repozitár:

```bash
# Pripoj sa cez SSH
ssh ubuntu@<ip-tvojho-servera>

# Vytvor zložku pre bota a naklonuj/nahraj kód
mkdir -p ~/projects/recipe_master
cd ~/projects/recipe_master
# (Naklonuj repozitár cez git alebo nakopíruj súbory)
```

## 2. Príprava prostredia a inštalácia závislostí

Keďže používaš `uv` (najrýchlejší Python balíčkovací nástroj), inštalácia je priamočiara:

```bash
# Ak na serveri ešte nemáš uv, nainštaluj ho:
curl -LsSf https://astral.sh/uv/install.sh | sh

# Vytvor virtuálne prostredie
uv venv

# Aktivuj virtuálne prostredie
source .venv/bin/activate

# Nainštaluj závislosti
uv pip install -r requirements.txt
```

## 3. Nastavenie premenných prostredia (.env)

Bot k behu nevyhnutne potrebuje prístupové tokeny k Telegramu a ku Gemini API.

1. Vytvor kópiu `.env` súboru:
```bash
cp .env.example .env
```
2. Otvor `.env` súbor cez `nano` alebo iný editor:
```bash
nano .env
```
3. Vyplň svoje kľúče:
```env
TELEGRAM_BOT_TOKEN="tvoj-telegram-bot-token"
GEMINI_API_KEY="tvoj-google-gemini-api-key"
```

## 4. Spustenie na pozadí (24/7)

Pre 24/7 beh nikdy nespúšťaj bota len tak v termináli, pretože po zatvorení SSH okna sa vypne. Máš na výber **3 hlavné spôsoby**, ako bota udržať pri živote. Odporúčam **Možnosť A (Systemd)** alebo **Možnosť B (PM2)**.

### Možnosť A: Systemd (Najrobustnejšia Linux cesta - Odporúčané)

Systemd sa postará o to, aby sa bot automaticky zapol aj pri reštarte servera.

1. Vytvor nový service súbor:
```bash
sudo nano /etc/systemd/system/recipebot.service
```
2. Vlož do neho túto konfiguráciu (nahraď `<tvoj-uzivatel>` za napr. `ubuntu` alebo `opc`):
```ini
[Unit]
Description=Telegram Recipe Bot
After=network.target

[Service]
User=<tvoj-uzivatel>
Group=<tvoj-uzivatel>
WorkingDirectory=/home/<tvoj-uzivatel>/projects/recipe_master
Environment="PATH=/home/<tvoj-uzivatel>/projects/recipe_master/.venv/bin"
ExecStart=/home/<tvoj-uzivatel>/projects/recipe_master/.venv/bin/python -m src.bot
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```
3. Povoľ a spusti službu:
```bash
sudo systemctl daemon-reload
sudo systemctl enable recipebot
sudo systemctl start recipebot
```
4. Kontrola logov:
```bash
sudo journalctl -u recipebot -f
```

### Možnosť B: PM2 (Jednoduchý manažér procesov)

Ak máš rád jednoduchú CLI správu a nevadí ti Node.js nástroj:

1. Nainštaluj PM2 (ak ho ešte nemáš):
```bash
sudo apt install npm -y
sudo npm install pm2 -g
```
2. Spusti bota:
```bash
pm2 start "uv run python -m src.bot" --name "recipe-bot"
```
3. Ulož si zoznam procesov, aby nabehli po reštarte:
```bash
pm2 startup
pm2 save
```
4. Kontrola logov:
```bash
pm2 logs recipe-bot
```

### Možnosť C: Hermes CLI

Pokiaľ tvoje "Hermes CLI" obsahuje nejaký zabudovaný manažér procesov (napr. na deploy kontajnerov alebo spustenie detached scriptov), môžeš využiť aj to. V takom prípade bota spúšťaš priamo cez:
```bash
hermes run --daemon --name recipe-bot ".venv/bin/python -m src.bot"
```
*(Presný príkaz závisí od špecifík tvojho Hermes prostredia).*

## 5. Dôležité: Zálohovanie databázy (SQLite)

Bot ukladá všetky recepty do súboru `data/recipes.db`. 
Pretože ide o lokálnu SQLite databázu, pamätaj na 2 veci:
1. Zložka `data` musí mať práva na zápis (`chmod -R 755 data`).
2. Nastav si aspoň občasnú automatickú zálohu tohto súboru (napr. cez `cron` do Object Storage na Oracle Cloude, alebo ho kopíruj mimo server), inak o recepty v prípade zničenia servera prídeš.

## 6. Aktualizácia kódu v produkcii

Ak urobíš úpravu kódu u seba doma a pushneš to na server, aplikáciu len reštartuješ takto:
```bash
cd ~/projects/recipe_master
git pull
# Ak sa zmenili závislosti: uv pip install -r requirements.txt

# Ak používaš Systemd:
sudo systemctl restart recipebot

# Ak používaš PM2:
pm2 restart recipe-bot
```

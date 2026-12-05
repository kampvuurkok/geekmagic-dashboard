# GeekMagic-dashboard

Dashboard voor een **GeekMagic SmallTV-PRO** (standaardfirmware). Een kleine container op Unraid maakt pagina's van 240×240 pixels en zet ze om de beurt op het schermpje.

## Pagina's

- **Weer** – temperatuur, min/max, wind en regen de komende 2 uur (Open-Meteo + Buienradar, geen sleutel nodig)
- **Instagram** en **Facebook** – volgers, met de groei van vandaag (Meta Graph API, één pagina-token)
- **Google** – gemiddelde score, aantal reviews en hoeveel er vandaag bij zijn gekomen (Places API New)
- **Nieuwsbrief** – aantal bevestigde leden van een phpList-lijst, met de groei van vandaag
- **Website** – bezoekers en weergaven van vandaag, en wie er nu online is (Umami)
- **Amazon** – alleen als er iets mis is: SES-verzending uit of account onder toezicht, domein/DKIM/MAIL FROM-domein niet in orde (bv. `nieuwsbrief: MX ontbreekt`), en open meldingen van AWS Health
- **DMARC** – alleen als er iets mis is: mail namens je eigen domeinen die DMARC niet haalt (per afzender), mislukte TLS-verbindingen naar je mailservers, of al dagen geen nieuwe rapporten. Bron: de database van [parsedmarc](https://github.com/domainaware/parsedmarc)
- **WhatsApp** – alleen als er iets mis is: het script dat WhatsApp-berichten naar Todoist zet staat stil of meldt een fout (bv. Home Assistant onbereikbaar)
- **Updatetegels** – alleen als er iets klaarstaat: één tegel **Unraid** en één tegel per **WordPress-site** (met de sitenaam als titel), met per regel wat er bijgewerkt moet worden. Bronnen: dockers (Unraid API), compose-containers (Compose Manager; vastgepinde tellen niet mee), plugins, Unraid zelf en WordPress-sites (kern, plugins, thema's via SSH + WP-CLI)

Op elke pagina:
- een **stipje** als er updates klaarstaan of Amazon een probleem meldt (rood bij een update van Unraid of de WordPress-kern, of een ernstig Amazon- of DMARC-probleem)
- een **druppeltje** als er binnen een uur regen komt
- de **tijd van de laatste verversing** (rood als die te oud is)

## Installeren op Unraid (Compose-pagina)

1. **Compose** → **Add New Stack**, naam `geekmagic-dashboard`, Compose Source: *Project folder*.
2. **Edit Stack → Compose File**: plak de inhoud van [`docker-compose.yml`](docker-compose.yml).
3. **Edit Stack → ENV File**: plak [`.env.example`](.env.example) en vul je eigen waarden in.
4. **Compose Up**.

Het image wordt automatisch gebouwd door GitHub bij elke wijziging en staat op `ghcr.io/kampvuurkok/geekmagic-dashboard:latest`.

## Bijwerken

Klik op de Compose-pagina bij de stack op **Update** (of *Pull* + *Compose Up*). Er wordt niets op de server gebouwd.

## Wat de container mag lezen

Alle mappen van de host zijn alleen-lezen; er staan geen poorten open.

| Map op Unraid | Waarvoor |
|---|---|
| `/boot/config/plugins` | geïnstalleerde pluginversies en de updatestatus van Compose Manager |
| `/tmp/plugins` | nieuwste pluginversies (Unraids eigen updatecheck) |
| `/tmp/unraidcheck` | updatecheck voor Unraid zelf |
| `/mnt/user/appdata/geekmagic-dashboard/data` | eigen gegevens (lezen en schrijven): dagstand, preview-plaatjes, SSH-sleutel |

De container draait als root, maar zonder extra rechten (`cap_drop: ALL`, `no-new-privileges`). Dat is nodig omdat `/boot` op Unraid alleen voor root leesbaar is.

Het dashboard telt wat Unraid en Compose Manager zelf gevonden hebben. Staat hun automatische updatecheck uit, dan ziet het dashboard ook niets nieuws.

## Voorbereiding per onderdeel

- **phpList**: maak een MySQL-gebruiker die alleen mag lezen:
  `CREATE USER 'geekmagic'@'%' IDENTIFIED BY '...'; GRANT SELECT ON phplist.* TO 'geekmagic'@'%';`
- **Meta**: maak een app op developers.facebook.com, haal in de Graph API Explorer een gebruikerstoken op met `pages_show_list`, `pages_read_engagement`, `instagram_basic`, verleng hem in de Access Token Debugger, en vraag met die token `me/accounts` op: de `access_token` van je pagina verloopt niet.
- **Google**: zet in een Google Cloud-project de *Places API (New)* aan, maak een API-sleutel die alleen die API mag gebruiken en stel een dagquotum in (bv. 40 aanvragen per dag) als harde grens. Score en aantal vallen in de Enterprise-categorie met 1.000 gratis aanvragen per maand.
- **Umami**: website-ID staat in de adresbalk bij de website (`/websites/<id>`); maak een API-sleutel onder *Settings → API keys*, of gebruik een gebruiker met alleen leesrechten.
- **Unraid API**: *Settings → Management Access → API Keys*, rol **Viewer**.
- **WordPress**: maak een SSH-sleutel in de datamap en zet hem bij je hosting:
  `ssh-keygen -t ed25519 -N "" -f /mnt/user/appdata/geekmagic-dashboard/data/ssh/id_ed25519`
  `ssh-copy-id -i /mnt/user/appdata/geekmagic-dashboard/data/ssh/id_ed25519.pub gebruiker@host`

## Amazon (AWS)

Zet `aws` in `PAGES`. De tegel verschijnt alleen als er iets mis is.

**1. IAM-gebruiker met alleen leesrechten.** IAM → Users → Create user `geekmagic-dashboard` (geen console-toegang) → Attach policies directly → Create policy (JSON):

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {"Effect": "Allow",
     "Action": ["ses:GetAccount", "ses:ListEmailIdentities", "ses:GetEmailIdentity"],
     "Resource": "*"},
    {"Effect": "Allow",
     "Action": ["sqs:ReceiveMessage", "sqs:DeleteMessage"],
     "Resource": "arn:aws:sqs:eu-north-1:*:geekmagic-aws-health"}
  ]
}
```

Maak bij de gebruiker een access key (*Application running outside AWS*) en zet die in `AWS_ACCESS_KEY_ID` en `AWS_SECRET_ACCESS_KEY`. Hiermee werkt de SES-controle al.

**2. Optioneel: alle AWS Health-meldingen.** AWS stuurt meldingen (zoals storingen en accountmeldingen) naar EventBridge. Zet ze in een wachtrij die de container leest:

1. **SQS** (regio Stockholm) → Create queue, *Standard*, naam `geekmagic-aws-health`. Kopieer de URL naar `AWS_HEALTH_QUEUE_URL`.
2. **EventBridge** (zelfde regio) → Rules → Create rule op de event bus **default** (Health-meldingen komen alleen op de default-bus). Bij *Advanced builder*: event pattern `{"source": ["aws.health"]}`, target *SQS queue* `geekmagic-aws-health`. EventBridge zet zelf de toegang tot de wachtrij goed.
3. Wereldwijde meldingen (bv. facturering) komen in `us-east-1` binnen. Wil je die ook: dezelfde regel daar aanmaken met als target *EventBridge event bus in een andere regio* (de default-bus in eu-north-1).

SES-meldingen over domeinen, DKIM en MAIL FROM worden niet dubbel getoond: die controleert de SES-check zelf, en die regel verdwijnt meteen als het opgelost is. Andere Health-meldingen blijven staan tot AWS ze sluit of tot `AWS_HEALTH_DAYS` voorbij is.

## Statuspagina

Op `http://<unraid-ip>:8099` staat een pagina met de details achter het schermpje: de laatste waarde per bron, alle updates met namen (per WordPress-site, per container, per plugin) en eventuele fouten. Ververst elke minuut. `/json` geeft hetzelfde als JSON. Alleen bedoeld voor je eigen netwerk.

## WordPress-sites

Met `WP_PATHS=auto` zoekt het dashboard bij elke check zelf alle WordPress-installaties in de SSH-thuismap (tot vier mappen diep; back-ups en `wp-content` worden overgeslagen). Nieuwe sites doen vanzelf mee, verwijderde verdwijnen vanzelf. Uitsluiten met `WP_EXCLUDE=site.nl/staging`.

## Controleren

```
docker logs geekmagic-dashboard 2>&1 | grep bijgewerkt | tail -5
```
Een lege lijst bij `errors` betekent dat alles leesbaar is. Met `DRY_RUN=1` gaat er niets naar het scherm en komen de plaatjes in `data/preview`.

## Techniek

- Python 3.12, Pillow, requests, PyMySQL (AWS-aanvragen worden zelf ondertekend, geen boto3); lettertype Inter (SIL Open Font License, zie `fonts/`).
- Het scherm wordt aangestuurd via zijn eigen webinterface (`/doUpload`, `/set?img=`, `/delete`). Pagina's die niet nodig zijn worden van het scherm gehaald, omdat de firmware anders zelf door alle plaatjes bladert.

## DMARC (parsedmarc)

Zet `dmarc` in `PAGES`. De tegel verschijnt alleen als er iets mis is. De gegevens komen uit de PostgreSQL-database van de parsedmarc-stack (container `parsedmarc-postgres`, netwerk `parsedmarc_default`; die staat al in `docker-compose.yml`).

**Alleen-lezen databasegebruiker** (eenmalig, in de Unraid-terminal):

```bash
docker exec -i parsedmarc-postgres psql -U parsedmarc -d parsedmarc <<'SQL'
CREATE ROLE geekmagic LOGIN PASSWORD 'kies-een-wachtwoord';
GRANT CONNECT ON DATABASE parsedmarc TO geekmagic;
GRANT USAGE ON SCHEMA public TO geekmagic;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO geekmagic;
ALTER DEFAULT PRIVILEGES FOR ROLE parsedmarc IN SCHEMA public GRANT SELECT ON TABLES TO geekmagic;
SQL
```

Zet het wachtwoord in `DMARC_DB_PASSWORD`. Wat als probleem telt:

- **`domein: N× fout (afzender)`** – zoveel berichten met jouw domein als afzender haalden DMARC niet (vanaf `DMARC_MIN_FAIL`). Oranje is meestal iemand die je domein misbruikt (met `p=reject` worden die geweigerd); **rood** als een groot deel (`DMARC_URGENT_PERCENT`) van de mail van dat domein faalt: dan gaat er waarschijnlijk iets mis met je eigen verzending. Bekende spoofers kun je verbergen met `DMARC_IGNORE`.
- **`TLS domein: N mislukt`** (rood) – verzenders konden geen beveiligde verbinding maken met je mailserver (MTA-STS/TLS).
- **`geen rapporten sinds …`** – parsedmarc heeft al `DMARC_STALE_DAYS` dagen niets nieuws verwerkt.

Details per domein en afzender staan op de statuspagina.

## WhatsApp-wachter

Zet `whatsapp` in `PAGES`. De tegel verschijnt alleen als er iets mis is. Het script `ha-whatsapp` (User Scripts op Unraid) schrijft na elke ronde `ha-whatsapp.json` in de datamap, met het tijdstip van de ronde en een eventuele foutmelding. Wat als probleem telt:

- **`script staat stil sinds …`** (rood) – er is al `WHATSAPP_STALE_MINUTES` minuten geen ronde geweest: het schema staat uit of Unraid voert het script niet meer uit.
- **een foutmelding van het script** (rood) – bv. de share van Home Assistant is niet bereikbaar, of Anthropic of Todoist weigert een aanvraag. De melding verdwijnt bij de eerstvolgende ronde die wel lukt.
- **`nog geen status van het script`** – het bestand bestaat nog niet.

Niet zichtbaar: als WhatsApp zelf geen berichten meer doorgeeft aan Home Assistant. Het script draait dan gewoon door zonder nieuwe regels.

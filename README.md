# Beautiful Time Tracker

En enkel och elegant time-tracker för Ubuntu/Linux med GTK-gränssnitt och smart hantering av tiden när du är borta från datorn.

## Funktioner

### Huvudfunktioner
- **Tidsspårning**: Logga tid på olika uppgifter/projekt
- **Kategorier**: Organisera uppgifter i kategorier för bättre rapportering (Fakturerbar tid, Utbildning, etc.)
- **Hantera uppgifter**: Skapa, editera, inaktivera och ta bort uppgifter med sökfunktion och kategorival
- **Snabbval**: Knappar för de senast använda uppgifterna, så du kan byta uppgift med ett klick
- **Hantera tidsinmatningar**: Visa, lägga till i efterhand, redigera och ta bort tidsinmatningar med filter för period och uppgift
- **Sammanställning och export**: Total tid per kategori och uppgift, och export till CSV för Excel/LibreOffice
- **Smart unlock-hantering**: När du låser datorn och sedan loggar in igen får du en dialog som frågar vad du vill göra med tiden du var borta
- **Tid när programmet inte var igång**: Om programmet dog med en timer igång (krasch, strömavbrott) frågar programmet vid nästa start vad som ska hända med tiden däremellan
- **System tray-integration**: Timern syns direkt i toppanelen, och du kan byta uppgift från menyn
- **En instans**: Startar du programmet igen visas fönstret i den instans som redan kör
- **Ubuntu-integration**: Nativt GTK-gränssnitt som passar perfekt in i Ubuntu
- **Autostart**: Startar automatiskt när du loggar in
- **Persistens**: All data sparas i en lokal SQLite-databas

### Smart Unlock-dialog
När du kommer tillbaka till datorn efter att ha låst den (i mer än en minut) visas en dialog som:
- Visar hur länge du var borta
- Påminner dig om vilken uppgift du arbetade på
- Ger dig tre alternativ:
  1. **Fortsätt logga på samma uppgift** - tiden du var borta räknas på uppgiften
  2. **Logga på en annan uppgift** - tiden du var borta loggas på vald uppgift, och timern fortsätter sedan på den ursprungliga uppgiften
  3. **Logga inte tiden** - timern stoppas vid tidpunkten då du låste datorn

**Förval:** Var du borta i högst 3 timmar är "Fortsätt logga" förvalt. Var du borta längre än så är det troligare en natt än en paus, och då är "Logga inte tiden" förvalt. Dialogen talar om det med en rad under alternativen. Stänger du dialogen med Esc eller Avbryt används förvalet.

### Hantera kategorier
Ett dedikerat fönster för att organisera uppgifter i kategorier:
- **Sökfunktion**: Filtrera kategorier baserat på namn
- **Visa inaktiva kategorier**: Checkbox för att visa/dölja inaktiverade kategorier
- **Lista med kategorier**: Visar kategorinamn, beskrivning, färg och status (Aktiv/Inaktiv)
- **Fördefinierade kategorier**: Kommer med 5 förkonfigurerade kategorier:
  - Fakturerbar tid (grön)
  - Utbildning (blå)
  - Interna möten (orange)
  - Interna projekt (lila)
  - Övrigt (grå)
- **Lägg till kategori**: Skapa nya kategorier med namn, beskrivning och färg
- **Editera kategori**: Ändra namn, beskrivning och färg
- **Inaktivera/Aktivera kategori**: Dölj kategorier utan att förlora kopplade uppgifter
- **Ta bort kategori**: Radera kategorier (endast om de inte har kopplade uppgifter)
  - Kategorier med uppgifter kan inte raderas - inaktivera dem istället

### Hantera uppgifter
Ett dedikerat fönster för att hantera alla dina uppgifter:
- **Sökfunktion**: Filtrera uppgifter baserat på namn (sök efter delar av namnet)
- **Visa inaktiva uppgifter**: Checkbox för att visa/dölja inaktiverade uppgifter
- **Lista med uppgifter**: Visar uppgiftens namn, kategori, total loggad tid och status (Aktiv/Inaktiv)
- **Lägg till uppgift**: Skapa nya uppgifter med namn, beskrivning och kategori
- **Editera uppgift**: Ändra namn, beskrivning och kategori på befintliga uppgifter
- **Inaktivera/Aktivera uppgift**: Markera uppgifter som inaktiva utan att förlora historik
- **Ta bort uppgift**: Radera uppgifter (endast om de inte har någon loggad tid)
  - Uppgifter med loggad tid kan inte raderas - inaktivera dem istället

### Tidsinmatningar i huvudfönstret
Under "Tidsinmatningar" i huvudfönstret:
- **Periodfilter**: Idag (standard), Denna vecka, Denna månad, Allt. "Idag" följer med över midnatt om programmet är igång.
- **Uppgiftsfilter**: Skriv uppgiftens namn (med autokomplettering, även inaktiva uppgifter)
- **Lista**: Visar uppgift, starttid, sluttid, varaktighet och anteckning. En pågående tidsinmatning räknas upp live.
- **Summering**: Total tid för filtret, inklusive den pågående tidsinmatningen, uppdateras varje sekund
- **Lägg till tid…**: Logga tid i efterhand, t.ex. ett möte du glömde starta timern för
- **Editera**: Knappen, dubbelklick eller högerklick. Varaktighet och sluttid hänger ihop: ändrar du den ena uppdateras den andra.
  - Skriv bara ett klockslag (`8`, `13:30`) så fylls datumet i
  - Du varnas om tiden överlappar andra tidsinmatningar (då skulle samma tid räknas två gånger)
- **Ta bort**: Knappen, Delete-tangenten eller högerklick
- **Sammanställning…**: Total tid, timmar och andel per kategori och uppgift för filtret
- **Exportera CSV…**: Sparar filtrets tidsinmatningar med kolumnerna Datum, Uppgift, Kategori, Start, Slut, Timmar, Varaktighet och Anteckning. Semikolon och decimalkomma, så att filen öppnas rätt i Excel och LibreOffice med svenska inställningar.

### System Tray
Programmet ligger i toppanelen och ger dig:
- **Timer i panelen**: Tiden för den pågående tidsinmatningen visas bredvid ikonen
- **Visuell indikation**: Olika ikon när timer är aktiv vs inaktiv
- **Meny**:
  - Aktiv uppgift och tid
  - Visa/dölj huvudfönster
  - Starta tidsinmatning, eller **Byt uppgift** när en pågår (den aktiva är markerad med ●)
  - Stoppa pågående tidsinmatning
  - Avsluta programmet
- **Minimalt fotavtryck**: Huvudfönstret kan stängas medan timern fortsätter i bakgrunden

### När programmet avslutas
- **Avsluta** (från tray-menyn), utloggning och avstängning **stoppar den pågående timern**. Var skärmen låst stoppas den vid låsningen, så den låsta tiden loggas inte.
- Om programmet ändå dör utan att hinna stoppa timern (krasch, strömavbrott, `kill -9`) märks det vid nästa start.

### Tid när programmet inte var igång
Medan en timer är igång sparar programmet en *heartbeat* (en tidsstämpel) i databasen var 60:e sekund. Vid start jämförs den senaste heartbeaten med aktuell tid. Är glappet längre än 5 minuter visas en dialog som:
- Visar vilken uppgift som var aktiv
- Visar ungefär när programmet stängdes (senaste heartbeat + 1 minut) och hur lång tid som gått sedan dess
- Ger dig tre alternativ:
  1. **Fortsätt logga på samma uppgift** - timern fortsätter, och tiden medan programmet var stängt räknas
  2. **Logga på en annan uppgift** - tiden medan programmet var stängt loggas på vald uppgift, och timern fortsätter sedan på den ursprungliga uppgiften
  3. **Logga inte tiden** (förval) - timern stoppas vid den uppskattade tidpunkten då programmet stängdes. Arbetet innan dess sparas.

Här är **"Logga inte tiden" förvalt**, och Esc/Avbryt loggar inte heller tiden. Glappet är oftast en natt eller en helg, inte arbetstid.

Vill du justera tiderna i efterhand kan du redigera tidsinmatningen i listan i huvudfönstret.

## Installation

### Krav
- Ubuntu 20.04 eller senare (eller liknande Linux-distribution med GTK 3)
- Python 3.8 eller senare
- Poetry (installeras automatiskt av installationsskriptet om det saknas)

### Installationssteg

1. Klona eller ladda ner detta projekt:
```bash
cd /home/user
git clone <repository-url> beatuful-timetracker
cd beatuful-timetracker
```

2. Kör installationsskriptet:
```bash
./install.sh
```

Installationsskriptet kommer att:
- Installera Poetry om det inte finns
- Installera nödvändiga Python-paket med Poetry
- Konfigurera autostart så att programmet startar automatiskt vid inloggning
- Skapa en desktop-fil

3. Starta programmet:
```bash
poetry run python timetracker.py
# Eller
poetry run timetracker
```

Eller hitta det i din applikationsmeny under "Beautiful Time Tracker".

## Användning

### Börja logga tid
1. Klicka på en uppgift under "Senaste", **eller**
2. Skriv uppgiftens namn i fältet "Loggar tid på:" (autokomplettering hjälper dig) och tryck Enter
   - Finns uppgiften inte får du frågan om du vill skapa den (och välja kategori)
   - Är uppgiften inaktiverad får du i stället frågan om du vill aktivera den
3. Timern börjar räkna

Du kan också starta eller byta uppgift från tray-menyn. Startar du en ny uppgift stoppas den som pågår automatiskt.

### Stoppa tidsinmatning
Klicka "Stoppa tidsinmatning" i huvudfönstret eller i tray-menyn.

### Hantera kategorier
1. Klicka på "Hantera kategorier" i huvudfönstret
2. Använd sökrutan för att filtrera kategorier efter namn
3. Markera "Visa inaktiva kategorier" för att visa alla kategorier
4. Välj en kategori i listan för att:
   - **Editera** - Ändra namn, beskrivning och färg
   - **Inaktivera/Aktivera** - Dölj kategorin eller visa den igen
   - **Ta bort** - Radera kategorin (endast om den inte har kopplade uppgifter)
5. Klicka "Lägg till" för att skapa en ny kategori

**Tips**: Använd kategorier för att klassificera dina uppgifter för enklare rapportering, t.ex. "Fakturerbar tid" vs "Utbildning".

### Hantera uppgifter
1. Klicka på "Hantera uppgifter" i huvudfönstret
2. Använd sökrutan för att filtrera uppgifter efter namn
3. Markera "Visa inaktiva uppgifter" för att visa alla uppgifter
4. Välj en uppgift i listan för att:
   - **Editera** - Ändra namn, beskrivning och kategori
   - **Inaktivera/Aktivera** - Dölj uppgiften från huvudlistan eller visa den igen
   - **Ta bort** - Radera uppgiften (endast om den inte har loggad tid)
5. Klicka "Lägg till" för att skapa en ny uppgift (välj kategori vid skapande)

### Hantera tidsinmatningar
1. Välj period (Idag, Denna vecka, Denna månad, Allt) och eventuellt en uppgift under "Tidsinmatningar"
2. Markera en tidsinmatning och klicka **Editera** eller **Ta bort** (eller dubbelklicka / tryck Delete)
3. Klicka **Lägg till tid…** för att logga tid i efterhand

### Rapportera tid
1. Välj period och eventuellt uppgift
2. Klicka **Sammanställning…** för att se tid per kategori och uppgift, eller
3. Klicka **Exportera CSV…** för att få en fil att klistra in i en tidrapport eller faktura

### Hantera tid efter unlock
När du låser datorn medan tidsinmatning pågår och sedan loggar in igen:
1. En dialog visas automatiskt
2. Välj vad du vill göra med tiden du var borta
3. Klicka OK

## Teknisk information

### Arkitektur
- **GUI**: GTK 3 via PyGObject
- **System tray**: AppIndicator3
- **Databas**: SQLite
- **Lock/Unlock-detection**: DBus (lyssnar på org.gnome.ScreenSaver och org.freedesktop.login1)

### Databasplacering
All data sparas i:
```
~/.local/share/timetracker/timetracker.db
```

### Filer
- `timetracker.py` - Huvudapplikation (`Gtk.Application`, en instans), DBus-hantering för lås/upplåsning och viloläge, heartbeat och avslut
- `away_time.py` - Logik (utan GTK) för att upptäcka och hantera bortatid
- `away_time_dialog.py` - Dialogen som frågar vad som ska hända med bortatiden
- `main_window.py` - Huvudfönster med timer, snabbval, lista med tidsinmatningar, sammanställning och export
- `edit_entry_dialog.py` - Dialog för att lägga till och editera tidsinmatningar
- `report.py` - Sammanställning per kategori/uppgift och CSV-export (utan GTK)
- `report_dialog.py` - Dialog som visar sammanställningen
- `manage_window.py` - Gemensam bas för fönstren för uppgifter och kategorier
- `tasks_window.py` / `categories_window.py` - Hantera uppgifter respektive kategorier
- `tray_indicator.py` - System tray-indikator med meny och timer i panelen
- `database.py` - Databashantering, inklusive schemamigrering för äldre databaser
- `timeutil.py` - Tidsberäkning (tål sommartid) och formatering
- `ui_helpers.py` - Gemensamma små GTK-dialoger
- `pyproject.toml` - Poetry-konfiguration och Python-beroenden
- `install.sh` - Installationsskript
- `timetracker.desktop` - Desktop-fil för autostart

## Avinstallation

```bash
# Ta bort autostart
rm ~/.config/autostart/timetracker.desktop

# Ta bort programmet
rm -rf /home/user/beatuful-timetracker

# (Valfritt) Ta bort databasen
rm -rf ~/.local/share/timetracker
```

## Felsökning

### Programmet startar inte automatiskt
Kontrollera att autostart-filen finns:
```bash
ls ~/.config/autostart/timetracker.desktop
```

Om den saknas, kör installationsskriptet igen:
```bash
./install.sh
```

### Unlock-dialogen visas inte
Programmet lyssnar på DBus-signaler från GNOME ScreenSaver och systemd login1.
Kontrollera att dessa tjänster körs:
```bash
# Kontrollera om ScreenSaver är tillgänglig
dbus-send --session --print-reply --dest=org.gnome.ScreenSaver /org/gnome/ScreenSaver org.freedesktop.DBus.Introspectable.Introspect
```

### Python-beroenden saknas
Installera manuellt med Poetry:
```bash
poetry install
```

Eller om Poetry inte är installerat:
```bash
# Installera Poetry först
curl -sSL https://install.python-poetry.org | python3 -

# Lägg till Poetry i PATH
export PATH="$HOME/.local/bin:$PATH"

# Installera beroenden
poetry install
```

## Utveckling

Bidrag välkomnas! Programmet är skrivet i Python med GTK 3 och använder Poetry för beroendehantering.

### Köra utan installation
```bash
# Installera Poetry om du inte har det
curl -sSL https://install.python-poetry.org | python3 -

# Installera beroenden
poetry install

# Kör programmet
poetry run python timetracker.py
```

### Lägga till nya beroenden
```bash
# Lägg till ett produktionsberoende
poetry add paketnamn

# Lägg till ett utvecklingsberoende
poetry add --group dev paketnamn
```

### Skapa en virtuell miljö manuellt
Poetry skapar och hanterar virtuella miljöer automatiskt, men du kan också:
```bash
# Aktivera Poetry's virtuella miljö
poetry shell

# Nu kan du köra python direkt
python timetracker.py
```

### Köra tester
Projektet har ett omfattande test-suite som testar alla viktiga funktioner.

```bash
# Installera dev-dependencies (inkluderar pytest)
poetry install

# Kör alla tester
poetry run pytest

# Kör tester med verbose output
poetry run pytest -v

# Kör tester med coverage-rapport
poetry run pytest --cov=. --cov-report=html

# Kör endast databastester
poetry run pytest tests/test_database.py

# Kör endast unlock-logik-tester
poetry run pytest tests/test_unlock_logic.py

# Kör endast crash recovery-tester
poetry run pytest tests/test_crash_recovery.py

# Kör endast tester för bortatid (logiken appen faktiskt kör)
poetry run pytest tests/test_away_time.py

# Kör endast tester för tidsformat, sammanställning, export och migrering
poetry run pytest tests/test_timeutil_and_report.py

# Kör ett specifikt test
poetry run pytest tests/test_database.py::TestTaskManagement::test_add_task
```

**Test-coverage:**
- `test_database.py` - Omfattande tester för alla databasfunktioner
  - Task management (skapa, hämta uppgifter)
  - Time entries (starta, stoppa, beräkna duration)
  - Session state (lock/unlock state)
  - Edge cases (midnight-spanning, noll-duration, etc.)
- `test_unlock_logic.py` - Tester för låstid och session state
- `test_away_time.py` - Tester för `away_time.py`, alltså den kod appen kör efter låsning och när programmet inte var igång
  - Fortsätt, annan uppgift och logga inte, utan dubbelräkning
  - Uppskattning av när programmet stängdes utifrån heartbeat
  - Att en redan stoppad tidsinmatning inte kan skrivas över
- `test_timeutil_and_report.py` - Tidsformat och smart tidsinmatning, periodfilter, sommartid, sammanställning, CSV-export, överlapp, senaste uppgifter och migrering av gamla databaser
- `test_crash_recovery.py` - Tester för uppdatering/borttagning av tidsinmatningar och heartbeat

## Licens

MIT License.

## Författare

Skapat för att lösa det verkliga problemet med att hantera tid när man lämnar datorn under arbetsdagen.

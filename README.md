# QualCoder - Konfiguration och analys-skript

## Verktyg och miljo
* **Operativsystem:** Windows 11
* **QualCoder-version:** QualCoder 3.4 (Windows executable)
* **Python (for analys-skript):** Python 3.13.11

## Installation och forberedelser
1. Ladda ner och installera **QualCoder 3.4** fran QualCoders officiella GitHub-releases.
2. Skapa en Python-miljo och installera eventuella beroenden for analys-skriptet:
   ```powershell
   pip install -r requirements.txt
   ```

## Anvandning av analys-skriptet
1. Oppna skriptet i mappen `scripts/` och ersatt platshallarna (`[SOKVAG]` och `[DATA_ELLER_RESULTATFIL]`) med sokvagen till din lokala QualCoder-databas (`data.qda` inuti `.qda`-projektmappen) samt onskad utdatamapp.
2. Kor skriptet i terminalen:
   ```powershell
   python "scripts/[SKRIPTNAMN].py"
   ```

## Mappstruktur i detta repository
```text
.
|-- README.md
|-- .gitignore
|-- requirements.txt
+-- scripts/          # Analys-skript (analys version 4)
```
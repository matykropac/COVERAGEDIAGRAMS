# ASR a tiskový atlas COVERAGE MAPS

## ASR = PSR + SSR

V RADAR zvol **ASR**, potvrď společné souřadnice a zadej dvě výšky antén
v metrech AGL. PSR má volbu **60 / 80 / 100 NM**, SSR vždy **256 NM**.
Spuštění vypočítá oba radary. V postranním panelu přepínač **ASR · zobrazený
radar** přepíná skutečný výsledek, mapu, profil i katalog hladin PSR/SSR.

Každý radar používá svůj původní anténní model a vlastní polární síť. PSR
používá RL-2000 LOW/HIGH, SSR ve výchozím ASR nastavení dodaný `SSR.txt`.
Výslovně vybraný obecný SSR model zůstává respektován; výchozí nastavení
samostatného režimu SSR se nemění. Měřený SSR je při ukládání označen samostatným
typem, aby se po otevření nezměnila jeho interpolační metoda na Gaussův model.
ASR nemění normalizaci, interpolaci, gain ani detekční podmínky. Nevytváří
sjednocenou masku, kterou by bylo možné zaměnit za samostatné krytí PSR.
Elevace, tilt, k a krok sítě jsou společná nastavení; výšky antén nezávislé.

Pro OpenTopography zůstává PSR vybraný DEM. Oblast SSR 256 NM přesahuje
limit jednoho 30m požadavku: COP30 se pro SSR automaticky mění na COP90,
SRTMGL1/NASADEM na SRTMGL3. Zdroj je uložen u každého výsledku. Fyzická výška
společného stanoviště se bere z DEM PSR. Nahraný soubor DEM se vzorkuje pro
oba radary; chybějící oblasti zůstávají neznámé a nejsou označeny jako kryté.

Výsledky se zveřejní společně až po úspěchu obou výpočtů. Přepočet překážek
z uloženého terénu aktualizuje oba radary. CDPROJ ukládá oba výsledky a oba
anténní snapshoty; dvojice používá verzi formátu 2. Samostatné radary nadále
zapisují verzi 1 a starší projekty se načítají beze změny. Starší aplikace
bez podpory ASR formát 2 neotevřou.

## PDF

V **EXPORT → DATA / EXPORT → COVERAGE MAPS · PDF** vyber hladiny a vytvoř PDF.
Úvodní tři stránky jsou převzaty z dodaného `COVERAGE MAPS.pdf` (ELDIS titul,
Coverage Maps, Dataset); původní statický seznam obrázků se nepoužívá.
Soubor šablony je součástí aplikace, není potřeba znovu nahrávat Word.

Před mapami je **jedna A4 na šířku se stručnou tabulkou parametrů**. U ASR
jsou PSR a SSR vedle sebe: poloha WGS84, výška stanoviště, výška antény AGL,
náklon, dosah, elevace, diagram, frekvence a refrakční faktor k. Nastavení se
bere z exportovaného výsledku, nikoli z dosud nepřepočítaných ovládacích prvků.
Frekvence jsou označeny jako referenční hodnoty výrobce, ne jako naladění
konkrétního stanoviště. U samostatného radaru je jediný sloupec; PAR navíc
uvádí azimut a sektor. Přehled je na straně 4, první mapa na straně 5.

Potom následuje **jedna A4 na šířku pro každou vybranou hladinu**, vzestupně.
ASR má nezávislý výběr hladin: nejprve PSR, potom SSR, úvod pouze jednou.
Mapa zabírá přes 80 % stránky. Horní rámeček obsahuje WGS84 souřadnice,
PSR/SSR, skutečně nastavený dosah v NM a FL i výšku ve ft AMSL (nominální ISA).
Na každé stránce je sever, měřítko, označení stanoviště a atribuce OSM.

Všechny hladiny mají jedinou modrou `#2378B5`. Text, kružnice a krytí jsou
vektorové; hranice a díry pocházejí ze stejných polárních kontur jako GPKG.
Žádné kosmetické vyhlazování ani převzorkování masky. Pouze podklad OSM je
rastr, převáděný na tiskovou mřížku 300 DPI. Skutečný detail podkladu omezuje
rozlišení zdrojových dlaždic; vektorové krytí DPI neomezuje.

Podklad se načítá jednou na radar a v PDF je sdílený všemi jeho stránkami.
Při nedostupném nebo neúplném OSM export skončí s chybou místo vytvoření
neúplného atlasu. Změna hladin, výsledku nebo názvu zneplatní staré stažení.
Samostatné ZIP/GIS exporty používají právě zobrazený radar; PDF ASR oba.

## PSR 60 NM a vysoké hladiny

Výpočetní síť dosahuje přesně zvolených 60/80/100 NM. Tato hodnota není
zárukou krytí každé hladiny až k vnějšímu kruhu: model omezuje elevační
diagram, šikmá vzdálenost, terén a geometrický horizont. U PDF byl odstraněn
pevný výřez do 100 NM, který menší dosahy zbytečně zmenšoval na stránce.
Výřez se nyní řídí konfigurací a všechny hladiny stejného radaru mají stejné
měřítko. Zubatost nativní sítě se nezakrývá změnou anténního diagramu.

## Ověření

`python -m pytest -q tests/`

Nové testy porovnávají ASR se samostatnými solvery pro všechny standardní
hladiny a všechny tři dosahy PSR, ověřují nezávislé výšky, přepínání v UI,
uložení/otevření obou modelů a transakční selhání. PDF testy čtou skutečný
výstup: počet a rozměry stránek, legendy, společnou barvu a vektorové cesty.
Geometrie dekódovaná z PDF se porovnává s nativními konturami včetně děr.
Tyto regresní testy potvrzují konzistenci implementace, nikoli kalibraci
skutečného radaru měřením.

# Přiblížení PAR a inspektor bodu

V levém panelu otevři **PAR RWY**. Funkce používá právě vypočtený výsledek
PAR-NG nebo načtený CDPROJ. Při změně radaru či překážek nejprve přepočítej
krytí; analýza se nemíchá s novým nastavením.

## Koridor RWY

1. V **AIP** načti geometrii RWY podle ICAO.
2. V **PAR RWY → Koridor RWY** vyber konkrétní přibližovací práh. Používají
   se i posunuté prahy, nikoli jen konce dráhy.
3. Zadej výšku prahu v metrech AMSL. Je-li práh uvnitř výpočtu a má DEM data,
   lze převzít výslovně označený odhad; ověřená výška z AIP má přednost.
4. Nastav sestupový úhel, výšku přeletu prahu, délku a celkovou šířku.
   Výchozích 3°, 15 m, 20 km a 1 km je upravitelný scénář, nikoli kritérium normy.
5. Stiskni **VYHODNOTIT PŘIBLÍŽENÍ**. V mapě se objeví koridor, profil a bod
   letadla. Jezdec nebo kliknutí do profilu/koridoru mění polohu lokálně
   v prohlížeči, bez nového stahování DEM či překreslení mapového podkladu.

Zelená znamená společné krytí AZ/EL, červená nepokrytí, žlutá neznámé DEM
a šedá polohu mimo vypočtený sektor/dosah. Profil ukazuje výšku cíle a lokální
terén. Detail obsahuje samostatné stavy AZ/EL, modelové RF rezervy, rezervu
nad terénním/překážkovým horizontem, omezující objekt a odchylku od nejbližšího
výpočetního vzorku. RF rezerva sama nepotvrzuje přímou viditelnost.

**Co se vzorkuje:** šikmá plocha `h = výška prahu + přelet + s·tan(úhel)`.
Devět bodů napříč šířkou a stanice nejvýše po 100 m. Barva každé čtyřúhelníkové
buňky odpovídá nejhoršímu z jejích čtyř rohů; vnitřek není nezávisle ověřen.
Procento je podíl vzorků, nikoli podíl plochy nebo pravděpodobnost detekce.
Všechny dotazy používají skutečnou polární síť výpočtu, bez interpolace
binárního krytí. Dostatečné prostorové rozlišení DEM a sítě zůstává podstatné.

Analýza společného koridoru vždy vyžaduje AZ i EL, i když původní scénář
zobrazoval jen jeden kanál. Statický AZ diagram bez EL nelze takto použít.
Nejde o návrh certifikovaného postupu, ochranný objem ani měřenou mapu Pd.
Veřejná geometrie OurAirports je informativní; DEM a AIP mohou mít odlišné
vertikální datum. Program žádnou nezdokumentovanou výškovou konverzi neprovádí.

## Bod v mapě

Zvol **Bod v mapě**, nastav libovolnou výšku AMSL a klikni do mapy. Dotaz se
vyhodnotí stejným RF a geometrickým modelem jako koridor. Zobrazený stav
odpovídá aktivnímu kanálu uloženého radaru, AZ/EL jsou uvedeny samostatně.
Přerušovaná spojnice ukazuje posun požadovaného bodu na skutečný vzorek.
Při neznámé DEM nebo mimo sektor se nepřiděluje falešné krytí.

## Export a projekty

**PŘIPRAVIT EXPORT KORIDORU** vytvoří ZIP:

- `samples.csv`: všechny stanice a příčné vzorky, výšky, stavy a rezervy.
- `corridor.geojson`: vektorové buňky WGS84 pro QGIS, bez rasterizace.
- `profile.png`: profil středové trajektorie v 300 DPI.
- `parameters.json`: skutečný režim skenu, modelové předpoklady, nastavení
  koridoru a výpočtu, revize programu a otisky použitých dat.

Otisk DEM označuje **vzorkovanou terénní matici**, nikoli celý původní GeoTIFF.
Samostatně se identifikuje polární síť a skutečný snapshot antény včetně
parametrů. Metadata obsahují také geometrii, názvy a výšky AGL použitých
překážek; změna překážek zneplatní starý export koridoru.
Stejná metadata používají RAW/GPKG exporty a diagnostický ZIP PAR;
popisek skenu již není napevno krokovaný.

Použité nastavení koridoru se ukládá do CDPROJ. Po otevření projektu jej znovu
vyhodnoť. Změna RWY nebo výpočtu automaticky skryje neaktuální výsledek koridoru.

## Ověření

`python -m pytest -q tests/`

Regrese pokrývají shodu bodového dotazu s hlavním enginem, převod přes sever,
oba přibližovací směry a posunutý práh, výškový zákon, šířku koridoru,
stíny překážek, neznámé DEM, meze sektoru/dosahu, obnovu nastavení,
neaktuální výsledky, skutečné UI a klientský posuvník bez serverového triggeru.
Exporty se znovu načítají a kontrolují včetně rozlišení PNG a původu dat.

Test aktualizace Streamlitu ponechává výsledek ve staré generaci modulu a
načítá inspektor z nové. Ověřuje celý panel, bod, koridor i export a zachování
vlastního diagramu a parametrů. Chybějící či nekompatibilní model zobrazí pokyn
k obnově/přepočtu, místo aby panel spadl nebo podsunul výchozí anténu.

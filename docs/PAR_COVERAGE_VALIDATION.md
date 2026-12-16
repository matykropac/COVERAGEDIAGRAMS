# PAR: zubaté vrstvy a numerická validace (16. 12. 2026)

## Příčina a oprava

Pravidelné zuby vznikaly už v číselné masce krytí. Krokovaný model vyhodnocoval
úzký dodaný diagram kolem diskrétních povelovaných směrů. Jeho skutečný provozní
skenovací program není znám; výchozí krok 0,3° byl simulační předpoklad.
Hrubý FAST převod přes úhlovou tabulku 0,1° × 0,2° navíc tento průběh aliasoval
a interpoloval přes ostré hranice sektoru.

- Nové výpočty používají `CONTINUOUS` — **ideální plynulou obálku sledování**.
  Úzká osa míří na cíl, široký vertikální rozměr AZ zachovává dodaný řez diagramu.
  EL zůstává provizorním modelem, v plynulém režimu na ose svazku.
- `TRACKING` zachovává původní krokovaný scénář. Zuby odpovídající tomuto
  předpokladu se nezakrývají. Oba kroky svazku jsou aktivní jen v tomto režimu.
- FAST i ENGINEERING vyhodnocují přímo stejné úhly. Uložená volba zůstává
  kompatibilní, ale hrubá interpolovaná tabulka se již nepoužívá.
- Sektor, mezní dosah, skenovací a atmosférické ztráty, terénní horizont
  a neznámé DEM body zůstávají součástí výpočtu. Vektory se nevyhlazují.

Plynulá obálka je změna explicitního modelového předpokladu. Není to doklad
skutečné detekce PAR-NG. Bez měřeného EL diagramu, potvrzeného původu AZ dat,
RF kalibrace a provozního programu nelze prohlásit obálku za ověřenou specifikaci.

## Kontrolovaný příklad

Vestavěný diagram, elevace cíle 2°, tilt −1°, relativní azimut −3 až +3° po
0,01°, nulová ztráta vychýlením, referenční dosah 40 km. Pouze AZ úhlová
odezva, bez DEM a dalších ztrát; nejde o mapu reálného stanoviště.

| Režim | Rozpětí dosahu napříč azimutem |
|---|---:|
| Krokovaný sken, krok AZ 0,3° | přibližně 7,31 km |
| Ideální plynulé sledování | 0 km |

Konstantní výsledek druhého řádku je v této přesně symetrické konfiguraci
očekávaný. Se skutečným terénem nebo nenulovým útlumem na okraji sektoru
obálka konstantní být nemusí. Vysoké hladiny nad horizontem mohou mít přirozeně
čistší okraj než nízké hladiny.

Reprodukce včetně grafu 300 DPI a JSON hodnot:

```bash
python -m pip install -r requirements-dev.txt
python tools/validate_par_coverage.py --out par-validation
python -m pytest -q tests/
```

## Co testy ověřují

- Známý zisk vestavěného řezu a analytický poměr dosahů při zadaném útlumu.
- Absenci periodických zubů v RAW maskách na rovném DEM pro 2 000, 4 000,
  6 000 a 9 000 ft AMSL; nezávislost plynulé obálky na neaktivních krocích.
- Shodu FAST a přímého výpočtu i mezi původními uzly tabulky a na hranicích sektoru.
- Zachování stínu za hřebenem a propagace neznámých DEM bodů.
- Validitu vektorových polygonů a konvergenci plochy při zjemňování polární sítě.
- Obnovu uloženého diagramu a parametrů CDPROJ bez přebírání jiného projektu.
- Inicializaci Streamlitu, přepínání radarů, uchování stanoviště a obnoveného
  statického režimu po změně nesouvisejícího ovládacího prvku.

Dosavadní zastaralé testy byly upraveny podle aktuální aplikace: např. platné
katalogy výšek, názvy exportů a desktopový launcher sdílející Streamlit.
Nejsou přidány skip/xfail výjimky. Testy velkých reportů nahrazují pouze drahé
vykreslení obrázku; skutečný archiv a KML se ověřují nad vypočtenými daty.
Samostatné testy vykreslení a vektorových exportů zůstávají zachovány.

CI používá společné `requirements-dev.txt` a pytest, který spustí funkční
i unittest testy. Desktop má povinný validační krok před balením.

## Staré projekty a exporty

Skutečný diagram uložený v CDPROJ je autoritativní vůči metadatům formuláře.
Starší PAR archiv bez uvedeného režimu se otevře jako `TRACKING`; archiv bez
anténního snapshotu použije vestavěný diagram a historický kanál AZ, bez
převzetí diagramu předchozího projektu. Existující `FIXED_3D/AZ` se nemění
při překreslení formuláře. Nové výpočty mají `CONTINUOUS/BOTH`.

Pokud chceš nový režim i pro starý výpočet, zvol v **RADAR → CÍL / FL**
**Plynulé sledování · ideální obálka** a přepočítej krytí. Existující KML se
změnou programu samo nezmění: z nového výsledku je nutné vytvořit nový export.
Přepočet starého FAST scénáře může změnit výsledek odstraněním chyby úhlové
interpolace, i když původní režim a parametry zůstávají zachované.

RAW metadata uvádějí režim skenu, revizi úhlového modelu, přímé vyhodnocení,
sektorový útlum a modelové předpoklady. Vektory nadále vznikají z kontury
polární sítě bez převzorkování přes hrubý rastr a bez kosmetického vyhlazení.

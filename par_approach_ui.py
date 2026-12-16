"""Workspace controls; numerical results and browser-local selection stay separate."""
import json
import hashlib
import streamlit as st
import radar_core as core
from par_approach import analyze_approach,validate_settings
from par_inspector import inspect_point,STATE_LABELS

SETTING_KEYS={'threshold_amsl_m','glide_deg','crossing_m','length_km','width_m'}


def validated_setup(value):
    if value is None:
        return None
    if not isinstance(value,dict) or set(value)!=SETTING_KEYS|{'runway_key','end'}:
        raise ValueError('Neplatné nastavení přiblížení v projektu.')
    if type(value['end']) is not int or value['end'] not in (0,1) or not isinstance(value['runway_key'],str) or len(value['runway_key'])>100:
        raise ValueError('Neplatný práh přiblížení v projektu.')
    return {**validate_settings(**{k:value[k] for k in SETTING_KEYS}),
            'runway_key':value['runway_key'],'end':value['end']}


def setup_metadata(state):
    return validated_setup(state.get('ws_approach_setup'))


def restore_setup(state,value):
    setup=validated_setup(value)
    state['ws_approach_setup']=setup
    for key in list(state):
        if key.startswith('ap_') or key in ('_ap_threshold_identity','ws_approach_analysis','ws_par_inspection'):
            state.pop(key,None)


def _runway_signature(runway):
    return hashlib.sha256(json.dumps(runway,sort_keys=True).encode()).hexdigest()


def _pattern_error(result):
    pattern=result.get('antenna_pattern')
    if not core.is_par_pattern(pattern):
        return 'Uložený výsledek nemá kompatibilní anténní model PAR-NG.'
    try:
        pattern.validate_model()
    except (ValueError,TypeError,AttributeError) as exc:
        return 'Uložený model PAR nelze použít: '+str(exc)
    return None


def map_payload(state,result,*,stale=False):
    out={'approach':None,'inspection':None}
    if stale or result is None or result['config'].radar_mode!='PAR-NG' or state.get('ws_section','PŘIBLÍŽENÍ')!='PŘIBLÍŽENÍ':
        return out
    if _pattern_error(result):
        return out
    if state.get('ap_mode','Koridor RWY')=='Bod v mapě':
        point=state.get('ws_par_inspection')
        if point and point['result'] is result:
            out['inspection']=point['record']
        return out
    stored=state.get('ws_approach_analysis')
    if not stored or stored['result'] is not result:
        return out
    analysis=stored['analysis'];p=analysis['parameters']
    key=f"{p['runway_key']}:{p['end']}"
    runway=next((r for r in state.get('ws_airport_geometry',[]) if str(r['key'])==p['runway_key']),None)
    if not runway or state.get('ap_runway',key)!=key or _runway_signature(runway)!=stored['runway_signature']:
        return out
    out['approach']={k:analysis[k] for k in ('parameters','centerline','geojson','summary')}
    return out


def inspect_clicked(state,result,lat,lon):
    record=inspect_point(result,float(lat),float(lon),float(state.get('ap_point_ft',3000.))*.3048)
    state['ws_par_inspection']={'result':result,'record':record}
    return record


def render_controls(result,*,stale=False):
    state=st.session_state
    if result is None or result['config'].radar_mode!='PAR-NG':
        st.info('Nejdřív vypočítej PAR-NG nebo otevři jeho CDPROJ.')
        return
    problem=_pattern_error(result)
    if problem:
        st.warning(problem+' Otevři platný CDPROJ nebo v sekci RADAR přepočítej krytí z uloženého terénu.')
        return
    if stale:
        st.warning('Nastavení radaru nebo překážek se změnilo. Nejprve přepočítej krytí.')
        return
    st.radio('Analýza PAR',['Koridor RWY','Bod v mapě'],key='ap_mode',horizontal=True)
    st.caption('Modelové krytí na uloženém DEM. Nejde o ověření letového postupu ani měřeného Pd.')
    if state['ap_mode']=='Bod v mapě':
        st.number_input('Výška bodu [ft AMSL]',min_value=-1000.,max_value=66000.,
                        value=3000.,step=100.,key='ap_point_ft')
        st.info('Klikni do mapy. Inspektor ukáže AZ/EL, RF rezervu a příčinu nepokrytí.')
        point=state.get('ws_par_inspection')
        if point and point['result'] is result:
            rec=point['record']
            rec=inspect_clicked(state,result,rec['lat'],rec['lon'])
            st.markdown('**'+STATE_LABELS[rec['state']]+'**')
            for cause in rec['causes']:
                st.caption(cause)
            st.caption(f"Výpočet na nejbližším vzorku: posun {rec['sampling_offset_m']:.1f} m.")
        return
    if result['antenna_pattern'].scan_mode=='FIXED_3D':
        st.info('Statický AZ diagram nemá doložený sken EL. Pro koridor použij plynulý nebo krokovaný sken a přepočítej krytí.')
        return
    runways=state.get('ws_airport_geometry') or []
    if not runways:
        st.info('Nejdřív načti RWY v sekci AIP podle ICAO letiště.')
        if st.button('OTEVŘÍT AIP / RWY',key='ap_open_aip'):
            state['ws_next_section']='POZICE';st.rerun()
        return
    options={f"{r['key']}:{end}":(r,end) for r in runways for end in (0,1)}
    saved=state.get('ws_approach_setup') or {}
    initial=f"{saved.get('runway_key','')}:{saved.get('end',0)}"
    keys=list(options)
    if state.get('ap_runway') not in options:
        state['ap_runway']=initial if initial in options else keys[0]
    selected=st.selectbox('Přibližovací práh RWY',keys,key='ap_runway',
        format_func=lambda key:'RWY '+options[key][0]['ends'][options[key][1]]['ident'])
    runway,end=options[selected]
    identity=(selected,_runway_signature(runway))
    if state.get('_ap_threshold_identity')!=identity or 'ap_threshold' not in state:
        state['_ap_threshold_identity']=identity
        state['ap_threshold']=saved.get('threshold_amsl_m') if selected==initial else None
    lat,lon=runway['thresholds'][end]
    st.caption(f"Práh {lat:.6f}°, {lon:.6f}° · {runway.get('source','neznámý zdroj')}. Ověř polohu a výšku podle AIP.")
    estimate=inspect_point(result,lat,lon,100.)
    estimate=estimate['terrain_m'] if estimate['inside'] else None
    if st.button('PŘEVZÍT ODHAD VÝŠKY PRAHU Z DEM',key='ap_use_dem',disabled=estimate is None):
        state['ap_threshold']=float(estimate)
    if estimate is not None:
        st.caption(f"DEM odhad prahu: {estimate:.1f} m; nejde o zaměřenou výšku.")
    with st.form('par_approach_parameters'):
        height=st.number_input('Výška prahu [m AMSL]',min_value=-500.,max_value=9000.,
                               value=None,step=1.,key='ap_threshold')
        glide=st.number_input('Sestupový úhel [°]',min_value=.1,max_value=10.,
                              value=float(saved.get('glide_deg',3.)),step=.1,key='ap_glide')
        crossing=st.number_input('Výška nad prahem [m]',min_value=0.,max_value=200.,
                                 value=float(saved.get('crossing_m',15.)),step=1.,key='ap_crossing')
        length=st.number_input('Délka přiblížení [km]',min_value=.1,max_value=40.,
                               value=float(saved.get('length_km',20.)),step=1.,key='ap_length')
        width=st.number_input('Celková šířka koridoru [m]',min_value=10.,max_value=10000.,
                              value=float(saved.get('width_m',1000.)),step=100.,key='ap_width')
        submitted=st.form_submit_button('VYHODNOTIT PŘIBLÍŽENÍ',key='ap_compute',use_container_width=True)
    if submitted:
        if height is None:
            st.error('Zadej výšku prahu AMSL nebo převezmi označený odhad z DEM.')
        else:
            try:
                setup=dict(threshold_amsl_m=height,glide_deg=glide,crossing_m=crossing,
                           length_km=length,width_m=width)
                with st.spinner('Vyhodnocuji koridor AZ/EL…'):
                    analysis=analyze_approach(result,runway,end,**setup)
                state['ws_approach_setup']={**setup,'runway_key':str(runway['key']),'end':end}
                state['ws_approach_analysis']={'result':result,'analysis':analysis,
                                              'runway_signature':_runway_signature(runway)}
            except (ValueError,TypeError,KeyError) as exc:
                st.error('Přiblížení nelze vyhodnotit: '+str(exc))
    current=map_payload(state,result)['approach']
    if current:
        counts=current['summary'];total=sum(counts.values())
        st.metric('Vzorky se společným krytím',f"{100*counts['covered']/total:.1f} %")
        st.caption(f"Nepokryto: {counts['blocked']} · neznámé: {counts['unknown']} · mimo výpočet: {counts['outside']} vzorků.")
        st.caption('9 bodů napříč šířkou / přibližně 100 m podél osy. Barva buňky = nejhorší roh; prostor mezi vzorky není ověřen. Výška: práh + přelet + s·tan(úhel).')
        st.caption('Letadlo posouvej jezdcem přímo nad profilem v mapě. Změny formuláře použije tlačítko VYHODNOTIT.')
        if st.button('PŘIPRAVIT EXPORT KORIDORU',key='ap_export'):
            from par_approach_export import approach_zip
            data=approach_zip(result,state['ws_approach_analysis']['analysis'])
            st.download_button('STÁHNOUT ZIP · CSV / GEOJSON / PNG / METADATA',data,
                               'PAR_approach.zip','application/zip',key='ap_download')

"""Guest tools. All visitor input stays scoped to the Streamlit session."""
from datetime import datetime
import io
import re
import subprocess
from zoneinfo import ZoneInfo

from PIL import Image, ImageOps
import pandas as pd
import streamlit as st
import guest_core as core


def recognise(raw):
    if len(raw)>8_000_000:
        raise ValueError('Crop screenshots to under 8 MB.')
    with Image.open(io.BytesIO(raw),formats=['PNG','JPEG','WEBP']) as image:
        if image.width*image.height>10_000_000:
            raise ValueError('Crop the image to the market column.')
        img=ImageOps.grayscale(ImageOps.exif_transpose(image))
        if img.resize((1,1)).getpixel((0,0))<110:
            img=ImageOps.invert(img)
        if max(img.size)<1600:
            img=img.resize((img.width*2,img.height*2))
        buffer=io.BytesIO()
        img.save(buffer,format='PNG')
    result=subprocess.run(['tesseract','stdin','stdout','-l','eng','--psm','6','-c',
                           'preserve_interword_spaces=1'],input=buffer.getvalue(),
                          capture_output=True,timeout=15,check=True)
    text=result.stdout.decode().strip()
    if not text:
        raise ValueError('No prices recognised. Try a tighter crop.')
    return core.market_rows(text)


def identity(g):
    return '|'.join([*g['teams'],g['start'],g['generated']])


def label(key,item,side):
    if item['group']=='match_winner':
        return item[side]+' to win'
    who=item['player_name'] or item['team'] or 'Match'
    stat=key.split(':')[1].replace('_',' ')
    if item['group']=='model_first_over':
        stat='First over '+key.split(':')[-2]+' '+stat
    return f"{who} · {item[side]} {stat}"


def compare(markets,quotes,settlement):
    rows={}
    for quote in quotes:
        key=quote['market']
        item=markets[key]
        rule=settlement if item['group']=='player' else core.RULES[item['group']][0]
        for r in core.price(item,rule,quote['yes_odds'],quote['no_odds']):
            rows[(key,r['side'])]={
                'Selection':label(key,item,r['side']),'Odds':r['decimal_odds'],
                'EV %':100*r['ev_per_unit'],'Fair':r['fair_odds'],
                'Model %':100*r['model_probability'],'Implied %':100*r['implied_probability'],
                'Margin %':100*r['normalized_margin'] if r['normalized_margin'] is not None else None,
                'Refund %':100*r['modelled_refund_probability'],
                'Basis':r['scope'].replace('_',' '),'Settlement':rule.replace('_',' ')}
    return rows


def results(g):
    return st.session_state.get('comparisons',{}).get(identity(g),{})


def render(g):
    st.subheader('Compare decimal odds')
    markets=g.get('markets',{})
    if not markets:
        st.info('Odds comparison needs a current published forecast for this fixture.')
        return
    token=identity(g)
    saved=st.session_state.setdefault('comparisons',{}).setdefault(token,{})
    st.caption('Your comparisons stay in this session for this forecast. Upload only cropped market prices. Leave out balances, account details and tickets.')
    rule=st.radio('If a selected player does not bat or bowl',['void_if_absent','zero_if_absent'],
                  format_func=lambda x:'Refund the stake' if x=='void_if_absent' else 'Count as zero',
                  horizontal=True,key='rule'+token)
    st.caption('Refund uses conditional chances and allows for non-participation in EV. Count as zero uses unconditional chances. Check the bookmaker’s rules.')
    mode=st.radio('Input',['Screenshots & text','Manual'],horizontal=True,key='mode'+token)
    quotes=[]
    if mode=='Screenshots & text':
        files=st.file_uploader('Upload up to 4 market screenshots',type=['png','jpg','jpeg','webp'],
                               accept_multiple_files=True,key='files'+token)
        field='text'+token
        if st.button('Read screenshots',disabled=not files):
            if len(files)>4:
                st.error('Choose up to four screenshots at once.')
            else:
                parts=[]
                for i,f in enumerate(files,1):
                    try:
                        with st.spinner(f'Reading image {i}'):
                            parts.append(recognise(f.getvalue()))
                    except (OSError,ValueError,subprocess.SubprocessError,Image.DecompressionBombError):
                        st.warning(f'Image {i} could not be read. Crop to one market or paste its text.')
                if parts:
                    st.session_state[field]='\n---\n'.join(parts)
        example=next((label(k,m,'yes') for k,m in markets.items() if m['group']=='player' and k.startswith('batting:runs:')),None)
        text=st.text_area('Review the text or paste prices · one selection per line',height=150,key=field,
                          max_chars=30000,placeholder='Match Betting · '+g['teams'][0]+' 2.10\n'+(example or 'Match 300+ runs')+' 1.95')
        st.caption('Separate screenshots with --- on its own line. Later blocks replace earlier prices for the same side.')
        if st.button('Compare prices',type='primary',disabled=not text.strip()):
            blocks=re.split(r'(?m)^---[ \t]*$',text[:30000])
            screens=[dict(filename=f'Block {i+1}',imported=i,body=t) for i,t in enumerate(blocks)]
            quotes,skips=core.match_screens(screens,markets)
            if skips:
                st.warning('Some selections could not be matched exactly.')
                st.dataframe(skips,hide_index=True)
            if not quotes:
                st.info('No supported prices matched. Check the fixture, market headings and decimals.')
    else:
        subjects={}
        for key,item in markets.items():
            who=item['player_name'] or ('Match winner' if item['group']=='match_winner' else item['team'] or 'Match totals')
            stat=key.split(':')[1].replace('_',' ')
            if item['group']=='model_first_over':
                stat='First over '+key.split(':')[-2]+' '+stat
            subjects.setdefault(who,{}).setdefault(stat,[]).append(key)
        a,b,c=st.columns(3)
        who=a.selectbox('Player or market',sorted(subjects,key=lambda s:(s!='Match winner',s)))
        stat=b.selectbox('Stat',list(subjects[who]))
        key=c.selectbox('Line',sorted(subjects[who][stat],key=lambda k:float(markets[k]['yes'].rstrip('+')) if markets[k]['yes'].endswith('+') else 0),
                        format_func=lambda k:markets[k]['yes'] if who!='Match winner' else 'Winner')
        item=markets[key]
        a,b=st.columns(2)
        values=[col.number_input(label(key,item,side),min_value=1.01,value=None,step=.01,key=token+key+side) for col,side in zip((a,b),('yes','no'))]
        if st.button('Compare prices',type='primary',disabled=not any(values)):
            quotes=[dict(market=key,yes_odds=values[0],no_odds=values[1])]
    if quotes:
        try:
            if datetime.now(ZoneInfo('Australia/Sydney'))>=datetime.fromisoformat(g['start']):
                raise ValueError('Fixture has started.')
            added=compare(markets,quotes,rule)
            for k,side in added:
                other=saved.get((k,'no' if side=='yes' else 'yes'))
                if other:
                    other['Margin %']=None
            saved.update(added)
            st.success(f'{len(added)} prices compared. Positive EV appears in Value Finder.')
        except ValueError as error:
            st.error(str(error))
    if saved:
        st.caption('Latest comparison per side. Margin needs both prices together. Previously saved rows retain their settlement basis.')
        st.dataframe(pd.DataFrame(saved.values()).sort_values('EV %',ascending=False).round(2),hide_index=True)
        if st.button('Clear these comparisons'):
            saved.clear()
            st.rerun()

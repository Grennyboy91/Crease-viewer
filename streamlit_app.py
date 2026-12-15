"""Crease guest edition. All data comes from the packaged snapshot."""
from datetime import datetime
from html import escape
import json
from pathlib import Path
from zoneinfo import ZoneInfo

import desk
import guest_core as core
import requests
import pandas as pd
import streamlit as st

st.set_page_config(page_title="Crease • BBL", page_icon="🏏", layout="wide")
header,action=st.columns([3,1])
header.markdown("## crease  ·  BBL 16")
SYDNEY = ZoneInfo("Australia/Sydney")
data = json.loads(Path(__file__).with_name("snapshot.json").read_text(encoding="utf-8"))
now = datetime.now(SYDNEY)
refresh = action.button("Refresh match previews",icon=":material/refresh:",help="Load the latest published odds and forecasts. Model runs and XI updates happen on the owner’s Mac.")
if refresh:
    try:
        response=requests.get("https://raw.githubusercontent.com/Grennyboy91/Crease-viewer/main/snapshot.json",
                              params={"minute":int(now.timestamp()/60)},timeout=10,allow_redirects=False)
        response.raise_for_status()
        latest=response.json()
        if set(latest)!=set(data) or not all("form" in g for g in latest["games"]):
            raise ValueError()
        st.session_state.fresh=latest
        st.toast("Checked the latest published forecasts")
    except (requests.RequestException,ValueError,KeyError,TypeError):
        st.warning("Could not load a compatible update. Showing the last available preview.")
fresh=st.session_state.get('fresh')
if fresh and datetime.fromisoformat(fresh['updated'])>datetime.fromisoformat(data['updated']):
    data=fresh
games = [g for g in data["games"] if datetime.fromisoformat(g["start"]) > now]


def stamp(value):
    return datetime.fromisoformat(value).astimezone(SYDNEY).strftime("%d %b · %H:%M")


def table(rows):
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")


def title(game):
    return " v ".join(game["teams"])


def hero(game):
    a,b = map(escape,game["teams"])
    p = game.get("prob")
    left,right,bar = "","",""
    if p is not None:
        left,right = f"{100*p:.1f}%",f"{100*(1-p):.1f}%"
        bar = f'<div class="track"><div style="width:{100*p}%"></div></div>'
    st.markdown(f"""<section class="pitch">
    <small>{stamp(game['start'])} &nbsp; / &nbsp; {escape(game['venue'])}</small>
    <div class="pair"><div>{a}<strong>{left}</strong></div>
    <div style="text-align:right">{b}<strong>{right}</strong></div></div>{bar}</section>""",
    unsafe_allow_html=True)
    if p is None:
        st.info("No verified forecast available for this fixture in this snapshot.")
    else:
        basis = "Lineup scenario · XIs may be estimated" if game['scope']=='post_lineup' else "Before lineups"
        st.caption(f"Win probability  ·  {basis}  ·  Forecast generated {stamp(game['generated'])}")


st.markdown("""<style>
.block-container{max-width:1120px;padding-top:3.7rem}
.wordmark{font:bold 32px system-ui;letter-spacing:-1.6px}
.wordmark span{color:#16ae91;font-size:12px;letter-spacing:2px;margin-left:14px}
.pitch{background:linear-gradient(115deg,#092633,#10214a);color:#f4fbff;border-radius:20px;
padding:clamp(16px,3vw,32px);margin:4px 0}
.pitch small{color:#b7d1df}.pair{display:grid;grid-template-columns:1fr 1fr;gap:12px;
font:bold clamp(17px,3vw,28px) system-ui;margin:22px 0 8px}
.pair strong{display:block;color:#5de3c3;font-size:1.45em}
.pair div+div strong{color:#9ebcff}.track{background:#80a7f9;border-radius:5px;overflow:hidden}
.track div{height:7px;background:#46dfbb}
</style>""",unsafe_allow_html=True)
st.caption(f"Snapshot {stamp(data['updated'])} · Sydney time · Standard matches through {data['latest']}")
if (now-datetime.fromisoformat(data["updated"])).total_seconds() > 86400:
    st.warning("This snapshot is over a day old. Results, prices and selections may have changed.")
page = st.radio("Explore",["Match Centre","Players","Odds Desk","Value Finder","Multis","Ladder & finals","Insights"],
                horizontal=True,label_visibility="collapsed")
if page in ("Match Centre","Multis","Odds Desk"):
    options = [g for g in games if page!="Multis" or g.get("ideas")]
    if page=="Odds Desk":
        options=[g for g in options if g.get("markets")]
    if not options:
        st.info("No upcoming fixtures available here. A new snapshot is needed.")
        st.stop()
    by_label={stamp(g['start'])+" · "+title(g):g for g in options}
    selected=st.session_state.get('current_fixture')
    choice=st.selectbox("Fixture",list(by_label),index=list(by_label).index(selected) if selected in by_label else 0,key='choice_'+page)
    st.session_state.current_fixture=choice
    game=by_label[choice]
    hero(game)
    if game.get("unverified_xi"):
        st.warning("Online XI check failed. Treat this as an expected-lineup scenario. Confirm the players before comparing prices.")
    if page=="Odds Desk":
        desk.render(game)
    elif page=="Match Centre":
        rows=game.get('projection',[])
        if rows:
            for col,(name,value) in zip(st.columns(len(rows)),rows):
                col.metric(name,value)
        view=st.radio('Preview',['Form & H2H','Lineups','Player battles','Forecasts','Ground & weather'],horizontal=True,label_visibility='collapsed')
        if view=='Form & H2H':
            for col,t in zip(st.columns(2),game['teams']):
                with col:
                    st.subheader(t)
                    form=game['form'][t]
                    st.caption('Last five · newest first')
                    st.write('   ·   '.join(r['Result'].upper() for r in form))
                    table([{k:v for k,v in r.items() if k!='Team'} for r in form])
            st.subheader("Head to head")
            st.caption("Results and scores from the first team's perspective")
            if game['meetings']:
                table(game['meetings'])
            else:
                st.info('No previous standard meetings.')
        elif view=='Lineups':
            if not game.get('xi'):
                st.info('No published XI for this match.')
            for col,(team,xi) in zip(st.columns(2),game.get('xi',{}).items()):
                with col:
                    st.subheader(team)
                    st.caption('Confirmed' if team in game['confirmed'] else 'Expected · subject to change')
                    for i,name in enumerate(xi,1):
                        st.write(f"**{i:02}**   ·   {name}")
        elif view=='Player battles':
            st.subheader('Key player battles')
            st.caption('Average runs per bowler-credited dismissal. A dash means no dismissals.')
            if not game.get('battles'):
                st.info('No matchup history available for these selections.')
            for r in game.get('battles',[]):
                with st.container(border=True):
                    st.metric(r['Batter']+' v '+r['Bowler'],r['Average'])
                    st.caption(r['Detail'])
        elif view=='Forecasts':
            st.subheader("Model forecasts")
            st.caption("Player milestones include the chance of no participation. Bookmaker settlement can differ.")
            term=st.text_input("Filter outcomes",placeholder="Player, runs, sixes or wickets")
            filtered=[r for r in game.get("forecasts",[]) if term.casefold() in r["Outcome"].casefold()]
            if filtered:
                table(filtered)
            else:
                st.info("No matching forecast in this snapshot.")
        else:
            st.subheader(game['venue'])
            grounds=[r for r in data['grounds'] if r['Venue']==game['venue']]
            if grounds:
                table(grounds)
            st.caption("Open-Meteo at scheduled start · context only, no change to model probabilities")
            if st.button('Refresh match weather'):
                try:
                    weather,when=core.weather(game['venue'],datetime.fromisoformat(game['start']))
                    st.session_state['weather'+choice]=weather
                except (ValueError,KeyError,TypeError,IndexError):
                    st.warning('Weather unavailable for this ground or date.')
            for key,value in st.session_state.get('weather'+choice,{}).items():
                st.write(key.replace('_',' ').title(),value)
    elif page=="Multis":
        st.subheader("Model ideas")
        st.caption("Individual chances only. The range gives mathematical bounds for all legs landing together. No independence assumption or bookmaker prices. Player chances include non-participation.")
        for i,idea in enumerate(game["ideas"],1):
            with st.container(border=True):
                low,high = idea["limits"]
                st.markdown(f"**{len(idea['legs'])} legs**   ·   Joint bounds {low:g}–{high:g}%")
                for leg in idea["legs"]:
                    st.write(f"{leg['Outcome']}   ·   {leg['Chance %']:g}%")
elif page=="Players":
    player = st.selectbox("Search players",data["players"],format_func=lambda x:x["name"])
    st.subheader(player["name"])
    table(player["stats"])
    st.caption("Standard games only. Batting average uses dismissals. Bowling average uses wickets. Undefined averages are blank.")
    st.subheader("Recent appearances")
    table(player["form"])
elif page=="Value Finder":
    st.subheader("Your positive EV")
    positive=[]
    for g in games:
        if g.get('markets'):
            positive.extend({'Fixture':title(g),**r} for r in desk.results(g).values() if r['EV %']>0)
    if positive:
        table(pd.DataFrame(positive).sort_values('EV %',ascending=False).round(2))
    else:
        st.info('Compare screenshot or manual prices in Odds Desk. Positive results appear here for this session.')
    st.subheader("Published opportunities")
    st.caption("Up to three per fixture at export. Recorded prices may have expired. EV is expected net return per unit at that price.")
    if data["skipped"]:
        st.warning("Some price files could not be verified and were excluded.")
    found = [g for g in games if g.get("values")]
    if not found:
        st.info("No eligible positive-EV quotes for upcoming fixtures in this snapshot.")
    for game in found:
        st.write(title(game))
        table(game["values"])
elif page=="Ladder & finals":
    st.subheader("Current ladder")
    table(data["ladder"])
    st.caption("Equal points share a rank. Net run rate is excluded.")
    if data["provisional"]:
        st.warning("Includes a provisional Perth win for the opener pending a scorecard.")
    if data["finals"]:
        st.subheader("Projected finish")
        st.caption("20,000 simulations using team forecasts. Ties use wins, then a random draw. Outstanding results are simulated.")
        table(data["finals"])
        st.subheader("Most likely finals matchups")
        stage = st.selectbox("Round",list(data["series"]))
        table(data["series"][stage])
        st.caption("Pair % is the chance of that matchup. Win percentages apply if those sides meet.")
    else:
        st.info("No complete finals projection available.")
else:
    st.subheader("Team comparisons")
    period=st.selectbox('Season',list(data['rankings']))
    discipline=st.radio('Discipline',['Batting','Bowling'],horizontal=True)
    table(data['rankings'][period][discipline])
    st.subheader("Venue insights")
    st.caption("Standard matches across all imported seasons. Chase rate excludes undecided games.")
    table(data["grounds"])
    st.bar_chart(pd.DataFrame(data["grounds"][:8]).set_index("Venue")[["First inns","Second inns"]],
                 stack=False,color=["#14b89b","#658fea"])

"""서울 한파쉼터, 추운 곳에 충분한가 — 산업데이터시각화 개인 프로젝트

사용자: 구청 복지·재난 담당자
결정:   올겨울 한파쉼터를 어느 구에, 언제 더 지정·운영할지
질문:   한파가 잦은 구일수록 고령 인구 대비 한파쉼터가 충분한가?
실행:   python -m streamlit run app.py
"""
import json
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

HERE = Path(__file__).parent
DATA = HERE / "data"

# 색의 역할: 파랑 = 추위의 크기(순차), 주황 = 우선 지정 대상(강조), 회색 = 나머지
BLUE, BLUE_LIGHT, ORANGE, GRAY = "#257de0", "#a9cdf5", "#f47230", "#c3c2b7"
INK, INK2, GRID = "#191919", "#666666", "#ececec"
FONT = "Pretendard, -apple-system, 'Apple SD Gothic Neo', 'Noto Sans KR', sans-serif"

st.set_page_config(page_title="서울 한파쉼터 점검", page_icon="❄️", layout="wide")

st.markdown("""
<style>
@import url('https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/static/pretendard.min.css');
html, body, [class*="css"], .stMarkdown, .stMetric, button, input { font-family: Pretendard, -apple-system, sans-serif; }
.block-container { padding-top: 2.2rem; max-width: 1280px; }
h1, h2, h3 { letter-spacing: -0.02em; }
.eyebrow { color: #257de0; font-weight: 600; font-size: 0.85rem; letter-spacing: 0.04em; margin-bottom: 0.2rem; }
.headline { font-size: 2.1rem; font-weight: 700; line-height: 1.25; margin: 0 0 0.6rem; letter-spacing: -0.03em; }
.lede { color: #444; font-size: 1.02rem; line-height: 1.7; margin-bottom: 1.2rem; }
.lede b { color: #f47230; }
.finding { background: #fff6f1; border-left: 4px solid #f47230; border-radius: 0 10px 10px 0;
           padding: 0.9rem 1.1rem; margin: 0.4rem 0 1.4rem; font-size: 0.98rem; line-height: 1.65; }
[data-testid="stMetric"] { background: #f4f6f9; border-radius: 12px; padding: 0.9rem 1.1rem; }
[data-testid="stMetricLabel"] p { color: #666; font-size: 0.85rem; }
[data-testid="stMetricValue"] { font-size: 1.7rem; font-weight: 700; letter-spacing: -0.02em; }
.chart-q { font-size: 1.12rem; font-weight: 700; margin: 0 0 0.1rem; }
.chart-a { color: #666; font-size: 0.9rem; margin: 0 0 0.4rem; line-height: 1.55; }
.chart-a b { color: #191919; }
.stTabs [data-baseweb="tab-list"] { gap: 0.4rem; }
.stTabs [data-baseweb="tab"] { font-size: 1rem; font-weight: 600; padding: 0.5rem 0.9rem; }
section[data-testid="stSidebar"] .stRadio label p, section[data-testid="stSidebar"] .stSelectbox label p,
section[data-testid="stSidebar"] .stSlider label p { font-weight: 600; }
.src { color: #888; font-size: 0.8rem; margin-top: 2rem; line-height: 1.6; }
</style>
""", unsafe_allow_html=True)

SCOPES = {
    "실내 쉼터 전체": "실내",
    "누구나 이용 가능한 곳만 (회원제 제외)": "누구나",
    "야외 방풍시설까지 포함": "전체",
}
POPS = {"65세 이상 인구": "고령인구", "전체 인구": "전체인구"}
LABEL_POS = {  # 산점도에서 점이 붙어 있는 구의 라벨 방향
    "성북구": "middle left", "동작구": "bottom right", "관악구": "middle right", "서대문구": "top left", "도봉구": "middle right",
}
NOTES = {
    "중구": "기상 관측 지점이 남산 중턱(해발 267m)",
    "관악구": "기상: 관악·남현 2개 지점 평균",
    "동작구": "기상: 기상청·현충원 2개 지점 평균",
    "송파구": "기상 관측 지점 2024-12-05 이전",
    "도봉구": "야외 방풍시설(버스정류소) 95곳이 모두 도봉구",
    "종로구": "기상 관측 지점 없음 (추위 비교에서 제외)",
}


def style(fig, height=420, legend=False):
    """모든 차트에 같은 글꼴·여백·격자를 적용"""
    fig.update_layout(
        height=height, font=dict(family=FONT, size=13, color=INK2),
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        margin=dict(l=10, r=20, t=10, b=10), showlegend=legend,
        hoverlabel=dict(font_family=FONT, bgcolor="white", bordercolor="#ddd"),
        legend=dict(orientation="h", y=1.06, x=0, title=None, font=dict(color=INK)),
    )
    fig.update_xaxes(gridcolor=GRID, zeroline=False, linecolor="#d9d9d9", tickfont_color=INK2)
    fig.update_yaxes(gridcolor=GRID, zeroline=False, linecolor="#d9d9d9", tickfont_color=INK2)
    return fig


# 1. 데이터 읽기 (캐시)
@st.cache_data
def load():
    daily = pd.read_csv(DATA / "aws_daily.csv", parse_dates=["날짜"])
    m, y = daily["날짜"].dt.month, daily["날짜"].dt.year
    start = y.where(m >= 11, y - 1)
    daily["시즌"] = start.astype(str) + "-" + (start + 1).astype(str).str[-2:]
    daily = daily[m.isin([12, 1, 2]) & daily["최저기온"].notna()].copy()
    winter_start = pd.to_datetime(daily["시즌"].str[:4] + "-12-01")
    daily["주차"] = ((daily["날짜"] - winter_start).dt.days // 7 + 1).clip(upper=13)
    winter_days = daily.groupby("시즌")["날짜"].nunique()

    shelters = pd.read_csv(DATA / "shelters.csv")
    shelters["전체"] = True
    pop = pd.read_csv(DATA / "elderly.csv")
    geo = json.loads((DATA / "seoul_gu.geojson").read_text(encoding="utf-8"))
    return daily, winter_days, shelters, pop, geo


daily, WINTER_DAYS, shelters, pop, geo = load()
SEASONS = sorted(daily["시즌"].unique())
ALL_GU = sorted(f["properties"]["name"] for f in geo["features"])
WEATHER_GU = sorted(daily["구"].unique())


# 2. 사이드바 위젯
st.sidebar.markdown("### 조건 설정")
st.sidebar.caption("조건을 바꾸면 숫자와 모든 차트가 함께 바뀝니다.")
season = st.sidebar.selectbox("① 겨울 시즌", ["5시즌 평균"] + SEASONS)
cut = st.sidebar.slider("② 한파 기준 (일최저기온 ℃ 이하)", -15, -5, -12, 1,
                        help="-12℃ = 기상청 한파일수 정의 (한파주의보와 같은 온도)")
scope_label = st.sidebar.radio("③ 어떤 쉼터를 셀까?", list(SCOPES),
                               help="서울 실내 쉼터의 절반 가까이가 회원제 경로당 등입니다")
pop_label = st.sidebar.radio("④ 기준 인구", list(POPS),
                             help="한랭질환 환자의 57%, 추정 사망자의 79%가 65세 이상")
gu_pick = st.sidebar.selectbox("⑤ '언제' 탭에서 볼 구", WEATHER_GU, index=WEATHER_GU.index("노원구"))
scope, pop_col = SCOPES[scope_label], POPS[pop_label]
per = "고령 1만 명당" if pop_col == "고령인구" else "주민 1만 명당"


# 3. 집계
@st.cache_data
def cold_days(cut):
    """지점별 한파일 비율 → 구별 평균 → 겨울 일수로 환산 (결측 보정)"""
    d = daily.assign(한파=daily["최저기온"] <= cut)
    by_stn = d.groupby(["시즌", "구", "지점명"])["한파"].mean().reset_index()
    by_gu = by_stn.groupby(["시즌", "구"])["한파"].mean().reset_index()
    by_gu["한파일"] = by_gu["한파"] * by_gu["시즌"].map(WINTER_DAYS)
    return by_gu


by_gu = cold_days(cut)
if season == "5시즌 평균":
    cold = by_gu.groupby("구", as_index=False)["한파일"].mean()
else:
    cold = by_gu[by_gu["시즌"] == season][["구", "한파일"]]

counts = shelters[shelters[scope]].groupby("구").size().rename("쉼터수").reset_index()
view = cold.merge(counts, on="구", how="left").fillna({"쉼터수": 0}).merge(pop, on="구")
view["쉼터지표"] = view["쉼터수"] / view[pop_col] * 10000
mx, my = view["한파일"].mean(), view["쉼터지표"].mean()
view["우선대상"] = (view["한파일"] > mx) & (view["쉼터지표"] < my)
view["부족분"] = ((my - view["쉼터지표"]) * view[pop_col] / 10000).where(view["우선대상"], 0)
view["주의"] = view["구"].map(NOTES).fillna("")
view["라벨"] = view["구"].str.replace("구$", "", regex=True)

if mx == 0:
    st.warning("선택한 조건에서는 한파일이 없습니다. 기준 온도를 높여 보세요.")
    st.stop()

need = view[view["우선대상"]].sort_values("부족분", ascending=False)
coldest = view.loc[view["한파일"].idxmax()]
r = view["한파일"].corr(view["쉼터지표"])


# 4. 첫 화면: 질문 → 한 줄 결론 → 지표 카드
st.markdown('<div class="eyebrow">서울 한파쉼터 배치 점검 · 2026-27 겨울</div>', unsafe_allow_html=True)
st.markdown('<div class="headline">한파쉼터는 추운 동네에 충분할까?</div>', unsafe_allow_html=True)
st.markdown(
    '<div class="lede">구청 복지·재난 담당자가 <b>올겨울 한파쉼터를 어느 구에, 언제 더 지정·운영할지</b> '
    '정하도록 돕는 대시보드입니다. 과거 5개 겨울의 추위와 현재 쉼터·고령 인구를 비교합니다.</div>',
    unsafe_allow_html=True)

names = ", ".join(need["구"].head(6))
st.markdown(
    f'<div class="finding">추위와 쉼터 수는 거의 관계가 없습니다 (r = {r:.2f}). '
    f'그 결과 <b>{len(need)}개 구</b>({names})가 서울 평균보다 춥지만 쉼터는 적고, '
    f'평균 수준이 되려면 쉼터 <b>{need["부족분"].sum():.0f}곳</b>이 더 필요합니다.</div>',
    unsafe_allow_html=True)

c1, c2, c3, c4 = st.columns(4)
c1.metric("서울 평균 한파일", f"{mx:.1f}일", help="구별 한파일의 평균 (종로구 제외)")
c2.metric("가장 추운 구", f"{coldest['구']} {coldest['한파일']:.1f}일")
c3.metric(f"{per} 쉼터", f"{my:.1f}곳", help="25개 구의 서울 평균. 우선 대상을 가르는 기준선")
c4.metric("우선 지정 대상", f"{len(need)}개 구 · {need['부족분'].sum():.0f}곳",
          help="서울 평균보다 춥고 쉼터는 적은 구 / 평균 수준까지 더 필요한 쉼터 수")

st.write("")
tab_where, tab_when, tab_member, tab_data = st.tabs(["어디에 늘릴까", "언제 늘릴까", "회원제 문제", "데이터와 기준"])


# 5. 탭 1: 지도 · 산점도 · 부족분
with tab_where:
    left, right = st.columns([1, 1.15], gap="large")

    with left:
        with st.container(border=True):
            st.markdown('<p class="chart-q">어디가 추운가</p>', unsafe_allow_html=True)
            st.markdown(f'<p class="chart-a">진할수록 한파일이 많은 구 · '
                        f'<b>주황 테두리</b> = 우선 지정 대상</p>', unsafe_allow_html=True)
            fig_map = px.choropleth_map(
                view, geojson=geo, locations="구", featureidkey="properties.name",
                color="한파일", range_color=(0, 30), color_continuous_scale="Blues",
                map_style="white-bg", center={"lat": 37.5636, "lon": 126.99}, zoom=9.35,
                hover_name="구", hover_data={"구": False, "한파일": ":.1f", "주의": True},
                labels={"한파일": "한파일(일)"})
            fig_map.update_traces(marker_line_color="white", marker_line_width=1)
            if len(need):
                fig_map.add_trace(go.Choroplethmap(
                    geojson=geo, locations=need["구"], featureidkey="properties.name",
                    z=[1] * len(need), colorscale=[[0, "rgba(0,0,0,0)"], [1, "rgba(0,0,0,0)"]],
                    showscale=False, marker_line_width=3.5, marker_line_color=ORANGE, hoverinfo="skip"))
            missing = [g for g in ALL_GU if g not in set(view["구"])]
            fig_map.add_trace(go.Choroplethmap(
                geojson=geo, locations=missing, featureidkey="properties.name", z=[0] * len(missing),
                colorscale=[[0, "#e6e4dd"], [1, "#e6e4dd"]], showscale=False,
                marker_line_color="white", hovertemplate="%{location}<br>기상 관측 지점 없음<extra></extra>"))
            style(fig_map, 440)
            fig_map.update_layout(margin=dict(l=0, r=0, t=0, b=0),
                                  coloraxis_colorbar=dict(title="한파일", thickness=10, len=0.6,
                                                          ticksuffix="일", outlinewidth=0))
            st.plotly_chart(fig_map, width="stretch")
            st.caption("색 범위 0~30일 고정 · 회색: 기상 관측 지점 없음(종로구)")

    with right:
        with st.container(border=True):
            st.markdown('<p class="chart-q">추운 곳에 쉼터가 있나</p>', unsafe_allow_html=True)
            st.markdown(f'<p class="chart-a">오른쪽 아래 칸 = <b>평균보다 춥고, 쉼터는 평균보다 적은 구</b></p>',
                        unsafe_allow_html=True)
            show = view["우선대상"] | (view["한파일"] > mx) | (view["쉼터지표"] > my * 1.6)
            sc = view.assign(라벨표시=view["라벨"].where(show, ""),
                             위치=view["구"].map(LABEL_POS).fillna("top center"))
            x_max, y_max = sc["한파일"].max() * 1.12 + 0.5, sc["쉼터지표"].max() * 1.15
            fig_sc = go.Figure()
            fig_sc.add_shape(type="rect", x0=mx, x1=x_max, y0=0, y1=my, layer="below",
                             fillcolor="rgba(244,114,48,0.08)", line_width=0)
            fig_sc.add_vline(x=mx, line_dash="dot", line_color="#9a9a9a", line_width=1)
            fig_sc.add_hline(y=my, line_dash="dot", line_color="#9a9a9a", line_width=1)
            for flag, color, name, size in [(False, GRAY, "그 외", 9), (True, ORANGE, "우선 지정 대상", 12)]:
                part = sc[sc["우선대상"] == flag]
                fig_sc.add_trace(go.Scatter(
                    x=part["한파일"], y=part["쉼터지표"], mode="markers+text", name=name,
                    text=part["라벨표시"], textposition=part["위치"],
                    textfont=dict(color=INK if flag else INK2, size=12),
                    marker=dict(size=size, color=color, line=dict(color="white", width=2)),
                    customdata=part[["구", "쉼터수", "주의"]],
                    hovertemplate="<b>%{customdata[0]}</b><br>한파일 %{x:.1f}일<br>"
                                  f"{per} 쉼터 " + "%{y:.1f}곳 (%{customdata[1]}곳)<br>%{customdata[2]}<extra></extra>"))
            fig_sc.add_annotation(x=x_max, y=my * 0.04, xanchor="right", yanchor="bottom", showarrow=False,
                                  text="춥고 쉼터 부족", font=dict(color=ORANGE, size=13))
            style(fig_sc, 440, legend=True)
            fig_sc.update_xaxes(title="한파일(일)", range=[0, x_max])
            fig_sc.update_yaxes(title=f"{per} 쉼터 수(곳)", range=[0, y_max])
            st.plotly_chart(fig_sc, width="stretch")
            st.caption(f"점선 = 서울 평균 ({mx:.1f}일, {my:.1f}곳) · 상관계수 r = {r:.2f}: 0에 가까울수록 추위와 쉼터 배치가 서로 관계없다는 뜻")

    with st.container(border=True):
        st.markdown('<p class="chart-q">어디에, 몇 곳 더 필요한가</p>', unsafe_allow_html=True)
        st.markdown(f'<p class="chart-a">우선 지정 대상 구가 <b>서울 평균 수준</b>이 되려면 더 지정해야 하는 쉼터 수</p>',
                    unsafe_allow_html=True)
        if need.empty:
            st.info("이 조건에서는 우선 지정 대상 구가 없습니다.")
        else:
            bar = need.sort_values("부족분")
            fig_bar = go.Figure(go.Bar(
                x=bar["부족분"], y=bar["구"], orientation="h", marker_color=ORANGE,
                marker_cornerradius=4, text=bar["부족분"].round(0).astype(int).astype(str) + "곳",
                textposition="outside", cliponaxis=False, textfont=dict(color=INK, size=13),
                customdata=bar[["한파일", "쉼터수", "쉼터지표"]],
                hovertemplate="<b>%{y}</b><br>부족 %{x:.0f}곳<br>한파일 %{customdata[0]:.1f}일<br>"
                              "현재 쉼터 %{customdata[1]}곳 (" + per + " %{customdata[2]:.1f}곳)<extra></extra>"))
            style(fig_bar, 60 + 42 * len(bar))
            fig_bar.update_layout(bargap=0.45)
            fig_bar.update_xaxes(range=[0, bar["부족분"].max() * 1.2], showgrid=False, showticklabels=False)
            fig_bar.update_yaxes(showgrid=False, tickfont=dict(color=INK, size=13))
            st.plotly_chart(fig_bar, width="stretch")
            st.caption(f"부족분 = (서울 평균 − 해당 구) × {pop_label} ÷ 1만 · 합계 {need['부족분'].sum():.0f}곳")


# 6. 탭 2: 주차별 히트맵
with tab_when:
    with st.container(border=True):
        d = daily[daily["구"] == gu_pick].assign(한파=lambda x: x["최저기온"] <= cut)
        table = d.pivot_table(index="시즌", columns="주차", values="한파", aggfunc="mean") * 100
        peak = table.mean().sort_values(ascending=False).index[:2].tolist()
        week = lambda w: f"{(date(2025, 12, 1) + timedelta(days=7 * (int(w) - 1))):%-m/%-d}"
        st.markdown(f'<p class="chart-q">{gu_pick}는 언제 추운가</p>', unsafe_allow_html=True)
        st.markdown(f'<p class="chart-a">5개 겨울 평균으로 <b>{peak[0]}주차({week(peak[0])}~)</b>와 '
                    f'<b>{peak[1]}주차({week(peak[1])}~)</b>에 한파가 가장 잦았습니다. '
                    '이 시기에 쉼터 야간·주말 연장 운영을 집중하면 됩니다.</p>', unsafe_allow_html=True)
        table.columns = [f"{w}주<br>{week(w)}" for w in table.columns]
        fig_hm = px.imshow(table, color_continuous_scale="Blues", zmin=0, zmax=100, text_auto=".0f",
                           aspect="auto", labels={"x": "", "y": "", "color": "한파일 비율(%)"})
        fig_hm.update_traces(xgap=3, ygap=3, textfont=dict(size=12))
        if season != "5시즌 평균":
            i = list(table.index).index(season)
            fig_hm.add_shape(type="rect", x0=-0.5, x1=12.5, y0=i - 0.5, y1=i + 0.5,
                             line=dict(color=ORANGE, width=2.5))
        style(fig_hm, 380)
        fig_hm.update_xaxes(showgrid=False, side="top")
        fig_hm.update_yaxes(showgrid=False, tickfont=dict(color=INK, size=13))
        fig_hm.update_layout(coloraxis_colorbar=dict(thickness=10, len=0.8, ticksuffix="%", outlinewidth=0))
        st.plotly_chart(fig_hm, width="stretch")
        st.caption("칸 = 그 주 7일 중 한파일 비율(%) · 날짜는 주가 시작하는 날 · 왼쪽 사이드바 ⑤에서 구를 바꿀 수 있어요")


# 7. 탭 3: 쉼터 구성 (회원제 비중)
with tab_member:
    with st.container(border=True):
        indoor = shelters[shelters["실내"]]
        share = indoor.groupby("구")["누구나"].mean()
        member_share = 1 - shelters["누구나"].sum() / shelters["실내"].sum()
        st.markdown('<p class="chart-q">쉼터 숫자 속 회원제 비중</p>', unsafe_allow_html=True)
        st.markdown(f'<p class="chart-a">실내 쉼터 {len(indoor):,}곳 중 <b>{member_share:.0%}가 회원제</b>(경로당 등)입니다. '
                    '회원이 아니면 들어가기 어려워, 숫자만큼 열려 있지 않습니다. '
                    '사이드바 ③에서 회원제를 빼고 다시 계산해 보세요.</p>', unsafe_allow_html=True)
        comp = shelters.copy()
        comp["종류"] = "누구나 이용"
        comp.loc[comp["실내"] & ~comp["누구나"], "종류"] = "회원제"
        comp.loc[~comp["실내"], "종류"] = "야외 방풍시설"
        comp = comp.groupby(["구", "종류"]).size().rename("쉼터수").reset_index()
        order = share.sort_values(ascending=False).index.tolist()
        fig_comp = go.Figure()
        for kind, color in [("누구나 이용", BLUE), ("회원제", BLUE_LIGHT), ("야외 방풍시설", "#dcdad3")]:
            part = comp[comp["종류"] == kind].set_index("구").reindex(order).fillna(0)
            fig_comp.add_trace(go.Bar(
                y=order, x=part["쉼터수"], name=kind, orientation="h", marker_color=color,
                marker_line=dict(color="white", width=2),
                hovertemplate="<b>%{y}</b><br>" + kind + " %{x:.0f}곳<extra></extra>"))
        style(fig_comp, 700, legend=True)
        fig_comp.update_layout(barmode="stack", bargap=0.35, legend_traceorder="normal")
        fig_comp.update_xaxes(title="쉼터 수(곳)")
        fig_comp.update_yaxes(autorange="reversed", showgrid=False, tickfont=dict(color=INK, size=12),
                              ticktext=[f"{g}  {(1 - share[g]):.0%}" for g in order], tickvals=order)
        st.plotly_chart(fig_comp, width="stretch")
        st.caption("구 이름 옆 % = 실내 쉼터 중 회원제 비율 · 회원제 비율이 낮은 구부터 위에서 아래로")


# 8. 탭 4: 표·내려받기·기준
with tab_data:
    out = view[["구", "한파일", pop_col, "쉼터수", "쉼터지표", "우선대상", "부족분", "주의"]]
    out = out.sort_values(["우선대상", "부족분", "한파일"], ascending=False).round(1)
    st.dataframe(out, width="stretch", hide_index=True,
                 column_config={"쉼터지표": st.column_config.NumberColumn(f"{per} 쉼터", format="%.1f곳"),
                                "한파일": st.column_config.NumberColumn(format="%.1f일"),
                                "부족분": st.column_config.NumberColumn(format="%.0f곳")})
    st.download_button("현재 조건의 표를 CSV로 내려받기", out.to_csv(index=False).encode("utf-8-sig"),
                       file_name="seoul_coldwave_shelter.csv", mime="text/csv")
    left, right = st.columns(2, gap="large")
    with left:
        st.markdown("""
**집계 기준**
- **한파일**: 일최저기온이 기준 이하인 날 (기본 -12℃, 기상청 한파일수 정의). 지점별로 *관측된 날 중 비율*을 구해 구별 평균 후 겨울 일수로 환산
- **쉼터 지표**: 구별 쉼터 수 ÷ 기준 인구 × 1만
- **우선 지정 대상**: 한파일 > 서울 평균 *그리고* 쉼터 지표 < 서울 평균
- **쉼터 범위**: 실내 = 야외 방풍시설 제외 · 누구나 이용 = 실내 중 회원이용시설 제외
- 추위는 과거 5개 겨울의 경향, 쉼터·인구는 현재 기준 (구별 추위 순위는 겨울마다 거의 같음)
""")
    with right:
        st.markdown("""
**한계**
- 쉼터 수용 인원·면적 정보가 없어 **쉼터 수**로 비교 (큰 주민센터와 작은 경로당이 똑같이 1곳)
- 운영시간 정보 형식이 제각각이라 야간·주말 운영 여부는 반영하지 못함
- 서울 평균을 기준으로 한 상대 비교 · 구 안에서 쉼터까지의 거리는 반영하지 못함
- 구마다 기상 관측 지점 1~2곳 · 종로구는 지점이 없어 추위 비교에서 제외 · 올겨울 예보가 아님
""")

st.markdown("""
<div class="src">
출처 · 기상청 기상자료개방포털 방재기상관측(AWS) 일자료·지점정보 (서울 26개 지점, 2021-12 ~ 2026-02) ·
서울 열린데이터광장 「서울시 한파쉼터」(원본: 서울안전누리, 2026-11-30 기준) ·
서울특별시 「고령자현황」(주민등록인구통계, 2026년 3/4분기) · 구 경계: 통계청 2013 (southkorea/seoul-maps)
</div>
""", unsafe_allow_html=True)

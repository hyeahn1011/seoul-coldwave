"""서울 한파쉼터 배치 점검 — 산업데이터시각화 개인 프로젝트

사용자: 구청 복지·재난 담당자
결정:   한파쉼터를 어느 구에 더 배분할지
질문:   한파가 잦은 구는 고령 인구 대비 한파쉼터가 충분한가?
실행:   python -m streamlit run app.py
"""
import json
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
LABEL_SHIFT = {  # 산점도 라벨 위치 (x 이동, y 이동, 정렬) — 점이 붙어 있는 구만 따로 지정
    "성북구": (-10, 0, "right"), "동작구": (10, -12, "left"), "관악구": (10, 0, "left"),
    "서대문구": (-10, 12, "right"), "도봉구": (10, 0, "left"),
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
st.markdown('<div class="headline">한파가 잦은 구는 고령 인구 대비 한파쉼터가 충분한가?</div>', unsafe_allow_html=True)
st.markdown(
    '<div class="lede">지금까지의 한파쉼터 운영 현황을 보고 '
    '<b>필요한 구에 쉼터를 적절히 배분</b>할 수 있도록 돕는 대시보드입니다. '
    '과거 5개 겨울의 추위와 현재 쉼터·고령 인구를 비교합니다.</div>',
    unsafe_allow_html=True)

if len(need):
    names = ", ".join(need["구"].head(6)) + (f" 외 {len(need) - 6}개" if len(need) > 6 else "")
    gap = (f"<b>{len(need)}개 구</b>({names})는 서울 평균보다 춥지만 {per} 쉼터가 평균({my:.1f}곳)보다 적습니다. "
           f"이 구들을 평균 수준으로 맞추려면 쉼터 <b>{need['부족분'].sum():.0f}곳</b>을 더 지정해야 합니다.")
else:
    gap = "서울 평균보다 추운 구는 모두 쉼터가 평균 이상입니다."
st.markdown(f'<div class="finding">{gap}</div>', unsafe_allow_html=True)

c1, c2, c3, c4 = st.columns(4)
c1.metric("서울 평균 한파일", f"{mx:.1f}일", help="구별 한파일의 평균 (종로구 제외)")
c2.metric("가장 추운 구", f"{coldest['구']} {coldest['한파일']:.1f}일")
c3.metric(f"{per} 쉼터", f"{my:.1f}곳", help="25개 구의 서울 평균. 우선 대상을 가르는 기준선")
c4.metric("우선 지정 대상", f"{len(need)}개 구 · {need['부족분'].sum():.0f}곳",
          help="서울 평균보다 춥고 쉼터는 적은 구 / 평균 수준까지 더 필요한 쉼터 수")

st.write("")
tab_where, tab_member, tab_data = st.tabs(["어디에 늘릴까", "회원제 문제", "데이터와 기준"])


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
            show = show.reindex(view.sort_values("우선대상").index)
            # 점 = 구 하나 · 색 = 우선 지정 대상 여부 (10주차 3-1 산점도와 툴팁)
            sc = view.assign(구분=view["우선대상"].map({True: "우선 지정 대상", False: "그 외"}))
            sc = sc.sort_values("우선대상")  # 회색 점을 먼저 그려 주황 점이 위에 오게
            x_max, y_max = sc["한파일"].max() * 1.12 + 0.5, sc["쉼터지표"].max() * 1.15
            fig_sc = px.scatter(sc, x="한파일", y="쉼터지표", color="구분",
                                color_discrete_map={"우선 지정 대상": ORANGE, "그 외": GRAY},
                                hover_data=["구", "쉼터수", "주의"],
                                labels={"한파일": "한파일(일)", "쉼터지표": f"{per} 쉼터 수(곳)",
                                        "쉼터수": "쉼터 수", "구분": "구분"})
            # 한 계열만 강조 (10주차 4-1): 우선 지정 대상만 점을 크게
            fig_sc.update_traces(marker_size=9, marker_line_color="white", marker_line_width=2)
            fig_sc.update_traces(marker_size=12, selector={"name": "우선 지정 대상"})
            # 기준선 (10주차 4-2): 서울 평균 두 개로 네 칸을 나눔
            fig_sc.add_vline(x=mx, line_dash="dot", line_color="#9a9a9a", line_width=1)
            fig_sc.add_hline(y=my, line_dash="dot", line_color="#9a9a9a", line_width=1)
            # 직접 라벨 (10주차 4-4): 필요한 구에만 이름
            for _, row in sc[show].iterrows():
                dx, dy, anchor = LABEL_SHIFT.get(row["구"], (0, 14, "center"))
                fig_sc.add_annotation(x=row["한파일"], y=row["쉼터지표"], text=row["라벨"], showarrow=False,
                                      xshift=dx, yshift=dy, xanchor=anchor,
                                      font=dict(color=INK if row["우선대상"] else INK2, size=12))
            # 주석 (10주차 4-4)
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
            # 가로 막대: 큰 값이 위로, 0에서 시작, 막대 끝에 값 (5주차 4-2 · 10주차 3-2)
            bar["라벨"] = bar["부족분"].round(0).astype(int).astype(str) + "곳"
            fig_bar = px.bar(bar, x="부족분", y="구", orientation="h", text="라벨",
                             hover_data=["한파일", "쉼터수", "쉼터지표"],
                             labels={"부족분": "부족한 쉼터(곳)", "구": "", "쉼터지표": f"{per} 쉼터"})
            fig_bar.update_traces(marker_color=ORANGE, textposition="outside", textfont=dict(color=INK, size=13))
            style(fig_bar, 60 + 42 * len(bar))
            fig_bar.update_layout(bargap=0.45)
            fig_bar.update_xaxes(range=[0, bar["부족분"].max() * 1.2], showgrid=False, showticklabels=False)
            fig_bar.update_yaxes(showgrid=False, tickfont=dict(color=INK, size=13))
            st.plotly_chart(fig_bar, width="stretch")
            st.caption(f"부족분 = (서울 평균 − 해당 구) × {pop_label} ÷ 1만 · 합계 {need['부족분'].sum():.0f}곳")


# 6. 탭 2: 쉼터 구성 (회원제 비중)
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
        # 긴 형식 표(구 · 종류 · 쉼터수)를 px.bar에 넣으면 종류별로 막대가 쌓임 (4주차 긴 표 · 10주차 3-2)
        order = share.sort_values(ascending=False).index.tolist()
        kinds = ["누구나 이용", "회원제", "야외 방풍시설"]
        comp["순서"] = comp["구"].map({g: i for i, g in enumerate(order)})
        comp["종류순서"] = comp["종류"].map({k: i for i, k in enumerate(kinds)})
        comp = comp.sort_values(["종류순서", "순서"])
        comp["구 (회원제 비율)"] = comp["구"] + "  " + (1 - comp["구"].map(share)).map("{:.0%}".format)
        fig_comp = px.bar(comp, x="쉼터수", y="구 (회원제 비율)", color="종류", orientation="h",
                          color_discrete_map={"누구나 이용": BLUE, "회원제": BLUE_LIGHT, "야외 방풍시설": "#dcdad3"},
                          labels={"쉼터수": "쉼터 수(곳)", "구 (회원제 비율)": ""})
        fig_comp.update_traces(marker_line_color="white", marker_line_width=2)
        style(fig_comp, 700, legend=True)
        fig_comp.update_layout(bargap=0.35)
        fig_comp.update_yaxes(autorange="reversed", showgrid=False, tickfont=dict(color=INK, size=12))
        st.plotly_chart(fig_comp, width="stretch")
        st.caption("구 이름 옆 % = 실내 쉼터 중 회원제 비율 · 회원제 비율이 낮은 구부터 위에서 아래로")


# 7. 탭 3: 표·내려받기·기준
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
- 쉼터 수용 인원·면적 정보가 없어 **쉼터 수**로 비교 (큰 주민센터와 작은 경로당이 똑같이 1곳) · 운영시간 형식이 제각각이라 야간·주말 운영 여부는 반영하지 못함
- 구 단위로 개수만 세서 **구 안에서 쉼터까지의 거리**는 반영하지 못함 (걸어갈 쉼터가 없는 동네는 찾지 못함)
- 서울 평균을 기준으로 한 **상대 비교** · 부족분은 얼마나 추운지를 반영하지 않음
- 쉼터 목록이 **실제 운영과 다를 수 있음** (공사로 문 닫은 경로당이 쉼터로 안내된 사례 보도, 2026.1)
- 구마다 기상 관측 지점 1~2곳 · 종로구는 지점이 없어 추위 비교에서 제외 · 추위는 과거 5개 겨울, 쉼터·인구는 현재 자료 · 올겨울 예보가 아님
""")

st.markdown("""
<div class="src">
출처 · 기상청 기상자료개방포털 방재기상관측(AWS) 일자료·지점정보 (서울 26개 지점, 2021-12 ~ 2026-02) ·
서울 열린데이터광장 「서울시 한파쉼터」(원본: 서울안전누리, 2026-11-30 기준) ·
서울특별시 「고령자현황」(주민등록인구통계, 2026년 3/4분기) · 구 경계: 통계청 2013 (southkorea/seoul-maps)
</div>
""", unsafe_allow_html=True)

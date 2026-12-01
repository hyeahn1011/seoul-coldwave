"""원자료(raw/)를 앱용 데이터(data/)로 정리하는 스크립트.

입력 (raw/, 각 사이트에서 받은 그대로)
  - aws.csv          기상청 방재기상관측(AWS) 일자료, 서울 전 지점, 2021-11-01 ~ 2026-03-31
  - stations.csv     기상청 메타데이터 > 지점정보 (서울 AWS, 위치 변경 이력 포함)
  - shelters_raw.csv 서울 열린데이터광장 「서울시 한파쉼터」(원본: 서울안전누리), 2026-11-30 기준
  - elderly_raw.csv  서울 열린데이터광장 「고령자현황」(주민등록인구통계), 2026년 3/4분기

출력 (data/)
  - aws_daily.csv  날짜·지점·구·최저/최고기온·일강수량
  - stations.csv   분석에 쓰는 기상 관측 지점의 현재 위치
  - shelters.csv   한파쉼터 1곳당 1행: 구, 시설구분, 실내 여부, 누구나 이용 여부, 좌표
  - elderly.csv    구별 전체 인구, 65세 이상 인구

실행: python prepare_data.py
"""
from pathlib import Path

import pandas as pd

HERE = Path(__file__).parent
RAW, OUT = HERE / "raw", HERE / "data"
OUT.mkdir(exist_ok=True)

# ── 1. 기상 관측 ────────────────────────────────────────────
EXCLUDE = {418: "한강"}  # 여의도 둔치, 생활권 대표성 없음

st = pd.read_csv(RAW / "stations.csv", encoding="cp949")
st = st.iloc[:, [0, 1, 2, 3, 4, 6, 7, 8]]
st.columns = ["지점", "시작일", "종료일", "지점명", "주소", "위도", "경도", "고도"]
st["구"] = st["주소"].str.extract(r"서울특별시\s+(\S+구)")
current = st[st["종료일"].isna()].drop_duplicates("지점")[["지점", "지점명", "구", "위도", "경도", "고도"]]

aws = pd.read_csv(RAW / "aws.csv", encoding="cp949").iloc[:, [0, 2, 4, 6, 8]]
aws.columns = ["지점", "날짜", "최저기온", "최고기온", "일강수량"]
aws["날짜"] = pd.to_datetime(aws["날짜"])
aws = aws[~aws["지점"].isin(EXCLUDE)].merge(current[["지점", "지점명", "구"]], on="지점")
aws.sort_values(["지점", "날짜"]).to_csv(OUT / "aws_daily.csv", index=False, encoding="utf-8")
current[current["지점"].isin(aws["지점"].unique())].to_csv(OUT / "stations.csv", index=False, encoding="utf-8")

# ── 2. 한파쉼터 ─────────────────────────────────────────────
sh = pd.read_csv(RAW / "shelters_raw.csv", encoding="cp949")
sh["구"] = sh["도로명주소"].str.extract(r"서울특별시\s+(\S+구)")
sh["시설구분2"] = sh["시설구분2"].str.replace("?", "·", regex=False)  # 원본의 가운뎃점 깨짐 복원
sh["실내"] = sh["시설구분1"] != "야외시설"                 # 버스정류소 방풍텐트·온열의자 제외
sh["누구나"] = sh["실내"] & (sh["시설구분2"] != "회원이용시설")  # 회원제 경로당 등 제외
sh = sh[["쉼터명칭", "구", "시설구분1", "시설구분2", "실내", "누구나", "위도", "경도"]]
assert sh["구"].notna().all(), "구를 찾지 못한 쉼터가 있습니다"
sh.to_csv(OUT / "shelters.csv", index=False, encoding="utf-8")

# ── 3. 고령 인구 ────────────────────────────────────────────
pop = pd.read_csv(RAW / "elderly_raw.csv", encoding="utf-8-sig", header=None, skiprows=4)
pop = pop.iloc[:, [1, 2, 5]]
pop.columns = ["구", "전체인구", "고령인구"]  # 고령인구 = 65세 이상 소계(내국인 + 등록외국인)
pop = pop[pop["구"] != "소계"]
pop.to_csv(OUT / "elderly.csv", index=False, encoding="utf-8")

print(f"기상: {len(aws):,}행, 지점 {aws['지점'].nunique()}개")
print(f"쉼터: {len(sh):,}곳 (실내 {sh['실내'].sum():,}, 누구나 이용 실내 {sh['누구나'].sum():,})")
print(f"인구: {len(pop)}개 구, 65세 이상 합계 {pop['고령인구'].sum():,}명")

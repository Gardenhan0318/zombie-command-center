
import streamlit as st
import pandas as pd
import numpy as np
import pydeck as pdk
from pathlib import Path
from datetime import datetime, timedelta
from streamlit_autorefresh import st_autorefresh

st.set_page_config(
    page_title="K-ZOMBIE 중앙재난대책본부",
    page_icon="🧟",
    layout="wide",
    initial_sidebar_state="expanded"
)

st.markdown("""
<style>
    .block-container {
        padding-top: 1.2rem;
        padding-bottom: 2rem;
    }
    .main-title {
        font-size: 34px;
        font-weight: 900;
        letter-spacing: -0.5px;
        margin-bottom: 0.1rem;
    }
    .sub-title {
        font-size: 15px;
        color: #8A8F98;
        margin-bottom: 1rem;
    }
    .alert-box {
        padding: 14px 18px;
        border-radius: 14px;
        border: 1px solid rgba(255,255,255,0.14);
        background: linear-gradient(135deg, rgba(255,67,67,0.18), rgba(255,180,0,0.10));
        margin-bottom: 1rem;
    }
    .live-pill {
        display:inline-block;
        padding: 5px 10px;
        border-radius: 999px;
        background: rgba(255, 54, 54, 0.18);
        border: 1px solid rgba(255, 54, 54, 0.45);
        font-size: 13px;
        font-weight: 700;
    }
    div[data-testid="stMetricValue"] {
        font-size: 27px;
        font-weight: 800;
    }
    div[data-testid="stDataFrame"] {
        border-radius: 16px;
        overflow: hidden;
    }
</style>
""", unsafe_allow_html=True)

DATA_DIR = Path(__file__).parent / "data"

@st.cache_data
def load_base_data():
    region = pd.read_csv(DATA_DIR / "region.csv")
    pathogen = pd.read_csv(DATA_DIR / "pathogen.csv")
    person = pd.read_csv(DATA_DIR / "person.csv")
    region_pathogen = pd.read_csv(DATA_DIR / "region_pathogen.csv")
    infection_route = pd.read_csv(DATA_DIR / "infection_route.csv")
    resource = pd.read_csv(DATA_DIR / "resource.csv")
    return region, pathogen, person, region_pathogen, infection_route, resource

base_region, pathogen, person, base_region_pathogen, base_infection_route, base_resource = load_base_data()

# 지역 좌표
coords = pd.DataFrame({
    "region_name": [
        "서울특별시", "부산광역시", "대구광역시", "인천광역시", "광주광역시",
        "대전광역시", "울산광역시", "세종특별자치시", "수원시", "원주시"
    ],
    "lat": [37.5665, 35.1796, 35.8714, 37.4563, 35.1595, 36.3504, 35.5384, 36.4800, 37.2636, 37.3422],
    "lon": [126.9780, 129.0756, 128.6014, 126.7052, 126.8526, 127.3845, 129.3114, 127.2890, 127.0286, 127.9202],
})

# 세션 상태 초기화
if "tick" not in st.session_state:
    st.session_state.tick = 0

if "boost" not in st.session_state:
    st.session_state.boost = 0

if "event_log" not in st.session_state:
    st.session_state.event_log = []

# 사이드바 설정
with st.sidebar:
    st.header("🧟 대책본부 제어판")

    realtime_mode = st.toggle("실시간 데이터 증가 모드", value=True)
    auto_refresh = st.toggle("자동 갱신", value=True)
    refresh_sec = st.slider("갱신 주기 초", 3, 30, 5)
    spread_speed = st.slider("확산 속도", 1, 5, 2)

    st.caption("새로고침될 때마다 감염자 수 병상 사용량 감염 경로 자원 소모량이 증가하는 발표용 시뮬레이션입니다")

    col_a, col_b = st.columns(2)

    with col_a:
        if st.button("감염 급증", use_container_width=True):
            st.session_state.boost += 10
            st.session_state.event_log.insert(
                0,
                f"{datetime.now().strftime('%H:%M:%S')} 감염 급증 이벤트 발생"
            )

    with col_b:
        if st.button("초기화", use_container_width=True):
            st.session_state.tick = 0
            st.session_state.boost = 0
            st.session_state.event_log = []
            st.rerun()

    st.divider()

# 자동 새로고침
if auto_refresh:
    st_autorefresh(interval=refresh_sec * 1000, key="zombie_realtime_refresh")

# 실시간 모드일 때 갱신 횟수 증가
if realtime_mode:
    st.session_state.tick += 1

tick = st.session_state.tick
rng = np.random.default_rng(seed=20260512 + tick)

# 원본 데이터 복사
region = base_region.copy()
resource = base_resource.copy()
region_pathogen = base_region_pathogen.copy()
infection_route = base_infection_route.copy()

# 실시간 데이터 증가 시뮬레이션
if realtime_mode:
    city_weight = rng.uniform(0.6, 1.8, len(region))

    new_cases = np.ceil(
        spread_speed * city_weight
        + region["infection_growth_rate"] / 20
        + st.session_state.boost / 10
    ).astype(int)

    region["new_cases_live"] = new_cases

    region["infected_count"] = region["infected_count"] + tick * new_cases

    region["infection_growth_rate"] = (
        region["infection_growth_rate"]
        + rng.uniform(0.05, 0.7, len(region)) * tick / 4
    ).round(2)

    region["used_beds"] = np.minimum(
        region["total_beds"],
        region["used_beds"] + np.ceil(
            tick * new_cases * rng.uniform(0.15, 0.45, len(region))
        ).astype(int)
    )

    region["medicine_stock"] = np.maximum(
        0,
        region["medicine_stock"] - tick * new_cases * rng.integers(1, 4, len(region))
    )

    region["vaccine_stock"] = np.maximum(
        0,
        region["vaccine_stock"] - tick * new_cases * rng.integers(1, 3, len(region))
    )

    # 지역별 병원체 확진 케이스 증가
    for idx in region_pathogen.index:
        region_pathogen.loc[idx, "confirmed_cases"] += int(
            rng.integers(0, 1 + spread_speed + tick % 3)
        )

    # 자원 소모 및 필요량 증가
    resource = resource.merge(
        region[["region_id", "new_cases_live"]],
        on="region_id",
        how="left"
    )

    consume_factor = resource["resource_type"].map({
        "Medical Staff": 0.05,
        "Bed": 0.25,
        "Medicine": 1.4,
        "Vaccine": 1.8,
        "PPE": 2.5
    }).fillna(1.0)

    add_needed = np.ceil(
        resource["new_cases_live"] * consume_factor * (1 + tick / 30)
    ).astype(int)

    resource["expected_needed_amount"] = resource["expected_needed_amount"] + add_needed

    resource["available_amount"] = np.maximum(
        0,
        resource["available_amount"] - np.ceil(
            add_needed * rng.uniform(0.15, 0.55, len(resource))
        ).astype(int)
    )

    resource = resource.drop(columns=["new_cases_live"])

    # 감염 경로 누적 증가
    places = [
        "서울역", "응급대피소", "종합병원", "지하상가", "대학 캠퍼스", "시청",
        "전통시장", "아파트 단지", "버스터미널", "체육센터", "지역 보건소", "지하철 3호선"
    ]

    live_routes = []
    start_id = int(infection_route["route_id"].max()) + 1
    live_n = min(150, tick * spread_speed * 4 + st.session_state.boost)

    for i in range(live_n):
        infector = int(rng.integers(1, 1001))
        infected = int(rng.integers(1, 1001))

        if infector == infected:
            infected = (infected % 1000) + 1

        rid = int(rng.choice(region["region_id"]))

        live_routes.append([
            start_id + i,
            infector,
            infected,
            rng.choice(places),
            (datetime.now() - timedelta(minutes=int(rng.integers(0, 180)))).strftime("%Y-%m-%d"),
            rid
        ])

    if live_routes:
        infection_route = pd.concat(
            [
                infection_route,
                pd.DataFrame(live_routes, columns=infection_route.columns)
            ],
            ignore_index=True
        )

else:
    region["new_cases_live"] = 0

# 위험 점수 계산
risk = (
    region_pathogen
    .merge(region, on="region_id", how="left")
    .merge(pathogen, on="pathogen_id", how="left")
)

risk["infection_rate"] = risk["infected_count"] / risk["population"] * 100
risk["bed_usage_rate"] = risk["used_beds"] / risk["total_beds"] * 100
risk["density_score"] = risk["population_density"] / 1000

risk["total_risk_score"] = (
    risk["infection_rate"] * 0.20
    + risk["infection_growth_rate"] * 0.20
    + risk["bed_usage_rate"] * 0.20
    + risk["density_score"] * 0.10
    + risk["transmission_power"] * 0.15
    + risk["fatality_rate"] * 0.10
    + risk["mutation_risk"] * 0.05
).round(2)

def risk_level(score):
    if score >= 80:
        return "심각"
    elif score >= 50:
        return "경계"
    return "주의"

region_risk = (
    risk.groupby(["region_id", "region_name"], as_index=False)
    .agg(
        max_risk_score=("total_risk_score", "max"),
        main_pathogen=("pathogen_name", "first"),
        infection_rate=("infection_rate", "max"),
        bed_usage_rate=("bed_usage_rate", "max"),
        infection_growth_rate=("infection_growth_rate", "max"),
        infected_count=("infected_count", "max"),
        new_cases_live=("new_cases_live", "max")
    )
)

region_risk["risk_level"] = region_risk["max_risk_score"].apply(risk_level)
region_risk = region_risk.merge(coords, on="region_name", how="left")

# 자원 부족 계산
resource_region = resource.merge(
    region[["region_id", "region_name"]],
    on="region_id",
    how="left"
)

resource_region["shortage_amount"] = (
    resource_region["expected_needed_amount"] - resource_region["available_amount"]
).clip(lower=0)

resource_region["shortage_status"] = np.where(
    resource_region["shortage_amount"] > 0,
    "부족",
    "충분"
)

# 슈퍼 전파자 계산
spreader = (
    infection_route
    .groupby("infector_id", as_index=False)
    .agg(spread_count=("infected_person_id", "count"))
    .merge(
        person[["person_id", "person_name", "region_id"]],
        left_on="infector_id",
        right_on="person_id",
        how="left"
    )
    .merge(
        region[["region_id", "region_name"]],
        on="region_id",
        how="left"
    )
    .sort_values("spread_count", ascending=False)
)

spreader["spreader_level"] = np.where(
    spreader["spread_count"] >= 10,
    "고위험 슈퍼 전파자",
    np.where(
        spreader["spread_count"] >= 5,
        "중위험 전파자",
        "일반 전파자"
    )
)

# 필터
with st.sidebar:
    selected_levels = st.multiselect(
        "위험 등급 필터",
        ["심각", "경계", "주의"],
        default=["심각", "경계", "주의"]
    )

    selected_city = st.selectbox(
        "도시 선택",
        ["전체"] + region_risk["region_name"].tolist()
    )

    st.divider()
    st.markdown("### 실시간 이벤트 로그")

    if st.session_state.event_log:
        for event in st.session_state.event_log[:5]:
            st.caption(event)
    else:
        st.caption("아직 수동 이벤트 없음")

filtered_risk = region_risk[region_risk["risk_level"].isin(selected_levels)].copy()

if selected_city != "전체":
    filtered_risk = filtered_risk[filtered_risk["region_name"] == selected_city]

# 헤더
st.markdown(
    '<div class="main-title">🧟 K-ZOMBIE 중앙재난대책본부 실시간 상황판</div>',
    unsafe_allow_html=True
)

st.markdown(
    '<div class="sub-title">SQL 기반 감염 위험도 분석 · 슈퍼 전파자 탐지 · 의료 자원 최적 배분 모니터링 시스템</div>',
    unsafe_allow_html=True
)

st.markdown(
    f"""
    <div class="alert-box">
    <span class="live-pill">LIVE</span>
    &nbsp; 현재 시각 {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} 기준
    데이터 갱신 {tick}회 진행 · 신규 감염 추정 {int(region["new_cases_live"].sum())}명
    </div>
    """,
    unsafe_allow_html=True
)

run_allocation = st.button("🚨 자원 배분 실행", use_container_width=True)

# KPI
total_infected = int(region["infected_count"].sum())
new_infected = int(region["new_cases_live"].sum())
severe_count = int((region_risk["risk_level"] == "심각").sum())
warning_count = int((region_risk["risk_level"] == "경계").sum())
shortage_count = int((resource_region["shortage_amount"] > 0).sum())
route_count = int(len(infection_route))
route_increase = max(0, route_count - len(base_infection_route))

c1, c2, c3, c4, c5 = st.columns(5)

c1.metric("전체 감염 의심/확진", f"{total_infected:,}명", f"+{new_infected}")
c2.metric("심각 지역", f"{severe_count}개", "위험 점수 80 이상")
c3.metric("경계 지역", f"{warning_count}개", "위험 점수 50 이상")
c4.metric("부족 자원 항목", f"{shortage_count}개", "부족 경고")
c5.metric("누적 감염 경로", f"{route_count:,}건", f"+{route_increase}")

# 탭 구성
tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs([
    "🗺️ 전국 위험 지도",
    "📈 실시간 추이",
    "📊 위험도 분석",
    "🚑 자원 배분",
    "🧬 병원체 대응",
    "🧍 슈퍼 전파자"
])

with tab1:
    st.subheader("전국 도시별 감염 위험도 지도")

    map_df = filtered_risk.dropna(subset=["lat", "lon"]).copy()

    map_df["radius"] = (map_df["max_risk_score"] * 850).clip(lower=25000)

    map_df["color"] = map_df["risk_level"].map({
        "심각": [230, 50, 50, 180],
        "경계": [240, 180, 40, 170],
        "주의": [50, 190, 90, 160],
    })

    if len(map_df) > 0:
        layer = pdk.Layer(
            "ScatterplotLayer",
            map_df,
            get_position="[lon, lat]",
            get_radius="radius",
            get_fill_color="color",
            pickable=True,
        )

        view_state = pdk.ViewState(
            latitude=36.4,
            longitude=127.8,
            zoom=6,
            pitch=35
        )

        tooltip = {
            "html": """
            <b>{region_name}</b><br/>
            위험 점수: {max_risk_score}<br/>
            등급: {risk_level}<br/>
            감염자: {infected_count}명<br/>
            신규 감염 추정: {new_cases_live}명
            """,
            "style": {
                "backgroundColor": "rgba(20,20,20,0.85)",
                "color": "white"
            }
        }

        st.pydeck_chart(
            pdk.Deck(
                layers=[layer],
                initial_view_state=view_state,
                tooltip=tooltip
            )
        )
    else:
        st.info("선택한 조건에 해당하는 지역이 없습니다")

with tab2:
    st.subheader("실시간 데이터 증가 추이")

    minutes = list(range(max(0, tick - 12), tick + 1))

    if len(minutes) < 2:
        minutes = [0, 1]

    trend = pd.DataFrame({
        "갱신 횟수": minutes,
        "전체 감염자": [
            int(base_region["infected_count"].sum() + m * max(1, spread_speed) * 18 + st.session_state.boost * m)
            for m in minutes
        ],
        "누적 감염 경로": [
            int(len(base_infection_route) + m * spread_speed * 4 + st.session_state.boost)
            for m in minutes
        ],
        "부족 자원 항목": [
            min(50, int(10 + m * 1.2 + spread_speed * 3))
            for m in minutes
        ],
    })

    st.line_chart(trend.set_index("갱신 횟수"))

    st.caption("자동 갱신을 켜두면 감염자 수 감염 경로 자원 부족 항목이 계속 증가하는 것처럼 표시됩니다")

with tab3:
    st.subheader("지역별 최종 위험도 분석 결과")

    display = (
        filtered_risk[
            [
                "region_name",
                "main_pathogen",
                "infected_count",
                "new_cases_live",
                "infection_rate",
                "infection_growth_rate",
                "bed_usage_rate",
                "max_risk_score",
                "risk_level"
            ]
        ]
        .rename(columns={
            "region_name": "지역명",
            "main_pathogen": "주요 병원체",
            "infected_count": "감염자 수",
            "new_cases_live": "신규 감염 추정",
            "infection_rate": "감염률",
            "infection_growth_rate": "감염 증가율",
            "bed_usage_rate": "병상 사용률",
            "max_risk_score": "위험 점수",
            "risk_level": "위험 등급",
        })
        .sort_values("위험 점수", ascending=False)
    )

    st.dataframe(display, use_container_width=True, hide_index=True)
    st.bar_chart(display.set_index("지역명")["위험 점수"])

with tab4:
    st.subheader("의료 자원 부족 경고 및 배분 우선순위")

    allocation = region_risk[
        ["region_id", "region_name", "max_risk_score", "risk_level", "infected_count"]
    ].copy()

    allocation["의료진 배정"] = np.where(
        allocation["risk_level"] == "심각",
        np.ceil(allocation["infected_count"] * 0.18),
        np.where(
            allocation["risk_level"] == "경계",
            np.ceil(allocation["infected_count"] * 0.10),
            np.ceil(allocation["infected_count"] * 0.04)
        )
    ).astype(int)

    allocation["병상 배정"] = np.where(
        allocation["risk_level"] == "심각",
        np.ceil(allocation["infected_count"] * 0.45),
        np.where(
            allocation["risk_level"] == "경계",
            np.ceil(allocation["infected_count"] * 0.25),
            np.ceil(allocation["infected_count"] * 0.10)
        )
    ).astype(int)

    allocation["치료제 배정"] = np.where(
        allocation["risk_level"] == "심각",
        np.ceil(allocation["infected_count"] * 3.0),
        np.where(
            allocation["risk_level"] == "경계",
            np.ceil(allocation["infected_count"] * 2.0),
            np.ceil(allocation["infected_count"] * 1.0)
        )
    ).astype(int)

    allocation["백신 배정"] = np.where(
        allocation["risk_level"] == "심각",
        np.ceil(allocation["infected_count"] * 4.0),
        np.where(
            allocation["risk_level"] == "경계",
            np.ceil(allocation["infected_count"] * 2.5),
            np.ceil(allocation["infected_count"] * 1.2)
        )
    ).astype(int)

    if run_allocation:
        st.success("자원 배분 계산 완료: 실시간 증가 데이터를 반영해 의료진 병상 치료제 백신 배분량을 재산출했습니다")

    allocation_display = (
        allocation[
            [
                "region_name",
                "max_risk_score",
                "risk_level",
                "의료진 배정",
                "병상 배정",
                "치료제 배정",
                "백신 배정"
            ]
        ]
        .rename(columns={
            "region_name": "지역명",
            "max_risk_score": "위험 점수",
            "risk_level": "위험 등급"
        })
        .sort_values("위험 점수", ascending=False)
    )

    st.dataframe(allocation_display, use_container_width=True, hide_index=True)

    st.markdown("#### 자원 부족 경고")

    shortage_display = (
        resource_region[resource_region["shortage_amount"] > 0]
        [
            [
                "region_name",
                "resource_type",
                "available_amount",
                "expected_needed_amount",
                "shortage_amount",
                "shortage_status"
            ]
        ]
        .rename(columns={
            "region_name": "지역명",
            "resource_type": "자원 종류",
            "available_amount": "사용 가능 수량",
            "expected_needed_amount": "예상 필요 수량",
            "shortage_amount": "부족 수량",
            "shortage_status": "상태"
        })
        .sort_values("부족 수량", ascending=False)
    )

    st.dataframe(shortage_display, use_container_width=True, hide_index=True)

with tab5:
    st.subheader("병원체별 대응 전략")

    pathogen_response = pathogen.copy()

    pathogen_response["전파 대응"] = np.select(
        [
            pathogen_response["transmission_type"].eq("Airborne"),
            pathogen_response["transmission_type"].eq("Contact"),
            pathogen_response["transmission_type"].eq("Blood")
        ],
        [
            "마스크 착용 환기 강화 이동 제한",
            "보호장비 소독 접촉자 추적",
            "의료 처치 관리 혈액 접촉 통제"
        ],
        default="기본 방역"
    )

    pathogen_response["치명률 대응"] = np.where(
        pathogen_response["fatality_rate"] >= 50,
        "중환자 병상 숙련 의료진 우선",
        np.where(
            pathogen_response["fatality_rate"] >= 30,
            "입원 병상 치료제 확보",
            "경증 모니터링 중심"
        )
    )

    pathogen_response["변이 대응"] = np.where(
        pathogen_response["mutation_risk"] >= 80,
        "변이 감시 강화 백신 효과 모니터링",
        np.where(
            pathogen_response["mutation_risk"] >= 50,
            "정기 변이 추적",
            "일반 감시"
        )
    )

    pathogen_display = pathogen_response.rename(columns={
        "pathogen_name": "병원체",
        "virus_type": "바이러스 유형",
        "transmission_type": "전파 방식",
        "transmission_power": "전파력",
        "fatality_rate": "치명률",
        "mutation_risk": "변이 가능성",
        "has_treatment": "치료제",
        "has_vaccine": "백신"
    })

    st.dataframe(
        pathogen_display[
            [
                "병원체",
                "바이러스 유형",
                "전파 방식",
                "전파력",
                "치명률",
                "변이 가능성",
                "치료제",
                "백신",
                "전파 대응",
                "치명률 대응",
                "변이 대응"
            ]
        ],
        use_container_width=True,
        hide_index=True
    )

with tab6:
    st.subheader("슈퍼 전파자 탐지 결과")

    st.dataframe(
        spreader[
            [
                "infector_id",
                "person_name",
                "region_name",
                "spread_count",
                "spreader_level"
            ]
        ]
        .head(20)
        .rename(columns={
            "infector_id": "감염자 ID",
            "person_name": "이름",
            "region_name": "지역",
            "spread_count": "전파 인원",
            "spreader_level": "위험 등급"
        }),
        use_container_width=True,
        hide_index=True
    )

    st.markdown("#### 감염 장소별 위험도")

    place = (
        infection_route
        .groupby("infection_place", as_index=False)
        .agg(infection_event_count=("route_id", "count"))
        .sort_values("infection_event_count", ascending=False)
    )

    place["대응 전략"] = np.where(
        place["infection_event_count"] >= 80,
        "집중 폐쇄 및 방역 필요",
        np.where(
            place["infection_event_count"] >= 40,
            "방역 인력 배치 필요",
            "일반 모니터링"
        )
    )

    st.dataframe(
        place.rename(columns={
            "infection_place": "감염 장소",
            "infection_event_count": "감염 발생 건수"
        }),
        use_container_width=True,
        hide_index=True
    )

st.divider()

st.caption(
    "실시간 증가 모드는 발표용 시뮬레이션입니다 실제 운영 환경에서는 DB에 신규 감염 데이터가 INSERT되고 대시보드는 SQL 결과를 주기적으로 조회하는 구조로 확장할 수 있습니다"
)

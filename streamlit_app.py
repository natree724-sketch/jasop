import streamlit as st
import sqlite3
import pandas as pd
from datetime import datetime, timedelta
import time

# 페이지 설정
st.set_page_config(page_title="자습실 예약 시스템", page_icon="📚", layout="wide")

# 데이터베이스 초기화
def init_db():
    conn = sqlite3.connect('studyroom.db', check_same_thread=False)
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS students 
                 (student_id TEXT PRIMARY KEY, name TEXT)''')
    c.execute('''CREATE TABLE IF NOT EXISTS seats 
                 (id INTEGER PRIMARY KEY, student_id TEXT, start_time TEXT, end_time TEXT)''')
    c.execute('''CREATE TABLE IF NOT EXISTS logs 
                 (id INTEGER PRIMARY KEY AUTOINCREMENT, student_id TEXT, action TEXT, seat_id INTEGER, timestamp DATETIME DEFAULT CURRENT_TIMESTAMP)''')
    
    # 좌석 50개 초기화
    c.execute("SELECT COUNT(*) FROM seats")
    if c.fetchone()[0] == 0:
        for i in range(1, 51):
            c.execute("INSERT INTO seats (id, student_id, start_time, end_time) VALUES (?, NULL, NULL, NULL)", (i,))
    conn.commit()
    return conn

conn = init_db()

# 만료된 좌석 자동 정리
def cleanup_expired_seats():
    now = datetime.now().isoformat()
    c = conn.cursor()
    c.execute("SELECT id, student_id FROM seats WHERE end_time < ?", (now,))
    expired = c.fetchall()
    for seat_id, student_id in expired:
        c.execute("INSERT INTO logs (student_id, action, seat_id) VALUES (?, ?, ?)", (student_id, "EXPIRED", seat_id))
        c.execute("UPDATE seats SET student_id = NULL, start_time = NULL, end_time = NULL WHERE id = ?", (seat_id,))
    conn.commit()

cleanup_expired_seats()

# 세션 상태 초기화
if 'user' not in st.session_state:
    st.session_state.user = None
if 'admin' not in st.session_state:
    st.session_state.admin = False

# 메인 화면
st.title("📚 자습실 출석체크 시스템")

# 사이드바 로그인/로그아웃
with st.sidebar:
    if st.session_state.user:
        st.success(f"로그인 중: {st.session_state.user['student_id']}")
        if st.button("로그아웃"):
            st.session_state.user = None
            st.rerun()
    elif not st.session_state.admin:
        st.subheader("학생 로그인")
        student_id = st.text_input("학번 입력")
        if st.button("로그인"):
            if student_id:
                c = conn.cursor()
                c.execute("SELECT * FROM students WHERE student_id = ?", (student_id,))
                student = c.fetchone()
                if not student:
                    c.execute("INSERT INTO students (student_id, name) VALUES (?, ?)", (student_id, f"학생_{student_id}"))
                    conn.commit()
                st.session_state.user = {"student_id": student_id}
                st.rerun()
            else:
                st.error("학번을 입력하세요.")
        
        st.divider()
        st.subheader("관리자 접속")
        admin_pw = st.text_input("관리자 비밀번호", type="password")
        if st.button("관리자 로그인"):
            if admin_pw == "1234":
                st.session_state.admin = True
                st.rerun()
            else:
                st.error("비밀번호가 틀렸습니다.")
    
    if st.session_state.admin:
        st.warning("관리자 모드")
        if st.button("관리자 로그아웃"):
            st.session_state.admin = False
            st.rerun()

# 본문 내용
if st.session_state.admin:
    # 관리자 페이지
    tab1, tab2, tab3 = st.tabs(["좌석 관리", "활동 로그", "학생 목록"])
    
    with tab1:
        st.subheader("실시간 좌석 제어")
        c = conn.cursor()
        c.execute("SELECT * FROM seats")
        seats = c.fetchall()
        
        cols = st.columns(10)
        for i, seat in enumerate(seats):
            seat_id, s_id, start, end = seat
            with cols[i % 10]:
                if s_id:
                    if st.button(f"🔴 {seat_id}", key=f"admin_seat_{seat_id}", help=f"사용자: {s_id}"):
                        c.execute("UPDATE seats SET student_id = NULL, start_time = NULL, end_time = NULL WHERE id = ?", (seat_id,))
                        c.execute("INSERT INTO logs (student_id, action, seat_id) VALUES (?, ?, ?)", (s_id, "ADMIN_RESET", seat_id))
                        conn.commit()
                        st.rerun()
                else:
                    st.button(f"⚪ {seat_id}", key=f"admin_seat_{seat_id}", disabled=True)

    with tab2:
        st.subheader("최근 활동 로그")
        logs_df = pd.read_sql_query("SELECT * FROM logs ORDER BY timestamp DESC LIMIT 100", conn)
        st.dataframe(logs_df, use_container_width=True)

    with tab3:
        st.subheader("등록된 학생")
        students_df = pd.read_sql_query("SELECT * FROM students", conn)
        st.dataframe(students_df, use_container_width=True)

elif st.session_state.user:
    # 학생 페이지
    st.subheader("좌석 현황 및 예약")
    
    c = conn.cursor()
    c.execute("SELECT * FROM seats")
    seats = c.fetchall()
    
    # 현재 내 예약 확인
    my_id = st.session_state.user['student_id']
    c.execute("SELECT id FROM seats WHERE student_id = ?", (my_id,))
    my_seat = c.fetchone()
    
    if my_seat:
        st.info(f"현재 {my_seat[0]}번 좌석을 이용 중입니다.")
        if st.button("좌석 반납하기", type="primary"):
            c.execute("UPDATE seats SET student_id = NULL, start_time = NULL, end_time = NULL WHERE id = ?", (my_seat[0],))
            c.execute("INSERT INTO logs (student_id, action, seat_id) VALUES (?, ?, ?)", (my_id, "CHECKOUT", my_seat[0]))
            conn.commit()
            st.success("반납되었습니다.")
            time.sleep(1)
            st.rerun()
    else:
        st.write("원하는 좌석을 선택하세요 (최대 2시간)")
        
    cols = st.columns(10)
    for i, seat in enumerate(seats):
        seat_id, s_id, start, end = seat
        with cols[i % 10]:
            if s_id:
                color = "orange" if s_id == my_id else "red"
                label = "내자리" if s_id == my_id else "사용중"
                st.button(f"{seat_id}\n{label}", key=f"seat_{seat_id}", disabled=True)
            else:
                if st.button(f"{seat_id}\n예약", key=f"seat_{seat_id}"):
                    if my_seat:
                        st.error("이미 예약된 좌석이 있습니다.")
                    else:
                        start_time = datetime.now().isoformat()
                        end_time = (datetime.now() + timedelta(hours=2)).isoformat()
                        c.execute("UPDATE seats SET student_id = ?, start_time = ?, end_time = ? WHERE id = ?", 
                                  (my_id, start_time, end_time, seat_id))
                        c.execute("INSERT INTO logs (student_id, action, seat_id) VALUES (?, ?, ?)", (my_id, "RESERVE", seat_id))
                        conn.commit()
                        st.success(f"{seat_id}번 예약 완료!")
                        time.sleep(1)
                        st.rerun()

else:
    st.info("왼쪽 사이드바에서 학번으로 로그인해주세요.")
    st.image("https://picsum.photos/800/400?grayscale", caption="자습실 전경")

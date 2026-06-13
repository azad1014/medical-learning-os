"""exam simulation - timed/scoring/analysis"""
from __future__ import annotations
import streamlit as st, json, random, time
from src.config.settings import settings
from src.database.connection import get_session, init_db
from src.database.models import ExamQuestion
from src.database.disease_repository import DiseaseRepository
from src.ui.components import page_header
from sqlalchemy import text

def render():
    page_header('\U0001f4da \u8003\u8bd5\u6a21\u62df', '\u8ba1\u65f6 | \u81ea\u52a8\u8bc4\u5206 | \u9519\u9898\u5206\u6790')
    settings.ensure_dirs(); init_db()
    s = get_session(); repo = DiseaseRepository(s)
    all_q = s.query(ExamQuestion).all()
    st.metric('\u603b\u9898\u5e93', len(all_q))
    count = st.slider('\u9898\u76ee\u6570', 5, 50, 20)
    minutes = st.slider('\u9650\u65f6(\u5206\u949f)', 5, 60, 15)
    if 'exam' not in st.session_state: st.session_state.exam = None
    if st.session_state.exam is None:
        if st.button('\U0001f3af \u5f00\u59cb\u8003\u8bd5', type='primary'):
            core = [q for q in all_q if s.execute(text('SELECT count(1) FROM disease_v2 WHERE id=:i AND level=\'CORE\''), {'i': q.disease_id}).scalar() > 0]
            other = [qq for qq in all_q if qq not in core]
            random.shuffle(core); random.shuffle(other)
            nc = min(len(core), int(count*0.8)); no = min(len(other), count-nc)
            sel = core[:nc] + other[:no]; random.shuffle(sel)
            st.session_state.exam = {'questions':sel,'idx':0,'start':time.time(),'end':time.time()+minutes*60,'correct':0,'wrong':0,'done':False,'wrong_ids':[],'weak':[]}
            st.rerun()
    else:
        ex = st.session_state.exam
        rem = max(0, int(ex['end']-time.time()))
        st.progress(ex['idx']/len(ex['questions']))
        st.caption(str(ex['idx']+1)+'/'+str(len(ex['questions']))+' | '+'\u5269'+str(rem//60)+':'+str(rem%60))
        if ex['done'] or rem <= 0:
            if rem <= 0: st.warning('\u65f6\u95f4\u5230')
            else: st.balloons()
            t = len(ex['questions']); cor = ex['correct']
            st.success('\u5f97\u5206: '+str(cor)+'/'+str(t)+' ('+str(round(cor/t*100,1))+'%)')
            if ex['wrong_ids']:
                st.subheader('\u9519\u9898')
                for wid in ex['wrong_ids'][:10]:
                    wq = s.query(ExamQuestion).get(wid)
                    if wq: st.markdown('- '+wq.question_text[:80]+' (\u6b63\u786e:'+wq.correct_answer+')')
            weak_ids = list(set(ex['weak']))[:10]
            if weak_ids: st.subheader('\u8584\u5f31\u75be\u75c5'); [st.markdown('  diseaseV2.id: '+str(w)) for w in weak_ids]
            if st.button('\U0001f504 \u65b0\u7684\u8003\u8bd5'): st.session_state.exam = None; st.rerun()
        else:
            q = ex['questions'][ex['idx']]
            st.markdown('**'+q.question_text+'**')
            opts = json.loads(q.options) if q.options else {}
            sel = st.radio('\u9009\u62e9\u7b54\u6848', list(opts.keys()) if opts else [], format_func=lambda x: x+'. '+opts.get(x,''), key='ex_'+str(ex['idx']))
            if st.button('\u786e\u8ba4\u4e0b\u4e00\u9898', type='primary'):
                if sel == q.correct_answer: ex['correct'] += 1
                else: ex['wrong'] += 1; ex['wrong_ids'].append(q.id); ex['weak'].append(q.disease_id)
                ex['idx'] += 1
                if ex['idx'] >= len(ex['questions']): ex['done'] = True
                st.rerun()
    s.close()
"""Interface HydroSense para leituras persistidas e demonstração identificada."""
from datetime import datetime, timedelta
import json
from pathlib import Path

import pandas as pd
import streamlit as st
from core import Store, LOCAL, period_bounds, demo_rows
from transport import Bridge, connection_settings

ASSETS = Path(__file__).parent / 'assets'
st.set_page_config(page_title='HydroSense', page_icon=str(ASSETS / 'hydrosense-simbolo.png'), layout='wide')
st.markdown("""<style>
.block-container {max-width:1200px;padding-top:1.5rem}
[data-testid="stSidebar"] {background:#0b2545}
[data-testid="stSidebar"] [data-testid="stWidgetLabel"] p,
[data-testid="stSidebar"] [data-testid="stRadio"] label p {color:#fff}
[data-testid="stSidebar"] [data-testid="stCaptionContainer"] p {color:#c6d9e9}
[data-testid="stSidebar"] .stButton button {color:#0b2545;background:#fff;border-color:#fff}
[data-testid="stSidebar"] .stButton button p {color:#0b2545}
[data-testid="stSidebar"] .stButton button:hover {background:#dff5fb}
[data-testid="stMetric"] {background:white;padding:1rem;border:1px solid #dce9f2;border-radius:16px}
h1,h2,h3,[data-testid="stMetricValue"] {color:#0b2545}
.hero {background:#0b2545;color:#fff;padding:1.25rem;border-radius:18px;margin-bottom:1.5rem}
.hero h1 {color:#fff;margin:0}
.hero p {color:#b9e7f5;margin:0}
@media(max-width:700px){.block-container{padding:1rem}}
</style>""", unsafe_allow_html=True)

@st.cache_resource
def resources():
    return Store('data/agua.sqlite3'), connection_settings()

@st.cache_resource
def bridge_resource(_store, config_json):
    return Bridge(_store, json.loads(config_json))

store, conn = resources()
with st.sidebar:
    st.image(str(ASSETS / 'hydrosense-logo-negativa.png'), width='stretch')
    page = st.radio('Navegação', ['Visão geral', 'Consumo', 'Configurações e alertas'], key='nav')
    mode = st.radio('Fonte dos dados', ['Sensor / Wokwi', 'Demonstração fictícia'])
    if mode == 'Sensor / Wokwi' and st.button('Conectar ao Wokwi'):
        st.session_state['receber'] = True
    st.caption('Broker público de testes: use apenas dados simulados.')

bridge = bridge_resource(store, json.dumps(conn, sort_keys=True)) if st.session_state.get('receber') else None
demo = mode == 'Demonstração fictícia'
st.markdown('<div class="hero"><h1>HydroSense</h1><p>Monitoramento da reserva de água</p></div>', unsafe_allow_html=True)
if demo:
    st.warning('DEMONSTRAÇÃO FICTÍCIA: estes dados não representam leituras do sensor.')
elif bridge and bridge.error:
    st.warning(bridge.error)

LABELS = {
    'NORMAL': 'Nível normal', 'BAIXO': 'Alerta de nível baixo',
    'CRITICO': 'Reserva crítica', 'SEM_ECO': 'Sensor sem resposta',
    'ACIMA_LIMITE_DISTANCIA': 'Distância acima do limite configurado',
    'ABAIXO_LIMITE_DISTANCIA': 'Possível excesso de água ou calibração incorreta',
    'CONFIG_PENDENTE': 'Aguardando o ESP32 aplicar a configuração',
}

def open_settings():
    st.session_state['nav'] = 'Configurações e alertas'

@st.fragment(run_every='5s')
def overview():
    config = store.config()
    st.title('Visão geral')
    st.caption('A configuração da caixa está disponível a qualquer momento, mesmo sem ESP32 conectado.')
    st.button('Configurar minha caixa', type='primary', on_click=open_settings)
    if demo:
        st.info('O modo fictício oferece apenas histórico de consumo. Não simula nível atual ou abastecimento.')
    else:
        st.caption('Conexão MQTT: ' + ('conectada' if bridge.connected else 'tentando conectar') if bridge else 'Recepção desligada; o histórico salvo permanece disponível.')
        latest = store.latest()
        if latest is None:
            st.info('Ainda não há leituras. Conecte o ESP32 para acompanhar o nível.')
        else:
            age = datetime.now().timestamp() - latest['timestamp']
            if age > 25:
                st.warning('Sem leitura recente. Os valores abaixo são da última leitura, há {:.0f} s.'.format(age))
            if latest['revision'] != config['revision']:
                st.info('Última leitura pertence à configuração anterior; aguarde confirmação do ESP32.')
            a, b = st.columns(2)
            a.metric('Nível' if age <= 25 else 'Último nível', 'Indisponível' if latest['percent'] is None else f"{latest['percent']:.1f}%")
            b.metric('Volume estimado', 'Indisponível' if latest['liters'] is None else f"{latest['liters']:.1f} L")
            (st.success if latest['status'] == 'NORMAL' else st.warning)(LABELS.get(latest['status'], latest['status']))
            st.caption('Última leitura: ' + datetime.fromtimestamp(latest['timestamp'], LOCAL).strftime('%d/%m/%Y às %H:%M:%S') + ' • horário de Aracaju')
    start, end = period_bounds('Dia', datetime.now(LOCAL).date())
    rows = demo_rows(start, end, config) if demo else store.rows(start, end)
    a, b, c = st.columns(3)
    a.metric('Capacidade configurada', f"{config['capacity']:,.0f} L")
    b.metric('Retirada estimada hoje' + (' • fictícia' if demo else ''), f"{sum(r['consumption'] for r in rows):.1f} L" if rows else 'Sem registros')
    c.metric('Abastecimento', 'Não monitorado')
    st.caption('O sensor mede nível, mas não identifica o estado da rede de abastecimento. O consumo é estimado pelas quedas observadas.')

@st.fragment(run_every='5s')
def consumption(kind, anchor):
    start, end = period_bounds(kind, anchor)
    rows = demo_rows(start, end, store.config()) if demo else store.rows(start, end)
    st.caption('De {} até {} • semana de segunda a domingo • horário de Aracaju'.format(start.strftime('%d/%m/%Y'), (end - timedelta(days=1)).strftime('%d/%m/%Y')))
    if not rows:
        st.info('Sem registros neste período. Não é possível calcular consumo; ausência de dados não significa consumo zero.')
        return
    st.metric('Retirada estimada no período' + (' • fictícia' if demo else ''), f"{sum(r['consumption'] for r in rows):.1f} L")
    df = pd.DataFrame(rows)
    df['horario_local'] = pd.to_datetime(df['timestamp'], unit='s', utc=True).dt.tz_convert(LOCAL)
    df['dia'] = df['horario_local'].dt.strftime('%d/%m/%Y')
    daily = df.groupby('dia', sort=False)['consumption'].sum().rename('Litros estimados')
    st.bar_chart(daily, color='#1766a5')
    st.dataframe(daily.reset_index(), hide_index=True, width='stretch')
    if not demo:
        st.caption('Histórico parcial: soma apenas quedas observadas. Lacunas, reabastecimento simultâneo e ruído afetam a estimativa.')
    st.download_button('Exportar registros CSV', df.to_csv(index=False).encode('utf-8-sig'), 'demonstracao.csv' if demo else 'leituras.csv', 'text/csv')

if page == 'Visão geral':
    overview()
elif page == 'Consumo':
    st.title('Consumo')
    kind = st.selectbox('Período', ['Dia', 'Semana', 'Mes', 'Ano'], format_func=lambda x: 'Mês' if x == 'Mes' else x)
    anchor = st.date_input('Escolha uma data do período', value=datetime.now(LOCAL).date())
    consumption(kind, anchor)
else:
    st.image(str(ASSETS / 'hydrosense-logo.png'), width=220)
    st.title('Configurações e alertas')
    config = store.config()
    with st.form('configurar'):
        capacity = st.number_input('Capacidade real da caixa (litros)', min_value=1.0, max_value=1000000.0, value=float(config['capacity']))
        threshold = st.number_input('Alerta de nível baixo (%)', min_value=1.0, max_value=99.0, value=float(config['low_threshold']))
        full = st.number_input('Distância sensor → água: caixa cheia (cm)', min_value=2.0, max_value=399.0, value=float(config['full']))
        empty = st.number_input('Distância sensor → fundo: caixa vazia (cm)', min_value=2.1, max_value=400.0, value=float(config['empty']))
        submitted = st.form_submit_button('Salvar configuração', type='primary')
    if submitted:
        try:
            store.set_config(capacity, full, empty, threshold)
            queued = bridge.send_config() if bridge else False
            st.success('Configuração salva. ' + ('Enviada ao ESP32; aguarde confirmação.' if queued else 'Será enviada quando o painel se conectar ao ESP32.'))
        except (ValueError, KeyError) as exc:
            st.error(str(exc))
    st.caption('Medições fora das distâncias configuradas são rejeitadas; o volume não supera a capacidade. Litros pressupõem uma caixa de seção uniforme.')
    with st.expander('Conectar o ESP32 no Wokwi'):
        config_text = ('BROKER = ' + repr(conn['broker']) + '\nPORT = ' + str(conn['port']) + '\nTOPIC = ' + repr(conn['topic']) + "\nWIFI_SSID = 'Wokwi-GUEST'\nWIFI_PASSWORD = ''\n")
        st.write('Baixe config.py e copie para o Wokwi junto com firmware/main.py e firmware/mqtt_simple.py. Ative a conexão no painel e inicie o ESP32.')
        st.download_button('Baixar config.py', config_text, 'config.py', 'text/x-python')

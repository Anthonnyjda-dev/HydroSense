from datetime import datetime, timedelta
import json
import pandas as pd
import streamlit as st
from core import Store, LOCAL, period_bounds, demo_rows
from transport import Bridge, connection_settings

st.set_page_config(page_title='Água Monitor', page_icon='💧', layout='wide')
st.title('💧 Água Monitor')
st.caption('Nível da caixa e estimativa de retirada de água • protótipo acadêmico')

@st.cache_resource
def resources():
    return Store('data/agua.sqlite3'), connection_settings()

@st.cache_resource
def bridge_resource(_store, config_json):
    return Bridge(_store, json.loads(config_json))

store, conn = resources()
mode = st.sidebar.radio('Fonte dos dados', ['Sensor / Wokwi', 'Demonstração fictícia'])
bridge = None
if mode == 'Sensor / Wokwi':
    if st.sidebar.button('Conectar ao Wokwi'):
        st.session_state['receber'] = True
    if st.session_state.get('receber', False):
        bridge = bridge_resource(store, json.dumps(conn, sort_keys=True))
    st.sidebar.caption('A conexão usa um servidor público de testes. Use apenas dados simulados.')

c = store.config()
with st.sidebar.expander('Configurar minha caixa', expanded=True):
    with st.form('configurar'):
        capacity = st.number_input('Capacidade total (litros)', min_value=1.0, max_value=1000000.0, value=c['capacity'])
        full = st.number_input('Distância sensor → água: caixa cheia (cm)', min_value=2.0, max_value=399.0, value=c['full'])
        empty = st.number_input('Distância sensor → fundo: caixa vazia (cm)', min_value=2.1, max_value=400.0, value=c['empty'])
        submitted = st.form_submit_button('Salvar configuração')
    if submitted:
        try:
            c = store.set_config(capacity, full, empty)
            queued = bridge.send_config() if bridge else False
            st.success('Configuração salva. ' + ('Enviada; aguarde a confirmação nas leituras.' if queued else 'Será enviada ao conectar o painel.'))
        except (ValueError, KeyError) as exc:
            st.error(str(exc))
    st.caption('Litros calculados supondo caixa de seção uniforme. Caixas curvas/cônicas exigem uma curva de calibração.')

with st.sidebar.expander('Conectar o ESP32'):
    config_text = ('BROKER = ' + repr(conn['broker']) + '\nPORT = ' + str(conn['port'])
                   + '\nTOPIC = ' + repr(conn['topic'])
                   + "\nWIFI_SSID = 'Wokwi-GUEST'\nWIFI_PASSWORD = ''\n")
    st.write('1. Baixe config.py.\n2. Copie para o Wokwi junto com main.py e mqtt_simple.py da pasta firmware.\n3. Ative a conexão no painel e inicie o ESP32.')
    st.download_button('Baixar config.py', config_text, 'config.py', 'text/x-python')
    st.caption('Não compartilhe o tópico como se fosse uma senha: o servidor público não tem controle de acesso.')

kind = st.selectbox('Período que quero consultar', ['Dia', 'Semana', 'Mes', 'Ano'],
                    format_func=lambda x: 'Mês' if x == 'Mes' else x)
anchor = st.date_input('Escolha uma data do período', value=datetime.now(LOCAL).date())
start, end = period_bounds(kind, anchor)
st.caption('De {} até {} • semana de segunda a domingo • horário de Aracaju'.format(start.strftime('%d/%m/%Y'), (end - timedelta(days=1)).strftime('%d/%m/%Y')))

@st.fragment(run_every='5s')
def display():
    config = store.config()
    demo = mode == 'Demonstração fictícia'
    if demo:
        st.warning('DEMONSTRAÇÃO: valores inventados para testar os filtros. Não são gravados no histórico do sensor.')
        rows = demo_rows(start, end, config)
    else:
        if bridge:
            st.caption('Conexão: ' + ('conectada' if bridge.connected else 'tentando conectar'))
            if bridge.error:
                st.warning(bridge.error)
        else:
            st.info('Ative “Conectar ao Wokwi” para receber novas leituras. O histórico salvo continua disponível.')
        latest = store.latest()
        if latest:
            age = datetime.now().timestamp() - latest['timestamp']
            if age > 25:
                st.warning('Sem leitura recente há {:.0f} s. Os valores abaixo são a última leitura recebida.'.format(age))
            a, b = st.columns(2)
            a.metric('Último nível', 'Indisponível' if latest['percent'] is None else '{:.1f}%'.format(latest['percent']))
            b.metric('Último volume estimado', 'Indisponível' if latest['liters'] is None else '{:.1f} L'.format(latest['liters']))
            labels = {'NORMAL':'Nível normal', 'BAIXO':'Reserva baixa', 'CRITICO':'Reserva crítica',
                      'SEM_ECO':'Sensor sem resposta', 'ACIMA_LIMITE_DISTANCIA':'Distância acima do máximo configurado',
                      'ABAIXO_LIMITE_DISTANCIA':'Distância abaixo do mínimo: possível excesso de água ou calibração incorreta',
                      'CONFIG_PENDENTE':'Aguardando ESP32 aplicar a configuração'}
            text = labels.get(latest['status'], latest['status'])
            (st.success if latest['status']=='NORMAL' else st.warning)(text)
            if latest['revision'] != config['revision']:
                st.info('Configuração nova ainda não confirmada pelo ESP32; última leitura pertence à configuração anterior.')
        rows = store.rows(start, end)
    if not rows:
        st.info('Sem dados neste período. Ausência de registros não significa consumo zero.')
        return
    total = sum(r['consumption'] for r in rows)
    st.metric('Retirada estimada no período' + (' (fictícia)' if demo else ''), '{:.1f} L'.format(total))
    st.caption('Totais diário, mensal e anual podem coincidir quando o histórico contém somente um dia. Selecionar um período não cria medições anteriores.')
    df = pd.DataFrame(rows)
    df['horario_local'] = pd.to_datetime(df['timestamp'], unit='s', utc=True).dt.tz_convert(LOCAL)
    df['dia'] = df['horario_local'].dt.strftime('%Y-%m-%d')
    daily = df.groupby('dia')['consumption'].sum().rename('Litros estimados')
    st.bar_chart(daily)
    st.dataframe(daily.reset_index(), hide_index=True, width='stretch')
    if not demo:
        st.caption('Histórico parcial: soma somente das quedas observadas. Lacunas, reabastecimento simultâneo, ruído e vazamentos afetam a estimativa. Cada queda é atribuída ao horário de recebimento no notebook.')
    st.download_button('Exportar registros CSV', df.to_csv(index=False).encode('utf-8-sig'),
                       'demonstracao.csv' if demo else 'leituras.csv', 'text/csv')

display()

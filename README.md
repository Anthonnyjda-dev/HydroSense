# Água Monitor — ESP32 + HC-SR04 + painel web

## Interface HydroSense

Execute na raiz do projeto com Python 3.10 ou superior:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

Abra o endereço exibido pelo Streamlit. A navegação lateral reúne **Visão geral**, **Consumo** e **Configurações e alertas**. Selecione **Sensor / Wokwi** e clique **Conectar ao Wokwi** para receber leituras; o histórico já salvo fica visível mesmo sem conexão. O modo **Demonstração fictícia** é identificado em todas as seções e nunca grava leituras reais.

Em **Configurações e alertas**, informe a capacidade real, as distâncias de calibração e o limite de nível baixo (1% a 99%). Até 15%, ou até o limite configurado se este for menor, o estado é crítico; acima disso e até o limite, é baixo. A mesma configuração é enviada ao ESP32 e usada pelos LEDs. Uma alteração reinicia a referência de consumo; leituras anteriores preservam o cálculo feito na época. Medições fora das distâncias calibradas são inválidas e não produzem volume acima da capacidade.

**Abastecimento** aparece como “Não monitorado”: não existe sensor ou campo de backend que informe o estado da rede. O consumo é retirada estimada a partir das quedas observadas. Períodos sem registros não recebem totais estimados. As logos estão em `assets/`: normal em área clara, negativa na barra escura e símbolo como ícone compacto.

Protótipo acadêmico para acompanhar a reserva de água, emitir alertas e consultar **retirada estimada** por dia, semana, mês ou ano. Desenvolvido para o hackathon com contexto de aplicação na Farolândia, Aracaju. Ainda não validado numa instalação real.

# Integrantes:
- PEDRO HENRYQUE 
- ANTHONNY JOSÉ
- LEANDRO FARIAS
- RAFAEL LIMA
- GUILHERME BRANDÃO

## O que mudou

- O usuário cadastra a capacidade da caixa em litros e as distâncias com a caixa cheia e vazia.
- Seleciona um período e uma data, vê o total, o gráfico e exporta CSV.
- Histórico persistente em SQLite no notebook, independente da memória do ESP32.
- Painel com última leitura, indicação de desconexão, falhas e configuração pendente.
- Modo fictício separado para testar períodos sem esperar dias ou meses.
- Microcontrolador envia leituras por Wi-Fi/MQTT, recebe a configuração e controla os LEDs.

Os totais diário, mensal e anual são iguais quando todos os registros pertencem ao mesmo dia. Isso é correto: filtros não criam leituras anteriores. Semana significa segunda a domingo; mês e ano seguem o calendário. Os registros usam o relógio do notebook convertido para UTC-3 (Aracaju). Mantenha esse relógio correto.

## Arquitetura

ESP32 no Wokwi publica a distância → servidor público MQTT → painel Python no notebook → banco SQLite e consulta no navegador. O painel também envia a configuração para o ESP32.

O servidor MQTT faz a ponte porque o Wokwi na web não acessa diretamente o `localhost` do seu notebook pelo gateway público. Este protótipo usa `broker.hivemq.com:1883`, sem autenticação/criptografia, somente para dados fictícios. O tópico aleatório evita colisões acidentais; não é autorização de acesso. Uma instalação real exige servidor protegido e autenticação no painel. O serviço público e a internet podem ficar indisponíveis.

## Primeiro teste: só o painel

Requisitos: Python 3.10 ou superior, navegador e internet para instalar as dependências.

No Linux, abra o terminal na pasta extraída:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

No Windows PowerShell, substitua os dois primeiros comandos por:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
```

Abra o endereço que o Streamlit mostrar, geralmente `http://localhost:8501`. Selecione **Demonstração fictícia** e teste Dia, Semana, Mês e Ano. Esses dados não são leituras do sensor e nunca são inseridos no banco real.

## Cadastro da caixa

Em **Configurar minha caixa**, preencha:

| Campo | Exemplo | Significado |
|---|---:|---|
| Capacidade | 1000 L | Volume nominal da caixa |
| Distância cheia | 25 cm | Sensor até a superfície no nível cheio |
| Distância vazia | 125 cm | Sensor até o fundo |

O programa exige `2 <= cheia < vazia <= 400 cm`. Só a capacidade não determina os litros: também é preciso conhecer a geometria e a instalação. O cálculo atual aproxima uma caixa de seção uniforme (retangular ou cilindro vertical). Para caixa cônica/curva, é necessária uma tabela de calibração distância × volume. Não anunciamos porcentagem/volume exatos.

Alterar a configuração reinicia a referência de consumo. O histórico antigo mantém os valores calculados na configuração da época; não é recalculado. Configurações são enviadas pelo painel via MQTT; a mensagem “pendente” desaparece quando uma leitura confirma a revisão aplicada pelo ESP32.

## Conectar o Wokwi ao painel, passo a passo

1. Inicie o painel pelos comandos acima e deixe o processo rodando.
2. Escolha **Sensor / Wokwi** e clique **Conectar ao Wokwi**. Espere “conectada”.
3. Na seção **Conectar o ESP32**, baixe o `config.py` gerado. Ele contém o tópico exclusivo desta instalação do painel.
4. Abra um projeto ESP32 **MicroPython** no Wokwi.
5. Copie para o editor Wokwi os arquivos `firmware/main.py` e `firmware/mqtt_simple.py`, ambos na raiz do projeto virtual. Adicione também o `config.py` baixado. Não copie `app.py` para o microcontrolador: ele roda no notebook.
6. Monte o HC-SR04 e LEDs com as ligações abaixo. Se já usou nosso último circuito, os pinos permanecem os mesmos.
7. Execute a simulação. O terminal deve mostrar “MQTT conectado” e “Configuracao recebida do painel”.
8. Clique no HC-SR04, coloque 25 cm e aguarde pelo menos 10 segundos. O painel deve mostrar aproximadamente 100% e 1000 L na configuração de exemplo.
9. Passe para 35 cm e aguarde. A queda equivale a aproximadamente 100 L retirados. Consulte o período “Dia”, com a data atual.
10. Teste 115 cm (crítico), 150 cm (erro) e 75 cm (recuperação). O primeiro valor válido após uma falha reinicia a referência sem contabilizar o intervalo perdido.

O `mqtt_simple.py` está incluído para não depender de instalar bibliotecas pela rede no ESP32. O Wi-Fi virtual se chama `Wokwi-GUEST`, sem senha. O programa tenta reconectar quando perde acesso.

## Ligações

| Componente | ESP32 / destino |
|---|---|
| HC-SR04 VCC | 5V/VIN da placa, conforme sua alimentação |
| HC-SR04 GND | GND comum |
| HC-SR04 TRIG | GPIO 5 |
| HC-SR04 ECHO | Divisor: ECHO → 1 kΩ → nó do GPIO 18; desse nó → 2 kΩ → GND |
| LED verde | GPIO 21 → resistor 220 Ω → ânodo; cátodo → GND |
| LED amarelo | GPIO 22 → resistor 220 Ω → ânodo; cátodo → GND |
| LED vermelho | GPIO 23 → resistor 220 Ω → ânodo; cátodo → GND |

No hardware, nunca aplique ECHO de 5 V diretamente no ESP32. O HC-SR04 comum é usado aqui como simulação; escolha um sensor adequado ao ambiente úmido e à distância mínima antes de instalar em caixa real.

## Alertas e consumo

- Verde: acima de 30%; amarelo: acima de 15% até 30%; vermelho fixo: até 15%.
- Amarelo e vermelho piscando: leitura sem eco ou fora dos limites da caixa.
- Distância maior que a vazia: erro de limite. Distância menor que a cheia: possível excesso de água ou calibração incorreta.
- O histórico soma quedas observadas do volume. Subidas indicam recarga e não são subtraídas do total.
- Filtragem: mediana de cinco ecos (ao menos três válidos) e banda de 1 cm. Variações pequenas acumulam em relação à referência até ultrapassar a banda.
- Mensagens repetidas/fora de ordem do mesmo boot são descartadas.
- Reinício do ESP32, nova configuração, falha ou intervalo de recepção maior que 25 s reiniciam a referência.
- A queda é atribuída ao momento em que a leitura chega ao notebook; não há repartição exata de consumo entre dias na virada da meia-noite.

**Limite físico:** um sensor de nível sozinho não mede consumo real. Reabastecimento simultâneo, ondas, vazamentos e intervalos sem leitura alteram a estimativa. Consumo efetivo requer sensor de vazão na saída, calibrado. O total estimado de um mês pode superar a capacidade da caixa porque ela pode ser reabastecida várias vezes.

## Como o usuário acessa

- **Notebook:** abre o painel no navegador em `http://localhost:8501`.
- **Celular na mesma rede:** inicie com `python -m streamlit run app.py --server.address 0.0.0.0` e acesse `http://IP_DO_NOTEBOOK:8501`. Use o IP local do notebook, não “localhost” no celular. Firewall e isolamento da rede da faculdade podem impedir o acesso.
- **De qualquer lugar:** ainda não está hospedado. Seria necessário hospedar painel/coletor e banco persistente, proteger o acesso e trocar o broker público por um serviço autenticado. Não exponha esta versão sem login à internet.

O notebook e o processo Streamlit precisam ficar ligados para coletar. Após clicar em conectar, a recepção continua em segundo plano enquanto esse processo estiver ativo, inclusive ao visualizar demonstração. Não há fila offline no ESP32: períodos com coletor/rede desligados ficam sem cobertura, e o painel não inventa consumo nesses intervalos.

## Arquivos e histórico

- `app.py`: interface web, configuração, filtros e exportação.
- `core.py`: validação, estimativa, períodos e SQLite.
- `transport.py`: comunicação MQTT e geração do tópico.
- `firmware/main.py`: programa MicroPython do ESP32.
- `firmware/config.example.py`: apenas modelo; use o `config.py` gerado pelo painel.
- `firmware/mqtt_simple.py`: cliente MQTT do projeto MicroPython (licença incluída).
- `data/agua.sqlite3`: leituras/configuração, criado ao executar.
- `data/connection.json`: tópico MQTT do grupo, criado ao executar.
- `tests/`: testes das regras e persistência.

Mantenha a pasta `data` para preservar o histórico e o tópico. Pare o painel antes de copiar o banco como backup. A pasta é ignorada pelo Git. A gravação ocorre a cada leitura aceita; o horário usado é o de recepção. O banco continua crescendo com as leituras; exportação/arquivamento será necessária num uso prolongado.

Esta versão substitui a anterior que guardava `consumo.json` dentro do ESP32. O arquivo antigo não é migrado automaticamente, pois contém totais diários e não as leituras necessárias para este histórico. Guarde-o separadamente se tiver dados de testes que queira preservar.

## Testes

```bash
python -m unittest discover -s tests -v
```

Cobrem limites, recarga, falha e retomada, duplicatas, reinício, intervalo sem cobertura, mudança de capacidade, ruído, semana/mês/ano, ano bissexto, filtros e persistência. A validação automatizada não substitui o teste do circuito no Wokwi nem ensaio físico.

## Protótipos e demonstração

- 🎨 [Protótipo da interface no Figma](https://www.figma.com/proto/B54Es1RJVQKHkBp1kSsONw/Caixa-Alerta-%E2%80%93-prot%C3%B3tipo-mobile?node-id=1-34&p=f&t=Bbp3h72MPGmCNzVf-1&scaling=scale-down&content-scaling=fixed&page-id=0%3A1&starting-point-node-id=1%3A34&show-proto-sidebar=1)
- 🔌 [Simulação do ESP32 e HC-SR04 no Wokwi](https://wokwi.com/projects/481796195230449665)

## Referências

- https://docs.wokwi.com/parts/wokwi-hc-sr04
- https://docs.wokwi.com/guides/esp32-wifi
- https://docs.streamlit.io/
- https://eclipse.dev/paho/clients/python/docs/
- Cliente embarcado: https://github.com/micropython/micropython-lib/tree/master/micropython/umqtt.simple

- Broker de testes: https://www.hivemq.com/mqtt/public-mqtt-broker/

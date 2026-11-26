# Validação desta entrega

- 12 testes passaram: regras de nível/consumo, validações, datas, persistência e protocolo de mensagens com cliente MQTT simulado.
- Interface validada com Streamlit AppTest: abertura, modo fictício, filtro anual e alteração de capacidade para 500 litros.
- Todos os arquivos Python passaram por compilação de sintaxe.
- Versões usadas no teste: Python 3.12; Streamlit 1.67.0; paho-mqtt 2.2.0; pandas 2.2.3.
- Não foi possível resolver o endereço do broker público neste ambiente. A conexão completa ESP32/Wokwi → broker → painel não foi executada; siga o roteiro no README para a validação integrada.
- Firmware não foi executado em microcontrolador físico nem no Wokwi nesta entrega.

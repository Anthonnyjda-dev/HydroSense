import json
import secrets
from pathlib import Path
import paho.mqtt.client as mqtt


def connection_settings():
    path = Path('data/connection.json')
    if path.exists():
        return json.loads(path.read_text())
    path.parent.mkdir(exist_ok=True)
    cfg = {'broker': 'broker.hivemq.com', 'port': 1883, 'topic': 'hackathon-agua/' + secrets.token_hex(12)}
    path.write_text(json.dumps(cfg, indent=2))
    return cfg


class Bridge:
    def __init__(self, store, cfg):
        self.store, self.cfg = store, cfg
        self.connected = False
        self.error = ''
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id='painel-' + secrets.token_hex(8))
        self.client.on_connect = self.on_connect
        self.client.on_disconnect = self.on_disconnect
        self.client.on_message = self.on_message
        self.client.reconnect_delay_set(1, 30)
        self.client.connect_async(cfg['broker'], cfg['port'], keepalive=30)
        self.client.loop_start()

    def on_connect(self, client, userdata, flags, reason_code, properties):
        self.connected = not reason_code.is_failure
        if self.connected:
            self.error = ''
            client.subscribe(self.cfg['topic'] + '/readings', qos=1)
            self.send_config()
        else:
            self.error = str(reason_code)

    def on_disconnect(self, client, userdata, flags, reason_code, properties):
        self.connected = False

    def send_config(self):
        if not self.connected:
            return False
        result = self.client.publish(self.cfg['topic'] + '/config', json.dumps(self.store.config()), qos=1, retain=True)
        return result.rc == mqtt.MQTT_ERR_SUCCESS

    def on_message(self, client, userdata, message):
        # Telemetria antiga retida nao deve virar uma leitura nova.
        if message.retain:
            return
        try:
            if len(message.payload) > 2048:
                raise ValueError('Mensagem muito grande.')
            msg = json.loads(message.payload)
            if not isinstance(msg, dict):
                raise ValueError('Mensagem deve ser um objeto.')
            self.store.ingest(msg)
            self.error = ''
        except Exception as exc:
            self.error = 'Leitura rejeitada: ' + str(exc)

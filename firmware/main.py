"""MicroPython / ESP32: HC-SR04, LEDs e telemetria MQTT para o painel."""
import json
import time
import os
import ubinascii
import network
from machine import Pin, time_pulse_us
from mqtt_simple import MQTTClient
from config import BROKER, PORT, TOPIC, WIFI_SSID, WIFI_PASSWORD

trig, echo = Pin(5, Pin.OUT), Pin(18, Pin.IN)
verde, amarelo, vermelho = Pin(21, Pin.OUT), Pin(22, Pin.OUT), Pin(23, Pin.OUT)
calibracao = {'capacity': 1000., 'full': 25., 'empty': 125., 'low_threshold': 30., 'revision': 0}
boot = ubinascii.hexlify(os.urandom(8)).decode()
seq = 0
client = None
wifi = network.WLAN(network.STA_IF)
wifi.active(True)


def receber_config(topic, payload):
    global calibracao
    try:
        c = json.loads(payload)
        capacity, full, empty = float(c['capacity']), float(c['full']), float(c['empty'])
        threshold = float(c.get('low_threshold', 30))
        if not (1 <= capacity <= 1000000 and 2 <= full < empty <= 400 and 1 <= threshold <= 99 and type(c['revision']) is int):
            raise ValueError('Configuracao fora dos limites')
        calibracao = dict(capacity=capacity, full=full, empty=empty, low_threshold=threshold, revision=c['revision'])
        print('Configuracao recebida do painel:', calibracao)
    except Exception as exc:
        print('Configuracao rejeitada:', exc)


def conectar():
    if not wifi.isconnected():
        wifi.connect(WIFI_SSID, WIFI_PASSWORD)
        for _ in range(20):
            if wifi.isconnected():
                break
            time.sleep_ms(250)
    if not wifi.isconnected():
        raise OSError('Wi-Fi indisponivel')
    c = MQTTClient(('esp-' + boot).encode(), BROKER, port=PORT, keepalive=30)
    c.set_callback(receber_config)
    c.connect(timeout=5)
    c.subscribe((TOPIC + '/config').encode())
    print('MQTT conectado. Aguardando configuracao do painel.')
    return c


def medir():
    amostras = []
    for _ in range(5):
        trig.off()
        time.sleep_us(2)
        trig.on()
        time.sleep_us(10)
        trig.off()
        pulse = time_pulse_us(echo, 1, 30000)
        if pulse > 0:
            amostras.append(pulse / 58.)
        time.sleep_ms(60)
    if len(amostras) < 3:
        return None
    amostras.sort()
    return round(amostras[len(amostras) // 2], 1)


ultimo_envio = time.ticks_ms() - 5000
ultima_tentativa = time.ticks_ms() - 15000
erro_sensor = False
while True:
    now = time.ticks_ms()
    if client is None and time.ticks_diff(now, ultima_tentativa) >= 15000:
        ultima_tentativa = now
        try:
            client = conectar()
        except Exception as exc:
            print('Sem conexao; leituras locais continuam:', exc)
    if client is not None:
        try:
            client.check_msg()
        except Exception as exc:
            print('Conexao interrompida:', exc)
            try:
                client.sock.close()
            except Exception:
                pass
            client = None
    if time.ticks_diff(now, ultimo_envio) >= 5000:
        ultimo_envio = now
        distance = medir()
        c = calibracao
        erro_sensor = distance is None or not c['full'] <= distance <= c['empty']
        if erro_sensor:
            print('ERRO: distancia', distance, '| intervalo permitido:', c['full'], 'a', c['empty'], 'cm')
            verde.off()
        else:
            percentual = 100 * (c['empty'] - distance) / (c['empty'] - c['full'])
            verde.value(percentual > c['low_threshold'])
            amarelo.value(min(15, c['low_threshold']) < percentual <= c['low_threshold'])
            vermelho.value(percentual <= min(15, c['low_threshold']))
            print('Nivel: {:.1f}% | volume estimado: {:.1f} L'.format(percentual, percentual * c['capacity'] / 100))
        seq += 1
        mensagem = json.dumps(dict(boot=boot, seq=seq, distance=distance, revision=c['revision']))
        if client is not None:
            try:
                client.publish((TOPIC + '/readings').encode(), mensagem.encode(), retain=False)
            except Exception as exc:
                print('Envio falhou:', exc)
                try:
                    client.sock.close()
                except Exception:
                    pass
                client = None
    if erro_sensor:
        ligado = (time.ticks_ms() // 250) % 2
        amarelo.value(ligado)
        vermelho.value(ligado)
    time.sleep_ms(100)

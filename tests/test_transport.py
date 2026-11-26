import json
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from core import Store
from transport import Bridge

class TransportTests(unittest.TestCase):
    def test_protocol_config_and_readings(self):
        with tempfile.TemporaryDirectory() as tmp, patch('transport.mqtt.Client') as client_type:
            store=Store(tmp+'/agua.db')
            bridge=Bridge(store,dict(broker='test',port=1883,topic='grupo'))
            client=client_type.return_value
            client.publish.return_value.rc=0
            bridge.on_connect(client,None,None,SimpleNamespace(is_failure=False),None)
            client.subscribe.assert_called_with('grupo/readings',qos=1)
            self.assertEqual(json.loads(client.publish.call_args.args[1])['capacity'],1000)
            for seq,distance in enumerate([25,35]):
                msg=SimpleNamespace(retain=False,payload=json.dumps(dict(boot='x',seq=seq,distance=distance,revision=1)).encode())
                bridge.on_message(client,None,msg)
            self.assertEqual(store.latest()['consumption'],100)
            msg=SimpleNamespace(retain=True,payload=b'{"boot":"x","seq":99,"distance":100,"revision":1}')
            bridge.on_message(client,None,msg)
            self.assertEqual(store.latest()['seq'],1)
            bridge.on_message(client,None,SimpleNamespace(retain=False,payload=b'not json'))
            self.assertIn('rejeitada',bridge.error)

if __name__=='__main__':unittest.main()

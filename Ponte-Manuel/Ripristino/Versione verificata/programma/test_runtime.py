"""Verifiche offline del ponte personale, senza accesso a servizi remoti."""
import contextlib
import io
import json
import pathlib
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest.mock import patch
import runtime as r


class Prove(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = pathlib.Path(tmp.name)
        cfg = {"profilo": "a", "profili": {"a": {"tipo": "locale", "base_url": "http://127.0.0.1:8888/v1", "modello": "prima"}},
               "pannello_hf": "https://endpoints.huggingface.co/test"}
        bridge = {"cdp": "http://127.0.0.1:9222", "channels": {
            "gemini": {"url": "https://gemini.google.com/app/test"},
            "openrouter": {"url": "https://openrouter.ai/chat?room=orc-test"}}}
        for key, value in {"LIVE": self.path / "state", "TOOLS": self.path, "SETTINGS": self.path / "settings.json"}.items():
            ctx = patch.object(r, key, value)
            ctx.start()
            self.addCleanup(ctx.stop)
        r.record(r.SETTINGS, cfg)
        r.record(r.TOOLS / "ponte-locale.json", bridge)
        self.urls = r.urls(cfg, bridge)
        self.cfg = cfg

    def test_model_reload_and_post(self):
        seen = []
        class Server(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass
            def do_POST(self):
                self.server.path_received = self.path
                body = json.loads(self.rfile.read(int(self.headers["content-length"])))
                seen.append(body["model"])
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b'{"choices":[{"message":{"content":"OK"}}]}')
        with HTTPServer(("127.0.0.1", 0), Server) as server:
            self.cfg["profili"]["a"]["base_url"] = "http://127.0.0.1:%s/v1" % server.server_port
            for model in ("prima", "seconda"):
                self.cfg["profili"]["a"]["modello"] = model
                r.record(r.SETTINGS, self.cfg)
                worker = threading.Thread(target=server.handle_request)
                worker.start()
                self.assertEqual("OK", r.ask(r.read(r.SETTINGS), "prova"))
                worker.join(3)
            self.assertEqual(server.path_received, "/v1/chat/completions")
        self.assertEqual(seen, ["prima","seconda"])

    def test_no_old_or_duplicate_messages_and_relay_to_gemini(self):
        def snapshot(key, txt):
            return dict(user_key=key, response_user_key=key, user_text=txt, key="reply", busy=False)
        old = snapshot("old", "PONTE GEMINI vecchio")
        new = snapshot("new", "PONTE GEMINI domanda nuova")
        target = snapshot("dest", "ultimo turno Gemini")
        sent = []
        def relay(name, url, op="read", **args):
            if op == "send":
                sent.append((name, args["text"]))
                target.update(user_key="nuovo", user_text=args["text"])
                return {"sent":True, "baseline":"reply"}
            return target
        with patch.object(r, "relay", side_effect=relay):
            r.on_turn("venice", self.urls, self.cfg, old, True)
            for _ in range(2):
                r.on_turn("venice", self.urls, self.cfg, new)
        self.assertEqual(len(sent), 1)
        self.assertEqual(sent[0][0], "gemini")
        self.assertIn("domanda nuova", sent[0][1])

    def test_60_then_50_and_stop_on_reply(self):
        url = self.urls["venice"]
        path = r.LIVE / "attesa-venice.json"
        snap = dict(key="model0", user_key="prompt0", busy=False, text="")
        calls = []
        def relay(name, url, op="read", **args):
            if op == "send":
                calls.append(args["text"])
                snap.update(user_key="r" + str(len(calls)), user_text=args["text"])
                return {"sent": True, "baseline": "model0"}
            return snap
        with patch.object(r,"relay",side_effect=relay), patch.object(r.time,"time",return_value=100):
            r.remembered_send("venice", url, "domanda", snap, 60)
            r.check_reminder("venice",159)
        self.assertEqual(len(calls),1)
        with patch.object(r,"relay",side_effect=relay), patch.object(r.time,"time",return_value=160):
            r.check_reminder("venice",160)
            r.check_reminder("venice",209)
        self.assertEqual(len(calls),2)
        self.assertEqual(r.read(path)["prossimo"],210)
        with patch.object(r,"relay",side_effect=relay), patch.object(r.time,"time",return_value=210):
            r.check_reminder("venice",210)
            snap.update(key="model1",text="risposta")
            r.check_reminder("venice",260)
        self.assertEqual(len(calls),3)
        self.assertNotEqual(r.read(path)["stato"],"attesa")

    def test_duplicate_lock(self):
        with r.mutex("runtime") as owned:
            self.assertTrue(owned)
            self.assertTrue(r.running())
        self.assertFalse(r.running())

    def test_follow_only_chosen_tab_and_disconnect(self):
        one = "https://chatgpt.com/c/684e94a5-acac-8007-8bbf-ec238efc5796"
        two = one.replace("684e94a5", "684e94a6")
        path = r.binding_path("chatgpt")
        r.record(path, {"abilitato":True,"scheda":"scelta","url":one})
        r.refresh_bindings([dict(id="altro",type="page",url=one),dict(id="scelta",type="page",url=two)])
        self.assertEqual(r.urls(self.cfg,r.read(r.TOOLS/"ponte-locale.json"))["chatgpt"], two)
        self.assertTrue(r.conversation("chatgpt",two))
        self.assertFalse(r.conversation("chatgpt",two.replace("chatgpt.com","chatgpt.com.example.org")))
        r.refresh_bindings([dict(id="scelta",type="page",url="https://example.org/")])
        self.assertNotIn("chatgpt",r.urls(self.cfg,r.read(r.TOOLS/"ponte-locale.json")))

    def test_venice_can_request_repair_while_gemini_works(self):
        name="venice"
        snap=dict(key="a",user_key="1",user_text="PONTE RIPARA",response_user_key="1",busy=False)
        r.record(r.LIVE/"turno-venice.json", {"url":self.urls[name],"key":"vecchio"})
        with patch.object(r,"live_owner",return_value="gemini"), patch.object(r,"relay",side_effect=[snap,{"sent":True}]) as relay:
            r.on_turn(name,self.urls,self.cfg,snap)
            self.assertEqual(r.read(r.LIVE/"ricollega.json")["origine"], name)
            self.assertTrue(all(call.args[0] == name for call in relay.call_args_list))

    def test_pulse_only_gemini_on_idle_room(self):
        self.cfg["gemini_ogni_minuto"]=True
        r.record(r.SETTINGS,self.cfg)
        snap=dict(count=3,key="a",user_key="u",response_user_key="u",busy=False,draft=False)
        with patch.object(r,"relay",return_value=snap), patch.object(r,"remembered_send") as send:
            r.pulse_gemini(100)
            self.assertEqual(send.call_args.args[:3], ("gemini",self.urls["gemini"],r.NUDGE))
            for field in ("busy","draft"):
                snap[field]=True
                r.pulse_gemini(160)
                snap[field]=False
            self.assertEqual(send.call_count,1)
            r.record(r.LIVE/"attesa-gemini.json",{"stato":"consegna da verificare"})
            r.pulse_gemini(220)
            self.assertEqual(send.call_count,1)

    def test_config_switch_without_restart(self):
        folder = self.path / ".openinterpreter"
        folder.mkdir()
        self.cfg["profili"]["a"] = dict(tipo="da_profilo", file_modello="prova.config.toml")
        with patch.object(pathlib.Path,"home",return_value=self.path):
            for kind, model in (("huggingface","a"),("openrouter","b")):
                (folder/"prova.config.toml").write_text(f'model_provider="{kind}"\nmodel="{model}"\n')
                name, actual, base, key = r.model_config(self.cfg)
                self.assertEqual((actual,base,key),(model,*r.PROVIDERS[kind]))

    def test_config_error_and_duplicate_room(self):
        self.cfg["profili"]["a"]["base_url"] = "https://example.com/v1"
        with self.assertRaises(ValueError):
            r.model_config(self.cfg)
        page = dict(type="page",url=self.urls["venice"])
        tabs = [dict(type="page",url=u) for u in self.urls.values()] + [page]
        with patch.object(r, "chrome_api",return_value=tabs) as api:
            self.assertEqual(r.connect_tabs({},self.urls,{},True)["venice"], "scheda duplicata")
            self.assertEqual(api.call_count, 1)

    def test_cold_chrome_then_missing_tab_reconnect(self):
        bridge = {"chrome": "chrome.exe", "user_data_dir": "profilo di prova", "profile": "Profile 3"}
        opened = {}
        pages = [dict(type="page",url=self.urls["gemini"])]
        with patch.object(r, "chrome_api", side_effect=[OSError("cold"),pages,{},{}]) as api, \
             patch.object(r.subprocess,"Popen") as spawn, patch.object(r.time,"sleep"):
            states = r.connect_tabs(bridge,self.urls,opened,True)
            self.assertIn("--remote-debugging-address=127.0.0.1",spawn.call_args.args[0])
            self.assertEqual(states["venice"],"apertura richiesta")
            self.assertEqual([c.args[1] for c in api.call_args_list if len(c.args)>1],["PUT","PUT"])
        pages = [dict(type="page",url=u) for u in self.urls.values()]
        with patch.object(r,"chrome_api",return_value=pages) as api:
            states = r.connect_tabs(bridge,self.urls,opened,False)
            self.assertTrue(all(v=="aperta" for v in states.values()))
            self.assertEqual(api.call_count,1)

    def test_ambiguous_delivery_will_not_resend(self):
        url = self.urls["venice"]
        def fail(*args, **kwargs):
            raise RuntimeError("conferma assente")
        with patch.object(r,"relay",side_effect=fail) as relay:
            with self.assertRaises(RuntimeError):
                r.remembered_send("venice",url,"messaggio",{"key":"base"},60)
            r.check_reminder("venice",9999999999)
            self.assertEqual(relay.call_count,1)

    def test_uncertain_delivery_reconciled_read_only(self):
        url=self.urls["gemini"]
        path=r.LIVE/"attesa-gemini.json"
        with patch.object(r,"relay",side_effect=RuntimeError("timeout")), patch.object(r.time,"time",return_value=100):
            with self.assertRaises(RuntimeError):
                r.remembered_send("gemini",url,"testo",dict(key="b",user_key="vecchio"),60)
        snap=dict(user_key="nuovo",user_text="testo",response_user_key="nuovo",text="finito")
        with patch.object(r,"relay",return_value=snap) as relay:
            r.check_reminder("gemini",160)
            self.assertEqual(r.read(path)["stato"],"risposta ricevuta")
            relay.assert_called_once_with("gemini",url)


if __name__ == "__main__":
    unittest.main()

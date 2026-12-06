import tempfile
import unittest
from io import StringIO
from pathlib import Path

from ciclo import GEMINI_HOME, PONTE_DONE, PROBE_REPLY, AttemptReport, BridgeError, Control, Stopped, Workflow, active_channels, connect_assistants, find_connected_tab, ready, reference_lookup, valid_url, verify_expected_files

URLS = {
    "gemini": "https://gemini.google.com/app/prova",
    "chatgpt": "https://chatgpt.com/c/prova",
    "venice": "https://openrouter.ai/chat?room=orc-prova",
}


class Fixture:
    def __init__(self):
        self.sends = []
        self.reads = []
        self.states = {
            name: {"key": name + "-risposta-0", "user_key": name + "-utente-0",
                   "response_user_key": name + "-utente-0", "busy": False, "text": "Risposta precedente"}
            for name in URLS
        }
        self.partials = set()
        self.interrupt = None
        self.uncertain = False

    def __call__(self, channel, url, control, op="read", **fields):
        control.check()
        if url != URLS[channel]:
            raise AssertionError("Collegamento cambiato")
        state = self.states[channel]
        if op == "read":
            self.reads.append(channel)
            if channel in self.partials:
                self.partials.remove(channel)
                return dict(state, busy=True, text="risposta parziale")
            return state.copy()
        self.sends.append((channel, fields["text"]))
        assert fields["baseline"] == state["key"] and fields["previous_user"] == state["user_key"]
        if self.uncertain:
            return {"sent": False}
        n = len(self.sends)
        key = f"{channel}-utente-{n}"
        self.states[channel] = dict(state, user_key=key, response_user_key=key,
                                    key=f"{channel}-risposta-{n}", text=f"Contributo {channel} {n}",
                                    busy=False, idle_candidate=False)
        self.partials.add(channel)
        if self.interrupt is not None:
            self.interrupt(self, channel)
        return {"sent": True, "user_key": key, "user_text": fields["text"]}


class WorkflowTests(unittest.TestCase):
    def test_report_tracks_delivery_and_excludes_chat_text(self):
        stream = StringIO()
        report = AttemptReport(stream)
        report.event("status", {"message": "Invio a Gemini."})
        report.event("status", {"message": "Messaggio ricevuto da Gemini. Attendo la risposta."})
        report.event("error", {"message": "Controlla la chat prima di ripetere l'invio. DATO PRIVATO"})
        report.event("result", {"text": "RISPOSTA PRIVATA", "stable": True})
        self.assertIn("Consegna a Gemini confermata", stream.getvalue())
        self.assertIn("testo visibile stabile", stream.getvalue())
        self.assertNotIn("PRIVAT", stream.getvalue())

    def test_report_checks_known_probe_reply(self):
        stream = StringIO()
        report = AttemptReport(stream)
        report.verify_marker = True
        report.event("result", {"text": "RISPOSTA PRIVATA"})
        report.event("result", {"text": PROBE_REPLY})
        self.assertIn(f"Test {PROBE_REPLY}: non corrisponde", stream.getvalue())
        self.assertIn(f"Test {PROBE_REPLY}: corrisponde", stream.getvalue())
        self.assertNotIn("PRIVATA", stream.getvalue())

    def test_report_records_read_only_recovery_without_response_text(self):
        stream = StringIO()
        report = AttemptReport(stream)
        report.event("status", {"message": "Leggo l'ultima risposta dalla scheda Gemini selezionata."})
        report.event("status", {"message": "Gemini sta ancora rispondendo dopo 305 secondi. Attendo senza reinviare il messaggio."})
        report.event("result", {"text": "RISPOSTA PRIVATA"})
        self.assertIn("Recupero in sola lettura", stream.getvalue())
        self.assertIn("Gemini ancora in elaborazione; nessun reinvio", stream.getvalue())
        self.assertIn("Risultato: risposta completa restituita dal backend; pannello da verificare", stream.getvalue())
        self.assertNotIn("PRIVATA", stream.getvalue())

    def workflow(self, fixture, directory=None, urls=URLS):
        return Workflow(urls, Control(directory, lambda _: None), transport=fixture, timeout=1, poll_delay=0)

    def test_visible_prompt_matches_browser_extra_blank_line(self):
        from ciclo import exact_visible_text

        self.assertEqual(exact_visible_text("prima\n\ndopo"), exact_visible_text("prima\n\n\ndopo"))

    def test_parse_action_repairs_bare_windows_path_backslashes(self):
        from ciclo import PONTE_ACTION_CLOSE, PONTE_ACTION_OPEN

        slash = chr(92)
        path = "C:" + slash + "Users" + slash + "Manuel" + slash + "Ponte" + slash + "prova.txt"
        script = "Set-Content -Path '" + path + "' -Value 'OK'"
        payload = '{"type":"powershell","script":"' + script + '"}'
        response = PONTE_ACTION_OPEN + payload + PONTE_ACTION_CLOSE
        self.assertEqual(Workflow.parse_action(response)["script"], script)

    def test_parse_action_accepts_json_fence_without_reformatting_powershell(self):
        import json
        from ciclo import PONTE_ACTION_CLOSE, PONTE_ACTION_OPEN

        script = "Get-FileHash -LiteralPath 'prova.txt' -Algorithm SHA256"
        payload = json.dumps({"type": "powershell", "script": script})
        response = PONTE_ACTION_OPEN + "\n```json\n" + payload + "\n```\n" + PONTE_ACTION_CLOSE
        self.assertEqual(Workflow.parse_action(response)["script"], script)

    def test_parse_action_accepts_gemini_json_label(self):
        import json
        from ciclo import PONTE_ACTION_CLOSE, PONTE_ACTION_OPEN

        script = "Get-FileHash -LiteralPath 'prova.txt' -Algorithm SHA256"
        payload = json.dumps({"type": "powershell", "script": script})
        response = PONTE_ACTION_OPEN + "\nJSON\n" + payload + "\n" + PONTE_ACTION_CLOSE
        self.assertEqual(Workflow.parse_action(response)["script"], script)

    def test_autonomous_loop_requests_format_repair_before_execution(self):
        import json
        from unittest.mock import Mock
        from ciclo import PONTE_ACTION_CLOSE, PONTE_ACTION_OPEN, PONTE_DONE

        workflow = Workflow({"gemini": URLS["gemini"]}, Control(None, lambda _: None))
        workflow.autonomous = True
        workflow.action_executor = Mock(return_value={"exit_code": 0, "error_count": 0})
        valid_action = (
            PONTE_ACTION_OPEN + "\nJSON\n"
            + json.dumps({"type": "powershell", "script": "Write-Output OK"})
            + "\n" + PONTE_ACTION_CLOSE
        )
        workflow.exchange = Mock(side_effect=[valid_action, PONTE_DONE + " verificato"])
        invalid = PONTE_ACTION_OPEN + "\n{broken JSON\n" + PONTE_ACTION_CLOSE

        result = workflow.autonomous_loop("Prova", initial_response=invalid)

        self.assertEqual(workflow.action_count, 1)
        workflow.action_executor.assert_called_once_with("Write-Output OK", "", 1)
        self.assertIn("non contiene un blocco eseguibile valido", workflow.exchange.call_args_list[0].args[1])
        self.assertIn("verifica indipendente non disponibile", result)
        self.assertIn("verificato", result)

    def test_completion_verifies_requested_files_before_reporting_success(self):
        import hashlib
        from unittest.mock import Mock
        from ciclo import PONTE_DONE

        with tempfile.TemporaryDirectory() as directory:
            expected_path = Path(directory) / "risultato.txt"
            digest = hashlib.sha256(b"OK").hexdigest()
            metadata = {"job_id": "verifica", "expected_files": [{"path": "risultato.txt", "sha256": digest}]}
            workflow = Workflow({"gemini": URLS["gemini"]}, Control(None, lambda _: None),
                                autonomous=True, workspace=directory, job_metadata=metadata)
            def continue_after_failure(channel, prompt):
                self.assertEqual(channel, "gemini")
                self.assertIn("verifica locale", prompt.casefold())
                expected_path.write_bytes(b"OK")
                return PONTE_DONE + " artefatto pronto"
            workflow.exchange = Mock(side_effect=continue_after_failure)
            try:
                result = workflow.autonomous_loop("Crea risultato", initial_response=PONTE_DONE + " finito")
                self.assertEqual(workflow.completion_verification, "verified")
                self.assertIn("VERIFICA LOCALE DEI FILE SUPERATA", result)
                self.assertIn(digest, result)
                self.assertEqual(workflow.exchange.call_count, 1)
                checkpoint = __import__("json").loads(workflow.checkpoint_path.read_text(encoding="utf-8"))
                self.assertEqual(checkpoint["verification"]["files"][0]["sha256"], digest)
            finally:
                workflow.powershell.close()

    def test_expected_file_verification_rejects_traversal_and_bad_hash(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(BridgeError, "fuori dal workspace"):
                verify_expected_files(directory, [{"path": "../fuori.txt"}])
            with self.assertRaisesRegex(BridgeError, "SHA-256"):
                verify_expected_files(directory, [{"path": "file.txt", "sha256": "non-hash"}])

    def test_parse_action_keeps_delimiter_text_inside_script(self):
        import json
        from ciclo import PONTE_ACTION_CLOSE, PONTE_ACTION_OPEN

        script = 'Write-Output "' + PONTE_ACTION_CLOSE + '"'
        payload = json.dumps({"type": "powershell", "script": script})
        response = PONTE_ACTION_OPEN + payload + PONTE_ACTION_CLOSE
        self.assertEqual(Workflow.parse_action(response)["script"], script)

    def test_round_trip(self):
        fixture = Fixture()
        result = self.workflow(fixture).run("Incarico di prova")
        self.assertEqual([name for name, _ in fixture.sends], ["gemini", "chatgpt", "venice", "gemini"])
        self.assertIn("Contributo gemini 1", fixture.sends[1][1])
        self.assertIn("Contributo chatgpt 2", fixture.sends[-1][1])
        self.assertIn("Contributo venice 3", fixture.sends[-1][1])
        self.assertNotIn("risposta parziale", fixture.sends[-1][1])
        self.assertEqual(result, "Contributo gemini 4")

    def test_gemini_only(self):
        fixture = Fixture()
        result = self.workflow(fixture, urls={"gemini": URLS["gemini"]}).run("Incarico di prova")
        self.assertEqual(fixture.sends, [("gemini", "Incarico di prova")])
        self.assertEqual(result, "Contributo gemini 1")

    def test_recover_last_response_without_another_send(self):
        fixture = Fixture()
        fixture.states["gemini"].update(text="Risposta già pronta")
        run = self.workflow(fixture, urls={"gemini": URLS["gemini"]})
        self.assertEqual(run.recover_gemini(), "Risposta già pronta")
        self.assertEqual(fixture.sends, [])

    def test_recover_waits_for_complete_reply_without_resending(self):
        fixture = Fixture()
        state = fixture.states["gemini"]
        user = state["user_key"]
        state.update(busy=True, text="", response_user_key=None, visible_text="Testo parziale",
                     visible_response_user_key=user)

        def transport(channel, url, control, op="read", **fields):
            observed = fixture(channel, url, control, op=op, **fields)
            if op == "read" and len(fixture.reads) == 2:
                fixture.states["gemini"].update(
                    busy=False, key="gemini-risposta-finale", text="Risposta completa",
                    response_user_key=user, visible_text="Risposta completa",
                    visible_response_user_key=user)
                return fixture.states["gemini"].copy()
            return observed

        run = Workflow({"gemini": URLS["gemini"]}, Control(None, lambda _: None),
                       transport=transport, timeout=None, poll_delay=0)
        self.assertEqual(run.recover_gemini(), "Risposta completa")
        self.assertFalse(run.partial_reply)
        self.assertEqual(fixture.sends, [])

    def test_reply_wait_has_no_default_deadline(self):
        fixture = Fixture()
        run = Workflow({"gemini": URLS["gemini"]}, Control(None, lambda _: None), transport=fixture)
        self.assertIsNone(run.timeout)

    def test_stale_gemini_indicator_requires_same_visible_turn_before_send(self):
        fixture = Fixture()
        state = fixture.states["gemini"]
        state.update(key="empty", busy=True, text="", response_user_key=None, idle_candidate=True,
                     visible_key="fingerprint-old", visible_text="Risposta precedente", composer_count=1,
                     visible_response_user_key=state["user_key"])
        permissions = []
        def transport(channel, url, control, op="read", **fields):
            if op == "send":
                permissions.append(fields.get("allow_settled_key"))
            return fixture(channel, url, control, op=op, **fields)
        run = Workflow({"gemini": URLS["gemini"]}, Control(None, lambda _: None), transport=transport,
                       timeout=1, poll_delay=0, idle_seconds=0)
        self.assertEqual(run.run("Nuova domanda"), "Contributo gemini 1")
        self.assertEqual(permissions, ["fingerprint-old"])
        self.assertGreaterEqual(len(fixture.reads), 2)

    def test_gemini_changing_visible_text_does_not_unlock_send(self):
        fixture = Fixture()
        state = fixture.states["gemini"]
        state.update(key="empty", busy=True, response_user_key=None, idle_candidate=True,
                     visible_text="Testo in movimento", composer_count=1, visible_response_user_key=state["user_key"])
        def transport(channel, url, control, op="read", **fields):
            state["visible_key"] = str(len(fixture.reads))
            return fixture(channel, url, control, op=op, **fields)
        run = Workflow({"gemini": URLS["gemini"]}, Control(None, lambda _: None), transport=transport,
                       timeout=1, poll_delay=0, idle_seconds=0)
        with self.assertRaisesRegex(BridgeError, "ancora rispondendo"):
            run.run("Nuova domanda")
        self.assertEqual(fixture.sends, [])

    def test_direct_retry_reuses_identical_last_prompt(self):
        fixture = Fixture()
        fixture.states["gemini"].update(user_text="Incarico\nDati", text="Risposta esistente")
        run = self.workflow(fixture, urls={"gemini": URLS["gemini"]})
        self.assertEqual(run.run("Incarico\r\nDati", reuse_gemini=True), "Risposta esistente")
        self.assertEqual(fixture.sends, [])

    def test_coding_only_has_no_embedding_lookup(self):
        fixture = Fixture()
        lookup = reference_lookup({}, Control(None, lambda _: None))
        self.assertIsNone(lookup)
        self.workflow(fixture, urls={"gemini": URLS["gemini"]}).run("Scrivi un esempio di codice", lookup)
        self.assertEqual(fixture.sends, [("gemini", "Scrivi un esempio di codice")])

    def test_references_are_looked_up_before_any_send(self):
        fixture = Fixture()
        calls = []
        def lookup(task):
            self.assertEqual(fixture.sends, [])
            calls.append(task)
            return "Passaggio fittizio selezionato"
        self.workflow(fixture).run("Incarico", lookup)
        self.assertEqual(calls, ["Incarico"])
        self.assertIn("Passaggio fittizio selezionato", fixture.sends[0][1])
        self.assertIn("Passaggio fittizio selezionato", fixture.sends[1][1])

    def test_image_without_reference_document_is_rejected(self):
        with self.assertRaisesRegex(BridgeError, "documento"):
            reference_lookup({"reference_image": "demo.png"}, Control(None, lambda _: None))

    def test_draft_in_selected_chat_blocks_all_sends(self):
        fixture = Fixture()
        fixture.states["venice"]["draft"] = True
        with self.assertRaisesRegex(BridgeError, "bozza"):
            self.workflow(fixture).run("Incarico")
        self.assertEqual(fixture.sends, [])

    def test_gemini_pending_draft_may_only_reach_exact_match_check_in_relay(self):
        state = {"key": "empty", "busy": False, "draft": True, "composer_count": 1}
        with self.assertRaisesRegex(BridgeError, "bozza"):
            ready("gemini", state)
        ready("gemini", state, allow_gemini_pending_draft=True)
        with self.assertRaisesRegex(BridgeError, "bozza"):
            ready("venice", state, allow_gemini_pending_draft=True)

    def test_uncertain_send_stops_without_retry(self):
        fixture = Fixture()
        fixture.uncertain = True
        with self.assertRaisesRegex(BridgeError, "Consegna"):
            self.workflow(fixture).run("Incarico")
        self.assertEqual(len(fixture.sends), 1)

    def test_changed_user_turn_stops_without_next_message(self):
        fixture = Fixture()
        fixture.interrupt = lambda current, channel: current.states[channel].update(user_key="altro")
        with self.assertRaisesRegex(BridgeError, "cambiato"):
            self.workflow(fixture).run("Incarico")
        self.assertEqual(len(fixture.sends), 1)

    def test_stop_after_send(self):
        fixture = Fixture()
        with tempfile.TemporaryDirectory() as directory:
            fixture.interrupt = lambda *_: (Path(directory) / "stop").touch()
            with self.assertRaises(Stopped):
                self.workflow(fixture, directory).run("Incarico")
        self.assertEqual(len(fixture.sends), 1)

    def test_unknown_host_not_admitted(self):
        self.assertFalse(valid_url("gemini", "https://gemini.google.com.example/app/prova"))
        config = {"urls": {**URLS, "chatgpt": "https://example.com/c/prova"},
                  "participants": ["chatgpt"], "task": "Incarico"}
        with self.assertRaisesRegex(BridgeError, "ChatGPT"):
            active_channels(config, True)

    def test_current_conversation_urls(self):
        self.assertTrue(valid_url("gemini", "https://gemini.google.com/app/aadd1ca3ef1d2e3e"))
        self.assertTrue(valid_url("chatgpt", "https://chatgpt.com/c/6b046db7-9ecc-83eb-bd36-043c231c93e7"))
        self.assertTrue(valid_url("venice", "https://openrouter.ai/chat?room=orc-1795719971-8AMxsjZK91EOfPrYebDj"))
        self.assertFalse(valid_url("chatgpt", "https://example.com/c/123"))

    def test_connect_assistants_checks_and_saves_all_three_open_chats_read_only(self):
        from unittest.mock import Mock, patch
        urls = {
            "gemini": "https://gemini.google.com/app/aadd1ca3ef1d2e3e",
            "chatgpt": "https://chatgpt.com/c/6b046db7-9ecc-83eb-bd36-043c231c93e7",
            "venice": "https://openrouter.ai/chat?room=orc-1795719971-8AMxsjZK91EOfPrYebDj",
        }
        tabs = [(9222, {"id": f"{channel}-id", "url": url}) for channel, url in urls.items()]
        reader = Mock()
        reader.read.return_value = {"composer_count": 1, "key": "previous", "busy": False, "draft": False}
        with patch("ciclo.Workflow", return_value=reader) as workflow_type, \
                patch("ciclo.load_connections", return_value={}), \
                patch("ciclo.save_connections") as save, patch("ciclo.emit") as emit:
            result = connect_assistants({"urls": urls}, Control(None, lambda _: None),
                                        {"browser_id": "local-browser"}, tabs)
        self.assertEqual(result, 0)
        self.assertEqual([call.args[0] for call in reader.read.call_args_list], list(urls))
        self.assertEqual(save.call_args.args[0], urls)
        self.assertEqual([call.args[0] for call in workflow_type.call_args_list],
                         [{channel: url} for channel, url in urls.items()])
        self.assertEqual(emit.call_args.kwargs["urls"], urls)

    def test_connections_persist_atomically_and_reject_wrong_host(self):
        from unittest.mock import patch
        from ponte_connections import load_connections, save_connections
        urls = {"gemini": URLS["gemini"], "chatgpt": URLS["chatgpt"], "venice": URLS["venice"]}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "connections.json"
            with patch("ponte_connections.CONNECTIONS_PATH", path):
                self.assertEqual(save_connections(urls, valid_url), urls)
                self.assertEqual(load_connections(), urls)
                with self.assertRaisesRegex(ValueError, "Indirizzo non valido"):
                    save_connections({"chatgpt": "https://example.com/c/123"}, valid_url)

    def test_reminders_require_an_idle_pending_gemini_turn(self):
        workflow = Workflow({"gemini": URLS["gemini"]}, Control(None, lambda _: None), reminder_interval=300)
        pending = {"user_key": "u1", "key": "empty", "generating": False, "draft": False,
                   "response_user_key": None, "visible_response_user_key": None}
        self.assertTrue(workflow.reminder_is_safe(pending, "u1"))
        self.assertFalse(workflow.reminder_is_safe(dict(pending, generating=True), "u1"))
        self.assertFalse(workflow.reminder_is_safe(dict(pending, draft=True), "u1"))
        self.assertFalse(workflow.reminder_is_safe(dict(pending, visible_response_user_key="u1", visible_text="risposta"), "u1"))
        with self.assertRaisesRegex(BridgeError, "intervallo"):
            Workflow({"gemini": URLS["gemini"]}, Control(None, lambda _: None), reminder_interval=30)

    def test_unfinished_turn_blocks_before_any_send(self):
        fixture = Fixture()
        fixture.states["chatgpt"]["response_user_key"] = "altro"
        with self.assertRaisesRegex(BridgeError, "non è ancora concluso"):
            self.workflow(fixture).run("Incarico")
        self.assertEqual(fixture.sends, [])

    def test_official_entry_selects_single_open_gemini_tab_on_9223(self):
        active = {"id": "gemini-test", "url": URLS["gemini"] + "?hl=it"}
        open_pages = [(9222, {"id": "chatgpt-test", "url": URLS["chatgpt"]}), (9223, active)]
        self.assertEqual(find_connected_tab("gemini", GEMINI_HOME, open_pages), (9223, active))
        self.assertEqual(find_connected_tab("gemini", URLS["gemini"], open_pages), (9223, active))

    def test_official_entry_does_not_choose_between_two_gemini_tabs(self):
        pages = [(9223, {"id": "a", "url": URLS["gemini"]}),
                 (9223, {"id": "b", "url": GEMINI_HOME + "app/altra"})]
        with self.assertRaisesRegex(BridgeError, "Più schede Gemini"):
            find_connected_tab("gemini", GEMINI_HOME, pages)

    def test_home_exchange_keeps_the_new_conversation(self):
        open_url = GEMINI_HOME + "app"
        end_url = GEMINI_HOME + "app/nuova"
        old = {"key": "empty", "busy": False, "composer_count": 1}
        new = {"key": "nuova-risposta", "user_key": "nuovo-utente", "response_user_key": "nuovo-utente",
               "busy": False, "composer_count": 1, "text": "Risposta Gemini"}
        recorded = []
        def transport(channel, url, control, op="read", **fields):
            if op == "send":
                self.assertEqual(url, open_url)
                return {"sent": True, "user_key": "nuovo-utente", "user_text": fields["text"],
                        "conversation_url": end_url}
            return old if url == open_url else new
        run = Workflow({"gemini": open_url}, Control(None, lambda _: None),
                       transport=transport, poll_delay=0, new_chat=recorded.append)
        self.assertEqual(run.run("Prima richiesta"), "Risposta Gemini")
        self.assertEqual(recorded, [end_url])



    def test_open_browser_adopts_existing_session_without_launching(self):
        from unittest.mock import patch
        import ciclo

        config = {"urls": URLS, "participants": ["chatgpt"]}
        identity = {
            "chrome": "C:/Chrome/chrome.exe",
            "user_data_dir": "C:/Users/Manuel/AppData/Local/PonteManuelRiparato/ChromeProfile",
            "profile": "Default",
            "port": 9222,
            "pid": 17568,
            "browser_id": "ws://127.0.0.1:9222/devtools/browser/test",
        }
        with patch.object(ciclo, "ChromeSession") as session_type, patch.object(ciclo, "emit") as emit:
            session_type.return_value.ensure.return_value = identity
            ciclo.open_browser(config)
        session_type.assert_called_once_with(ciclo.TOOLS, ciclo.cdp_json, ciclo.BridgeError)
        session_type.return_value.ensure.assert_called_once_with(config, launch=True)
        message = emit.call_args.kwargs["message"]
        self.assertIn("porta 9222", message)
        self.assertIn(identity["user_data_dir"], message)

if __name__ == "__main__":
    unittest.main()


